from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import os
import sqlite3
from typing import Iterator
from uuid import uuid4

DATABASE_PATH = Path(
    os.environ.get(
        "KANBAN_DATABASE_PATH",
        str(Path(__file__).parent / "data" / "kanban.sqlite3"),
    )
)
DEFAULT_COLUMN_TITLES = ("Backlog", "Discovery", "In Progress", "Review", "Done")
DEMO_CARDS = (
    (
        (
            "Align roadmap themes",
            "Draft quarterly themes with impact statements and metrics.",
        ),
        (
            "Gather customer signals",
            "Review support tags, sales notes, and churn feedback.",
        ),
    ),
    (("Prototype analytics view", "Sketch initial dashboard layout and key drill-downs."),),
    (
        (
            "Refine status language",
            "Standardize column labels and tone across the board.",
        ),
        ("Design card layout", "Add hierarchy and spacing for scanning dense lists."),
    ),
    (("QA micro-interactions", "Verify hover, focus, and loading states."),),
    (
        (
            "Ship marketing page",
            "Final copy approved and asset pack delivered.",
        ),
        ("Close onboarding sprint", "Document release notes and share internally."),
    ),
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS boards (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS columns (
    id TEXT PRIMARY KEY,
    board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position BETWEEN 0 AND 4),
    UNIQUE (board_id, position)
);

CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY,
    column_id TEXT NOT NULL REFERENCES columns(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL CHECK (position >= 0),
    UNIQUE (column_id, position)
);

CREATE TABLE IF NOT EXISTS ai_chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ai_chat_messages_user_id_id
ON ai_chat_messages(user_id, id);
"""


@dataclass
class User:
    id: str
    username: str


@dataclass
class Card:
    id: str
    column_id: str
    title: str
    details: str
    position: int


@dataclass
class Column:
    id: str
    title: str
    position: int
    cards: list[Card]


@dataclass
class Board:
    id: str
    user_id: str
    columns: list[Column]


@dataclass
class AIChatMessage:
    role: str
    content: str


class InvalidBoardOperationError(ValueError):
    pass


class BoardDatabase:
    def __init__(self, path: Path = DATABASE_PATH):
        self.path = Path(path)

    @contextmanager
    def _connection(
        self, existing_connection: sqlite3.Connection | None = None
    ) -> Iterator[sqlite3.Connection]:
        if existing_connection is not None:
            yield existing_connection
            return

        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self, seed_demo: bool = True) -> None:
        is_new_database = not self.path.exists()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(SCHEMA)
            if is_new_database and seed_demo:
                self._seed_demo(connection)

    def create_user(self, username: str) -> User:
        user = User(id=str(uuid4()), username=username)
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO users (id, username) VALUES (?, ?)",
                (user.id, user.username),
            )
        return user

    def get_user(self, user_id: str) -> User | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, username FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            return self._user_from_row(row)

    def get_user_by_username(self, username: str) -> User | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, username FROM users WHERE username = ?", (username,)
            ).fetchone()
            return self._user_from_row(row)

    def update_user(self, user_id: str, username: str) -> User | None:
        with self._connection() as connection:
            result = connection.execute(
                "UPDATE users SET username = ? WHERE id = ?",
                (username, user_id),
            )
            if result.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT id, username FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            return self._user_from_row(row)

    def delete_user(self, user_id: str) -> bool:
        with self._connection() as connection:
            result = connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
            return result.rowcount > 0

    def create_board(self, user_id: str) -> Board:
        board_id = str(uuid4())
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO boards (id, user_id) VALUES (?, ?)",
                (board_id, user_id),
            )
            for position, title in enumerate(DEFAULT_COLUMN_TITLES):
                connection.execute(
                    """
                    INSERT INTO columns (id, board_id, title, position)
                    VALUES (?, ?, ?, ?)
                    """,
                    (str(uuid4()), board_id, title, position),
                )
            board = self._get_board(connection, board_id)
            assert board is not None
            return board

    def get_board(self, board_id: str) -> Board | None:
        with self._connection() as connection:
            return self._get_board(connection, board_id)

    def get_board_for_user(self, user_id: str) -> Board | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id FROM boards WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None:
                return None
            return self._get_board(connection, row["id"])

    def delete_board(self, board_id: str) -> bool:
        with self._connection() as connection:
            result = connection.execute("DELETE FROM boards WHERE id = ?", (board_id,))
            return result.rowcount > 0

    def rename_column(
        self,
        board_id: str,
        column_id: str,
        title: str,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> bool:
        with self._connection(connection) as connection:
            result = connection.execute(
                "UPDATE columns SET title = ? WHERE id = ? AND board_id = ?",
                (title, column_id, board_id),
            )
            return result.rowcount > 0

    def create_card(
        self,
        column_id: str,
        title: str,
        details: str = "",
        *,
        connection: sqlite3.Connection | None = None,
    ) -> Card:
        card_id = str(uuid4())
        with self._connection(connection) as connection:
            row = connection.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 AS next_position "
                "FROM cards WHERE column_id = ?",
                (column_id,),
            ).fetchone()
            position = row["next_position"]
            connection.execute(
                """
                INSERT INTO cards (id, column_id, title, details, position)
                VALUES (?, ?, ?, ?, ?)
                """,
                (card_id, column_id, title, details, position),
            )
            row = connection.execute(
                "SELECT id, column_id, title, details, position "
                "FROM cards WHERE id = ?",
                (card_id,),
            ).fetchone()
            card = self._card_from_row(row)
            assert card is not None
            return card

    def get_card(
        self, card_id: str, *, connection: sqlite3.Connection | None = None
    ) -> Card | None:
        with self._connection(connection) as connection:
            row = connection.execute(
                "SELECT id, column_id, title, details, position "
                "FROM cards WHERE id = ?",
                (card_id,),
            ).fetchone()
            return self._card_from_row(row)

    def update_card(
        self,
        card_id: str,
        title: str,
        details: str,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> Card | None:
        with self._connection(connection) as connection:
            result = connection.execute(
                "UPDATE cards SET title = ?, details = ? WHERE id = ?",
                (title, details, card_id),
            )
            if result.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT id, column_id, title, details, position "
                "FROM cards WHERE id = ?",
                (card_id,),
            ).fetchone()
            return self._card_from_row(row)

    def delete_card(
        self, card_id: str, *, connection: sqlite3.Connection | None = None
    ) -> bool:
        with self._connection(connection) as connection:
            row = connection.execute(
                "SELECT column_id, position FROM cards WHERE id = ?", (card_id,)
            ).fetchone()
            if row is None:
                return False

            column_id = row["column_id"]
            connection.execute("DELETE FROM cards WHERE id = ?", (card_id,))
            remaining_ids = [
                item["id"]
                for item in connection.execute(
                    "SELECT id FROM cards WHERE column_id = ? ORDER BY position",
                    (column_id,),
                )
            ]
            self._rewrite_card_order(connection, column_id, remaining_ids)
            return True

    def move_card(
        self,
        card_id: str,
        target_column_id: str,
        position: int | None = None,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> Card | None:
        with self._connection(connection) as connection:
            card_row = connection.execute(
                "SELECT id, column_id, position FROM cards WHERE id = ?",
                (card_id,),
            ).fetchone()
            target_row = connection.execute(
                "SELECT board_id FROM columns WHERE id = ?", (target_column_id,)
            ).fetchone()
            if card_row is None or target_row is None:
                return None

            source_column_id = card_row["column_id"]
            source_board = connection.execute(
                "SELECT board_id FROM columns WHERE id = ?", (source_column_id,)
            ).fetchone()
            if source_board is None:
                return None
            if source_board["board_id"] != target_row["board_id"]:
                return None

            source_ids = [
                row["id"]
                for row in connection.execute(
                    "SELECT id FROM cards WHERE column_id = ? ORDER BY position",
                    (source_column_id,),
                )
            ]
            if source_column_id == target_column_id:
                source_ids.remove(card_id)
                insert_at = self._bounded_position(position, len(source_ids))
                source_ids.insert(insert_at, card_id)
                self._rewrite_card_order(connection, source_column_id, source_ids)
            else:
                target_ids = [
                    row["id"]
                    for row in connection.execute(
                        "SELECT id FROM cards WHERE column_id = ? ORDER BY position",
                        (target_column_id,),
                    )
                ]
                source_ids.remove(card_id)
                insert_at = self._bounded_position(position, len(target_ids))
                target_ids.insert(insert_at, card_id)

                max_position = connection.execute(
                    "SELECT COALESCE(MAX(position), 0) FROM cards "
                    "WHERE column_id IN (?, ?)",
                    (source_column_id, target_column_id),
                ).fetchone()[0]
                offset = max_position + len(source_ids) + len(target_ids) + 1
                connection.execute(
                    "UPDATE cards SET position = position + ? "
                    "WHERE column_id IN (?, ?)",
                    (offset, source_column_id, target_column_id),
                )
                connection.execute(
                    "UPDATE cards SET column_id = ?, position = ? WHERE id = ?",
                    (target_column_id, offset + max_position + 1, card_id),
                )
                self._set_card_positions(connection, source_column_id, source_ids)
                self._set_card_positions(connection, target_column_id, target_ids)

            row = connection.execute(
                "SELECT id, column_id, title, details, position "
                "FROM cards WHERE id = ?",
                (card_id,),
            ).fetchone()
            return self._card_from_row(row)

    def get_recent_ai_messages(
        self, user_id: str, limit: int = 10
    ) -> list[AIChatMessage]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT role, content FROM ai_chat_messages
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
            return [
                AIChatMessage(role=row["role"], content=row["content"])
                for row in reversed(rows)
            ]

    def get_ai_chat_history(self, user_id: str) -> list[AIChatMessage]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT role, content FROM ai_chat_messages
                WHERE user_id = ?
                ORDER BY id
                """,
                (user_id,),
            ).fetchall()
            return [
                AIChatMessage(role=row["role"], content=row["content"])
                for row in rows
            ]

    def clear_ai_chat_history(self, user_id: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "DELETE FROM ai_chat_messages WHERE user_id = ?",
                (user_id,),
            )

    def apply_ai_chat_result(
        self,
        user_id: str,
        board_id: str,
        operations: Sequence[Mapping[str, object]],
        user_message: str,
        assistant_message: str,
    ) -> Board:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            board_row = connection.execute(
                "SELECT id FROM boards WHERE id = ? AND user_id = ?",
                (board_id, user_id),
            ).fetchone()
            if board_row is None:
                raise InvalidBoardOperationError(
                    "The board does not belong to this user."
                )

            column_ids = {
                row["id"]
                for row in connection.execute(
                    "SELECT id FROM columns WHERE board_id = ?", (board_id,)
                )
            }
            for operation in operations:
                operation_type = operation.get("type")
                if operation_type == "create_card":
                    column_id = self._required_operation_text(operation, "column_id")
                    if column_id not in column_ids:
                        raise self._invalid_operation_id()
                    self.create_card(
                        column_id,
                        self._required_operation_text(operation, "title"),
                        self._required_operation_text(operation, "details"),
                        connection=connection,
                    )
                elif operation_type == "edit_card":
                    card = self._board_card(
                        operation, "card_id", column_ids, connection
                    )
                    updated = self.update_card(
                        card.id,
                        self._required_operation_text(operation, "title"),
                        self._required_operation_text(operation, "details"),
                        connection=connection,
                    )
                    if updated is None:
                        raise self._invalid_operation_id()
                elif operation_type == "move_card":
                    card = self._board_card(
                        operation, "card_id", column_ids, connection
                    )
                    column_id = self._required_operation_text(operation, "column_id")
                    if column_id not in column_ids:
                        raise self._invalid_operation_id()
                    position = operation.get("position")
                    if position is not None and (
                        not isinstance(position, int)
                        or isinstance(position, bool)
                        or position < 0
                    ):
                        raise self._invalid_operation()
                    moved = self.move_card(
                        card.id,
                        column_id,
                        position,
                        connection=connection,
                    )
                    if moved is None:
                        raise self._invalid_operation_id()
                elif operation_type == "delete_card":
                    card = self._board_card(
                        operation, "card_id", column_ids, connection
                    )
                    if not self.delete_card(card.id, connection=connection):
                        raise self._invalid_operation_id()
                elif operation_type == "rename_column":
                    column_id = self._required_operation_text(operation, "column_id")
                    if column_id not in column_ids:
                        raise self._invalid_operation_id()
                    if not self.rename_column(
                        board_id,
                        column_id,
                        self._required_operation_text(operation, "title"),
                        connection=connection,
                    ):
                        raise self._invalid_operation_id()
                else:
                    raise self._invalid_operation()

            self.save_ai_chat_message(
                user_id, "user", user_message, connection=connection
            )
            self.save_ai_chat_message(
                user_id, "assistant", assistant_message, connection=connection
            )
            board = self._get_board(connection, board_id)
            if board is None:
                raise InvalidBoardOperationError("The user's board no longer exists.")
            return board

    def save_ai_chat_message(
        self,
        user_id: str,
        role: str,
        content: str,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        with self._connection(connection) as connection:
            connection.execute(
                """
                INSERT INTO ai_chat_messages (user_id, role, content)
                VALUES (?, ?, ?)
                """,
                (user_id, role, content),
            )

    def _board_card(
        self,
        operation: Mapping[str, object],
        field: str,
        column_ids: set[str],
        connection: sqlite3.Connection,
    ) -> Card:
        card_id = self._required_operation_text(operation, field)
        card = self.get_card(card_id, connection=connection)
        if card is None or card.column_id not in column_ids:
            raise self._invalid_operation_id()
        return card

    @staticmethod
    def _required_operation_text(
        operation: Mapping[str, object], field: str
    ) -> str:
        value = operation.get(field)
        if not isinstance(value, str) or not value.strip():
            raise BoardDatabase._invalid_operation()
        return value

    @staticmethod
    def _invalid_operation() -> InvalidBoardOperationError:
        return InvalidBoardOperationError(
            "The AI returned an invalid board operation."
        )

    @staticmethod
    def _invalid_operation_id() -> InvalidBoardOperationError:
        return InvalidBoardOperationError(
            "The AI returned an ID outside this user's board."
        )

    @staticmethod
    def _bounded_position(position: int | None, length: int) -> int:
        if position is None:
            return length
        return max(0, min(position, length))

    @staticmethod
    def _set_card_positions(
        connection: sqlite3.Connection, column_id: str, card_ids: list[str]
    ) -> None:
        for position, card_id in enumerate(card_ids):
            connection.execute(
                "UPDATE cards SET position = ? WHERE id = ? AND column_id = ?",
                (position, card_id, column_id),
            )

    @classmethod
    def _rewrite_card_order(
        cls, connection: sqlite3.Connection, column_id: str, card_ids: list[str]
    ) -> None:
        row = connection.execute(
            "SELECT COALESCE(MAX(position), 0) FROM cards WHERE column_id = ?",
            (column_id,),
        ).fetchone()
        offset = row[0] + len(card_ids) + 1
        connection.execute(
            "UPDATE cards SET position = position + ? WHERE column_id = ?",
            (offset, column_id),
        )
        cls._set_card_positions(connection, column_id, card_ids)

    @classmethod
    def _get_board(
        cls, connection: sqlite3.Connection, board_id: str
    ) -> Board | None:
        board_row = connection.execute(
            "SELECT id, user_id FROM boards WHERE id = ?", (board_id,)
        ).fetchone()
        if board_row is None:
            return None

        columns: list[Column] = []
        column_rows = connection.execute(
            "SELECT id, title, position FROM columns "
            "WHERE board_id = ? ORDER BY position",
            (board_id,),
        )
        for column_row in column_rows:
            card_rows = connection.execute(
                "SELECT id, column_id, title, details, position FROM cards "
                "WHERE column_id = ? ORDER BY position",
                (column_row["id"],),
            )
            columns.append(
                Column(
                    id=column_row["id"],
                    title=column_row["title"],
                    position=column_row["position"],
                    cards=[cls._card_from_row(row) for row in card_rows],
                )
            )
        return Board(
            id=board_row["id"],
            user_id=board_row["user_id"],
            columns=columns,
        )

    @staticmethod
    def _seed_demo(connection: sqlite3.Connection) -> None:
        user_id = str(uuid4())
        board_id = str(uuid4())
        connection.execute(
            "INSERT INTO users (id, username) VALUES (?, ?)", (user_id, "user")
        )
        connection.execute(
            "INSERT INTO boards (id, user_id) VALUES (?, ?)", (board_id, user_id)
        )
        for column_position, (title, cards) in enumerate(
            zip(DEFAULT_COLUMN_TITLES, DEMO_CARDS, strict=True)
        ):
            column_id = str(uuid4())
            connection.execute(
                """
                INSERT INTO columns (id, board_id, title, position)
                VALUES (?, ?, ?, ?)
                """,
                (column_id, board_id, title, column_position),
            )
            for card_position, (card_title, details) in enumerate(cards):
                connection.execute(
                    """
                    INSERT INTO cards (id, column_id, title, details, position)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid4()),
                        column_id,
                        card_title,
                        details,
                        card_position,
                    ),
                )

    @staticmethod
    def _user_from_row(row: sqlite3.Row | None) -> User | None:
        if row is None:
            return None
        return User(id=row["id"], username=row["username"])

    @staticmethod
    def _card_from_row(row: sqlite3.Row | None) -> Card | None:
        if row is None:
            return None
        return Card(
            id=row["id"],
            column_id=row["column_id"],
            title=row["title"],
            details=row["details"],
            position=row["position"],
        )
