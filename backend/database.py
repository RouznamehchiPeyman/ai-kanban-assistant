from collections.abc import Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import os
import sqlite3
from typing import TYPE_CHECKING, Iterator
from uuid import uuid4

if TYPE_CHECKING:
    from ai_chat import BoardOperation

DATABASE_PATH = Path(
    os.environ.get(
        "KANBAN_DATABASE_PATH",
        str(Path(__file__).parent / "data" / "kanban.sqlite3"),
    )
)
SESSION_LIFETIME_DAYS = 7
DEFAULT_BOARD_TITLE = "My board"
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
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS boards (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_boards_user_id ON boards(user_id);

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
    board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ai_chat_messages_board_id_id
ON ai_chat_messages(board_id, id);
"""

# Databases from before multiple boards have one untitled board per user, kept
# unique by boards.user_id. SQLite cannot drop that constraint, so the table is
# rebuilt with foreign keys off; dropping it with them on would cascade-delete
# every column and card.
BOARDS_MIGRATION = f"""
BEGIN;
CREATE TABLE boards_migrated (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO boards_migrated (id, user_id, title)
SELECT id, user_id, '{DEFAULT_BOARD_TITLE}' FROM boards ORDER BY rowid;
DROP TABLE boards;
ALTER TABLE boards_migrated RENAME TO boards;
COMMIT;
"""

# Chat history used to belong to a user rather than a board. Each user's
# messages move to their first board, which is the board they had before
# multiple boards existed.
CHAT_MESSAGES_MIGRATION = """
BEGIN;
CREATE TABLE ai_chat_messages_migrated (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO ai_chat_messages_migrated (id, board_id, role, content, created_at)
SELECT id, (
    SELECT boards.id FROM boards WHERE boards.user_id = ai_chat_messages.user_id
    ORDER BY boards.created_at, boards.rowid LIMIT 1
), role, content, created_at
FROM ai_chat_messages
WHERE EXISTS (SELECT 1 FROM boards WHERE boards.user_id = ai_chat_messages.user_id)
ORDER BY id;
DROP TABLE ai_chat_messages;
ALTER TABLE ai_chat_messages_migrated RENAME TO ai_chat_messages;
COMMIT;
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
    title: str
    columns: list[Column]


@dataclass
class BoardSummary:
    id: str
    title: str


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

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            board_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(boards)")
            }
            if board_columns and "title" not in board_columns:
                connection.execute("PRAGMA foreign_keys = OFF")
                connection.executescript(BOARDS_MIGRATION)
                connection.execute("PRAGMA foreign_keys = ON")
            chat_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(ai_chat_messages)")
            }
            if chat_columns and "board_id" not in chat_columns:
                connection.executescript(CHAT_MESSAGES_MIGRATION)
            connection.executescript(SCHEMA)
            user_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(users)")
            }
            if "password_hash" not in user_columns:
                connection.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")

    def create_user(self, username: str, password_hash: str) -> User | None:
        """Create a user with a starter board, or claim a passwordless legacy
        account with the same username. Return None if the username is taken."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, password_hash FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            if row is None:
                user_id = str(uuid4())
                connection.execute(
                    "INSERT INTO users (id, username, password_hash) "
                    "VALUES (?, ?, ?)",
                    (user_id, username, password_hash),
                )
                self._insert_board(
                    connection, user_id, DEFAULT_BOARD_TITLE, DEMO_CARDS
                )
            elif row["password_hash"] is None:
                user_id = row["id"]
                connection.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?",
                    (password_hash, user_id),
                )
            else:
                return None
            return User(id=user_id, username=username)

    def get_user_by_username(self, username: str) -> User | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, username FROM users WHERE username = ?", (username,)
            ).fetchone()
            return self._user_from_row(row)

    def get_user_with_password_hash(
        self, username: str
    ) -> tuple[User, str] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, username, password_hash FROM users "
                "WHERE username = ? AND password_hash IS NOT NULL",
                (username,),
            ).fetchone()
            if row is None:
                return None
            return User(id=row["id"], username=row["username"]), row["password_hash"]

    def create_session(self, user_id: str, token_hash: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE created_at <= datetime('now', ?)",
                (f"-{SESSION_LIFETIME_DAYS} days",),
            )
            connection.execute(
                "INSERT INTO sessions (token_hash, user_id) VALUES (?, ?)",
                (token_hash, user_id),
            )

    def get_session_user(self, token_hash: str) -> User | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT users.id, users.username FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE sessions.token_hash = ?
                AND sessions.created_at > datetime('now', ?)
                """,
                (token_hash, f"-{SESSION_LIFETIME_DAYS} days"),
            ).fetchone()
            return self._user_from_row(row)

    def delete_session(self, token_hash: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_hash = ?", (token_hash,)
            )

    def create_board(self, user_id: str, title: str) -> Board:
        with self._connection() as connection:
            board_id = self._insert_board(connection, user_id, title)
            board = self._get_board(connection, board_id)
            assert board is not None
            return board

    def list_boards(self, user_id: str) -> list[BoardSummary]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, title FROM boards WHERE user_id = ? "
                "ORDER BY created_at, rowid",
                (user_id,),
            ).fetchall()
            return [BoardSummary(id=row["id"], title=row["title"]) for row in rows]

    def get_board(self, board_id: str) -> Board | None:
        with self._connection() as connection:
            return self._get_board(connection, board_id)

    def get_user_board(self, user_id: str, board_id: str) -> Board | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id FROM boards WHERE id = ? AND user_id = ?",
                (board_id, user_id),
            ).fetchone()
            if row is None:
                return None
            return self._get_board(connection, row["id"])

    def rename_board(self, user_id: str, board_id: str, title: str) -> bool:
        with self._connection() as connection:
            result = connection.execute(
                "UPDATE boards SET title = ? WHERE id = ? AND user_id = ?",
                (title, board_id, user_id),
            )
            return result.rowcount > 0

    def delete_board(self, user_id: str, board_id: str) -> bool:
        """Delete a board unless it is the user's only board."""
        with self._connection() as connection:
            result = connection.execute(
                """
                DELETE FROM boards WHERE id = ? AND user_id = ?
                AND (SELECT COUNT(*) FROM boards WHERE user_id = ?) > 1
                """,
                (board_id, user_id, user_id),
            )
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

                connection.execute(
                    "UPDATE cards SET column_id = ?, position = "
                    "(SELECT COALESCE(MAX(position), -1) + 1 FROM cards "
                    "WHERE column_id = ?) WHERE id = ?",
                    (target_column_id, target_column_id, card_id),
                )
                self._rewrite_card_order(connection, source_column_id, source_ids)
                self._rewrite_card_order(connection, target_column_id, target_ids)

            row = connection.execute(
                "SELECT id, column_id, title, details, position "
                "FROM cards WHERE id = ?",
                (card_id,),
            ).fetchone()
            return self._card_from_row(row)

    def get_recent_ai_messages(
        self, board_id: str, limit: int = 10
    ) -> list[AIChatMessage]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT role, content FROM ai_chat_messages
                WHERE board_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (board_id, limit),
            ).fetchall()
            return [
                AIChatMessage(role=row["role"], content=row["content"])
                for row in reversed(rows)
            ]

    def get_ai_chat_history(self, board_id: str) -> list[AIChatMessage]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT role, content FROM ai_chat_messages
                WHERE board_id = ?
                ORDER BY id
                """,
                (board_id,),
            ).fetchall()
            return [
                AIChatMessage(role=row["role"], content=row["content"])
                for row in rows
            ]

    def clear_ai_chat_history(self, board_id: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "DELETE FROM ai_chat_messages WHERE board_id = ?",
                (board_id,),
            )

    def apply_ai_chat_result(
        self,
        user_id: str,
        board_id: str,
        operations: Sequence["BoardOperation"],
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
                if operation.type == "create_card":
                    self._require_board_column(operation.column_id, column_ids)
                    self.create_card(
                        operation.column_id,
                        operation.title,
                        operation.details,
                        connection=connection,
                    )
                elif operation.type == "edit_card":
                    self._require_board_card(operation.card_id, column_ids, connection)
                    self.update_card(
                        operation.card_id,
                        operation.title,
                        operation.details,
                        connection=connection,
                    )
                elif operation.type == "move_card":
                    self._require_board_card(operation.card_id, column_ids, connection)
                    self._require_board_column(operation.column_id, column_ids)
                    self.move_card(
                        operation.card_id,
                        operation.column_id,
                        operation.position,
                        connection=connection,
                    )
                elif operation.type == "delete_card":
                    self._require_board_card(operation.card_id, column_ids, connection)
                    self.delete_card(operation.card_id, connection=connection)
                elif operation.type == "rename_column":
                    self._require_board_column(operation.column_id, column_ids)
                    self.rename_column(
                        board_id,
                        operation.column_id,
                        operation.title,
                        connection=connection,
                    )

            self.save_ai_chat_message(
                board_id, "user", user_message, connection=connection
            )
            self.save_ai_chat_message(
                board_id, "assistant", assistant_message, connection=connection
            )
            board = self._get_board(connection, board_id)
            if board is None:
                raise InvalidBoardOperationError("The user's board no longer exists.")
            return board

    def save_ai_chat_message(
        self,
        board_id: str,
        role: str,
        content: str,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        with self._connection(connection) as connection:
            connection.execute(
                """
                INSERT INTO ai_chat_messages (board_id, role, content)
                VALUES (?, ?, ?)
                """,
                (board_id, role, content),
            )

    def _require_board_card(
        self, card_id: str, column_ids: set[str], connection: sqlite3.Connection
    ) -> None:
        card = self.get_card(card_id, connection=connection)
        if card is None or card.column_id not in column_ids:
            raise self._invalid_operation_id()

    @classmethod
    def _require_board_column(cls, column_id: str, column_ids: set[str]) -> None:
        if column_id not in column_ids:
            raise cls._invalid_operation_id()

    @staticmethod
    def _invalid_operation_id() -> InvalidBoardOperationError:
        return InvalidBoardOperationError(
            "The AI referred to a card or column that is not on this board."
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
            "SELECT id, user_id, title FROM boards WHERE id = ?", (board_id,)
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
            title=board_row["title"],
            columns=columns,
        )

    @staticmethod
    def _insert_board(
        connection: sqlite3.Connection,
        user_id: str,
        title: str,
        column_cards: Sequence[Sequence[tuple[str, str]]] = ((),) * 5,
    ) -> str:
        board_id = str(uuid4())
        connection.execute(
            "INSERT INTO boards (id, user_id, title) VALUES (?, ?, ?)",
            (board_id, user_id, title),
        )
        for column_position, (column_title, cards) in enumerate(
            zip(DEFAULT_COLUMN_TITLES, column_cards, strict=True)
        ):
            column_id = str(uuid4())
            connection.execute(
                """
                INSERT INTO columns (id, board_id, title, position)
                VALUES (?, ?, ?, ?)
                """,
                (column_id, board_id, column_title, column_position),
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
        return board_id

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
