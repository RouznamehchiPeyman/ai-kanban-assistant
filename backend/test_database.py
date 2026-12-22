import sqlite3

import pytest

from ai_chat import BoardOperation
from database import (
    Board,
    BoardDatabase,
    BoardSummary,
    DEFAULT_COLUMN_TITLES,
    InvalidBoardOperationError,
    User,
)


@pytest.fixture
def database(tmp_path):
    database = BoardDatabase(tmp_path / "nested" / "test.sqlite3")
    database.initialize()
    return database


def _user_with_empty_board(database: BoardDatabase, username: str = "user") -> User:
    user = database.create_user(username, "unused-hash")
    assert user is not None
    with database._connection() as connection:
        connection.execute(
            "DELETE FROM cards WHERE column_id IN (SELECT columns.id FROM columns "
            "JOIN boards ON boards.id = columns.board_id WHERE boards.user_id = ?)",
            (user.id,),
        )
    return user


def _first_board(database: BoardDatabase, user_id: str) -> Board:
    board = database.get_board(database.list_boards(user_id)[0].id)
    assert board is not None
    return board


def test_initialize_creates_no_users(database) -> None:
    with database._connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_initialize_migrates_a_legacy_database_and_keeps_its_board(
    tmp_path,
) -> None:
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE);
            CREATE TABLE boards (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE
            );
            INSERT INTO users (id, username) VALUES ('legacy-user', 'user');
            INSERT INTO boards (id, user_id) VALUES ('legacy-board', 'legacy-user');
            """
        )
    connection.close()
    database = BoardDatabase(path)

    database.initialize()
    database.initialize()

    assert database.get_user_with_password_hash("user") is None
    claimed = database.create_user("user", "new-hash")
    assert claimed == User(id="legacy-user", username="user")
    assert database.get_user_with_password_hash("user") == (claimed, "new-hash")
    assert database.list_boards("legacy-user") == [
        BoardSummary(id="legacy-board", title="My board")
    ]
    assert database.create_user("user", "other-hash") is None


def test_create_user_stores_the_hash_and_a_starter_board(database) -> None:
    user = database.create_user("user", "stored-hash")
    assert user is not None

    assert database.create_user("user", "another-hash") is None
    assert database.get_user_with_password_hash("user") == (user, "stored-hash")
    board = _first_board(database, user.id)
    assert board is not None
    assert sum(len(column.cards) for column in board.columns) == 8


def test_sessions_resolve_users_until_deleted_or_expired(database) -> None:
    user = database.create_user("user", "unused-hash")
    assert user is not None

    database.create_session(user.id, "live-token")
    database.create_session(user.id, "old-token")
    with database._connection() as connection:
        connection.execute(
            "UPDATE sessions SET created_at = datetime('now', '-8 days') "
            "WHERE token_hash = 'old-token'"
        )

    assert database.get_session_user("live-token") == user
    assert database.get_session_user("old-token") is None
    assert database.get_session_user("unknown-token") is None
    database.delete_session("live-token")
    assert database.get_session_user("live-token") is None

    database.create_session(user.id, "next-token")
    with database._connection() as connection:
        tokens = [row[0] for row in connection.execute("SELECT token_hash FROM sessions")]
    assert tokens == ["next-token"]


def test_initialize_creates_sqlite_schema(database) -> None:
    assert database.path.is_file()

    with sqlite3.connect(database.path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert {"users", "sessions", "boards", "columns", "cards"} <= tables

        foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(cards)"
        ).fetchall()
        assert any(row[2] == "columns" and row[6] == "CASCADE" for row in foreign_keys)

    with database._connection() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_user_board_has_fixed_ordered_columns(database) -> None:
    user = _user_with_empty_board(database)
    assert database.get_user_by_username(user.username) == user

    board = _first_board(database, user.id)
    assert board is not None
    loaded_board = database.get_board(board.id)

    assert loaded_board is not None
    assert loaded_board.user_id == user.id
    assert len(loaded_board.columns) == 5
    assert [column.title for column in loaded_board.columns] == list(
        DEFAULT_COLUMN_TITLES
    )
    assert [column.position for column in loaded_board.columns] == list(range(5))


def test_initialize_migrates_single_board_schema_without_losing_data(
    tmp_path,
) -> None:
    path = tmp_path / "single-board.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            PRAGMA foreign_keys = ON;
            CREATE TABLE users (
                id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT
            );
            CREATE TABLE boards (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE TABLE columns (
                id TEXT PRIMARY KEY,
                board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                position INTEGER NOT NULL CHECK (position BETWEEN 0 AND 4),
                UNIQUE (board_id, position)
            );
            CREATE TABLE cards (
                id TEXT PRIMARY KEY,
                column_id TEXT NOT NULL REFERENCES columns(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                position INTEGER NOT NULL CHECK (position >= 0),
                UNIQUE (column_id, position)
            );
            CREATE TABLE ai_chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO users VALUES ('u1', 'alice', 'hash');
            INSERT INTO boards VALUES ('b1', 'u1');
            INSERT INTO columns VALUES ('c0', 'b1', 'Backlog', 0), ('c1', 'b1', 'Doing', 1),
                ('c2', 'b1', 'Review', 2), ('c3', 'b1', 'QA', 3), ('c4', 'b1', 'Done', 4);
            INSERT INTO cards VALUES ('k1', 'c0', 'Keep me', 'Details', 0);
            INSERT INTO ai_chat_messages (user_id, role, content) VALUES ('u1', 'user', 'Hi');
            """
        )
    connection.close()
    database = BoardDatabase(path)

    database.initialize()

    assert database.list_boards("u1") == [BoardSummary(id="b1", title="My board")]
    board = database.get_board("b1")
    assert board is not None
    assert [column.title for column in board.columns] == [
        "Backlog", "Doing", "Review", "QA", "Done"
    ]
    assert [card.title for card in board.columns[0].cards] == ["Keep me"]
    assert [message.content for message in database.get_ai_chat_history("b1")] == ["Hi"]
    with database._connection() as connection:
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    second = database.create_board("u1", "Second")
    assert [summary.id for summary in database.list_boards("u1")] == ["b1", second.id]
    with database._connection() as connection:
        connection.execute("DELETE FROM users WHERE id = 'u1'")
    assert database.get_board("b1") is None
    assert database.get_card("k1") is None


