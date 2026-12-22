# SQLite database model

The backend owns this model independently of the frontend. The data access layer is `BoardDatabase` in `backend/database.py`.

## Tables

- `users`: `id` is the user's text identifier; `username` is unique. `password_hash` is a salted scrypt hash stored as `scrypt$salt$digest`; plaintext passwords are never stored. It is NULL only for an account created before sign-up existed (see Migrations).
- `sessions`: `token_hash` is the SHA-256 of a session token; the token itself lives only in the browser's HttpOnly cookie. `user_id` links the session to its user; `created_at` defaults to the insert time. A session is valid for 7 days. Signing out deletes the row, and expired rows are deleted whenever a new session starts (sign-up or sign-in).
- `boards`: `id` identifies a board; `user_id` identifies its owner; `title` is the editable board name; `created_at` defaults to the insert time. A user can own many boards, listed in creation order. An index on `user_id` serves board lists.
- `columns`: `id` identifies a column; `board_id` links it to its board; `title` is the editable label; `position` is its order from 0 to 4. Every new board gets five columns: Backlog, Discovery, In Progress, Review, and Done. Columns can be renamed but not added or removed.
- `cards`: `id` identifies a card; `column_id` identifies its current column; `title` and `details` contain its text; `position` determines its order within that column, starting from 0.
- `ai_chat_messages`: `id` is an autoincrementing integer that orders messages; `board_id` links the message to its board; `role` is `user` or `assistant`; `content` is the message text; `created_at` defaults to the insert time. An index on `(board_id, id)` serves history reads. Each board has its own history, and the AI request for a board uses that board's 10 most recent messages.

User, board, column, and card identifiers are generated as UUID text. Foreign keys connect sessions and boards to users, columns to boards, cards to columns, and chat messages to boards. Deleting a parent cascades to its dependent rows, so deleting a board removes its columns, cards, and chat history. Unique position constraints keep columns ordered within a board and cards ordered within a column. Moving or deleting cards updates the affected positions to keep them consecutive.

A new account gets one board titled "My board" with example cards. Boards created later start with the five default columns and no cards. The API refuses to delete a user's last board.

An AI chat reply's board changes and the user and assistant messages are saved in one transaction. If any change is invalid, nothing is saved.

The full table definition is in [database-schema.json](./database-schema.json). `backend/test_docs.py` fails if that file and the real schema differ.

## Database file and startup

`BoardDatabase.initialize()` creates the database directory, file, and missing tables. FastAPI calls it during application startup. It does not seed any data; boards are created when an account signs up.

The path comes from `KANBAN_DATABASE_PATH`, defaulting to `backend/data/kanban.sqlite3`. Docker Compose mounts `backend/data` into the container at `/app/backend/data`, so data survives container restarts. The file is gitignored.

## Migrations

`initialize()` upgrades an existing database in place, so no data is lost:

- Before accounts, the app had a single `user` account with no password. `initialize()` adds the `password_hash` column, and signing up with the username `user` claims that account with its boards and chat history.
- Before multiple boards, `boards.user_id` was unique and boards had no title. The table is rebuilt with SQLite's table rebuild steps, with foreign keys turned off so that dropping the old table does not cascade-delete columns and cards. Existing boards are titled "My board".
- Before per-board chat, messages belonged to a user. The chat table is rebuilt and each user's messages move to their oldest board, the board they had before multiple boards. Messages of a user with no board are dropped.

Tests for each migration are in `backend/test_database.py`.