def test_initialize_moves_user_chat_history_to_each_users_first_board(
    tmp_path,
) -> None:
    path = tmp_path / "user-chat.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE users (
                id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT
            );
            CREATE TABLE boards (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE ai_chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO users VALUES ('u1', 'alice', 'hash'), ('u2', 'bob', 'hash'),
                ('u3', 'no-board', 'hash');
            INSERT INTO boards (id, user_id, title, created_at) VALUES
                ('alice-new', 'u1', 'Newer', '2026-12-02 00:00:00'),
                ('alice-old', 'u1', 'Older', '2026-12-01 00:00:00'),
                ('bob-board', 'u2', 'Bob', '2026-12-01 00:00:00');
            INSERT INTO ai_chat_messages (user_id, role, content) VALUES
                ('u1', 'user', 'Alice asks'), ('u2', 'user', 'Bob asks'),
                ('u1', 'assistant', 'Alice answer'), ('u3', 'user', 'Orphan');
            """
        )
    connection.close()
    database = BoardDatabase(path)

    database.initialize()

    assert [m.content for m in database.get_ai_chat_history("alice-old")] == [
        "Alice asks",
        "Alice answer",
    ]
    assert database.get_ai_chat_history("alice-new") == []
    assert [m.content for m in database.get_ai_chat_history("bob-board")] == [
        "Bob asks"
    ]
    with database._connection() as connection:
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(ai_chat_messages)")
        }
        assert "user_id" not in columns
        assert connection.execute(
            "SELECT COUNT(*) FROM ai_chat_messages"
        ).fetchone()[0] == 3
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    database.save_ai_chat_message("alice-new", "user", "New message")
    assert [m.content for m in database.get_ai_chat_history("alice-new")] == [
        "New message"
    ]


def test_users_create_list_rename_and_delete_their_boards(database) -> None:
    user = _user_with_empty_board(database)
    other = _user_with_empty_board(database, "other")
    starter = _first_board(database, user.id)

    second = database.create_board(user.id, "Second")
    third = database.create_board(user.id, "Third")
    card = database.create_card(second.columns[0].id, "On the second board")

    assert second.title == "Second"
    assert [column.title for column in second.columns] == list(DEFAULT_COLUMN_TITLES)
    assert all(column.cards == [] for column in third.columns)
    assert database.list_boards(user.id) == [
        BoardSummary(id=starter.id, title="My board"),
        BoardSummary(id=second.id, title="Second"),
        BoardSummary(id=third.id, title="Third"),
    ]
    assert database.get_user_board(user.id, second.id) is not None
    assert database.get_user_board(other.id, second.id) is None

    assert database.rename_board(user.id, second.id, "Renamed")
    assert not database.rename_board(other.id, second.id, "Taken")
    assert database.list_boards(user.id)[1].title == "Renamed"

    assert not database.delete_board(other.id, second.id)
    assert database.delete_board(user.id, second.id)
    assert database.get_board(second.id) is None
    assert database.get_card(card.id) is None
    assert database.delete_board(user.id, third.id)
    assert not database.delete_board(user.id, starter.id)
    assert database.list_boards(user.id) == [
        BoardSummary(id=starter.id, title="My board")
    ]


def test_column_rename_keeps_the_fixed_ordered_columns(database) -> None:
    user = _user_with_empty_board(database)
    board = _first_board(database, user.id)
    assert board is not None
    column = board.columns[1]

    assert database.rename_column(board.id, column.id, "Research")
    assert not database.rename_column("not-this-board", column.id, "Wrong board")

    updated_board = database.get_board(board.id)
    assert updated_board is not None
    assert len(updated_board.columns) == 5
    assert [(item.title, item.position) for item in updated_board.columns] == [
        ("Backlog", 0),
        ("Research", 1),
        ("In Progress", 2),
        ("Review", 3),
        ("Done", 4),
    ]


def test_card_create_read_update_delete_and_order(database) -> None:
    user = _user_with_empty_board(database)
    board = _first_board(database, user.id)
    assert board is not None
    column = board.columns[0]

    first = database.create_card(column.id, "First", "Details")
    second = database.create_card(column.id, "Second")
    third = database.create_card(column.id, "Third")
    assert database.get_card(first.id) == first

    updated = database.update_card(second.id, "Updated", "Updated details")
    assert updated is not None
    assert (updated.title, updated.details, updated.position) == (
        "Updated",
        "Updated details",
        1,
    )

    assert database.delete_card(second.id)
    assert not database.delete_card(second.id)
    assert database.get_card(second.id) is None

    updated_board = database.get_board(board.id)
    assert updated_board is not None
    remaining = updated_board.columns[0].cards
    assert [card.title for card in remaining] == ["First", "Third"]
    assert [card.position for card in remaining] == [0, 1]
    assert database.get_card(third.id) == remaining[1]


def test_create_card_in_empty_column_starts_at_position_zero(database) -> None:
    user = _user_with_empty_board(database)
    board = _first_board(database, user.id)
    assert board is not None
    column = board.columns[0]

    card = database.create_card(column.id, "First card")

    assert card.position == 0
    updated_board = database.get_board(board.id)
    assert updated_board is not None
    assert updated_board.columns[0].cards == [card]


def test_card_moves_preserve_order_within_and_between_columns(database) -> None:
    user = _user_with_empty_board(database)
    board = _first_board(database, user.id)
    assert board is not None
    source, target = board.columns[:2]

    first = database.create_card(source.id, "First")
    moving = database.create_card(source.id, "Moving")
    last = database.create_card(source.id, "Last")
    target_first = database.create_card(target.id, "Target first")
    target_last = database.create_card(target.id, "Target last")

    moved = database.move_card(moving.id, target.id, position=1)
    assert moved is not None
    assert (moved.column_id, moved.position) == (target.id, 1)

    board_after_move = database.get_board(board.id)
    assert board_after_move is not None
    assert [card.title for card in board_after_move.columns[0].cards] == [
        first.title,
        last.title,
    ]
    assert [card.position for card in board_after_move.columns[0].cards] == [0, 1]
    assert [card.title for card in board_after_move.columns[1].cards] == [
        target_first.title,
        moving.title,
        target_last.title,
    ]
    assert [card.position for card in board_after_move.columns[1].cards] == [0, 1, 2]

    reordered = database.move_card(moving.id, target.id, position=0)
    assert reordered is not None
    assert reordered.position == 0

    board_after_reorder = database.get_board(board.id)
    assert board_after_reorder is not None
    assert [card.title for card in board_after_reorder.columns[1].cards] == [
        moving.title,
        target_first.title,
        target_last.title,
    ]
    assert [card.position for card in board_after_reorder.columns[1].cards] == [
        0,
        1,
        2,
    ]


def test_card_move_into_empty_column_starts_at_zero_and_compacts_source(
    database,
) -> None:
    user = _user_with_empty_board(database)
    board = _first_board(database, user.id)
    assert board is not None
    source, target = board.columns[:2]
    moving = database.create_card(source.id, "Moving")
    remaining = database.create_card(source.id, "Remaining")

    moved = database.move_card(moving.id, target.id, position=0)

    assert moved is not None
    assert (moved.column_id, moved.position) == (target.id, 0)
    updated_board = database.get_board(board.id)
    assert updated_board is not None
    assert [
        (card.id, card.position) for card in updated_board.columns[0].cards
    ] == [(remaining.id, 0)]
    assert updated_board.columns[1].cards == [moved]


def test_board_and_user_delete_cascade(database) -> None:
    user = _user_with_empty_board(database)
    board = _first_board(database, user.id)
    assert board is not None
    card = database.create_card(board.columns[0].id, "Delete with board")
    database.save_ai_chat_message(board.id, "user", "Remember this")
    database.create_session(user.id, "token")

    with database._connection() as connection:
        connection.execute("DELETE FROM boards WHERE id = ?", (board.id,))
    assert database.get_board(board.id) is None
    assert database.get_card(card.id) is None
    assert database.get_recent_ai_messages(board.id) == []

    with database._connection() as connection:
        connection.execute("DELETE FROM users WHERE id = ?", (user.id,))
    assert database.get_user_by_username(user.username) is None
    assert database.get_session_user("token") is None


def test_ai_chat_history_is_per_board_and_limited_to_recent_messages(
    database,
) -> None:
    user = _user_with_empty_board(database)
    board = _first_board(database, user.id)
    second_board = database.create_board(user.id, "Second")
    another_board = _first_board(
        database, _user_with_empty_board(database, "another").id
    )
    for index in range(12):
        role = "user" if index % 2 == 0 else "assistant"
        database.save_ai_chat_message(board.id, role, f"message-{index}")

    recent = database.get_recent_ai_messages(board.id)

    assert [message.content for message in recent] == [
        f"message-{index}" for index in range(2, 12)
    ]
    assert [message.role for message in recent] == [
        "user" if index % 2 == 0 else "assistant" for index in range(2, 12)
    ]
    assert database.get_recent_ai_messages(second_board.id) == []
    assert database.get_recent_ai_messages(another_board.id) == []

    database.delete_board(user.id, second_board.id)
    assert len(database.get_ai_chat_history(board.id)) == 12


def test_ai_chat_result_rolls_back_all_changes_for_an_invalid_card_id(database) -> None:
    user = _user_with_empty_board(database)
    board = _first_board(database, user.id)
    assert board is not None
    before = database.get_board(board.id)
    assert before is not None
    column = before.columns[0]

    operations = [
        BoardOperation(type="rename_column", column_id=column.id, title="Changed"),
        BoardOperation(type="delete_card", card_id="not-on-this-board"),
    ]
    with pytest.raises(InvalidBoardOperationError):
        database.apply_ai_chat_result(
            user.id, board.id, operations, "Please rename", "Done"
        )

    assert database.get_board(board.id) == before
    assert database.get_recent_ai_messages(board.id) == []
