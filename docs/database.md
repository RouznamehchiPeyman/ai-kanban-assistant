# SQLite database model

The backend owns this model independently of the frontend. The data access layer is `BoardDatabase` in `backend/database.py`.

## Tables

- `users`: `id` is the user's text identifier; `username` is unique. The table supports multiple future users.
- `boards`: `id` identifies a board; `user_id` identifies its owner. A unique constraint limits each user to one board.
- `columns`: `id` identifies a column; `board_id` links it to its board; `title` is the editable label; `position` is its order from 0 to 4. Every new board gets five columns: Backlog, Discovery, In Progress, Review, and Done. Columns can be renamed but not added or removed.
- `cards`: `id` identifies a card; `column_id` identifies its current column; `title` and `details` contain its text; `position` determines its order within that column, starting from 0.
- `ai_chat_messages`: `id` is an autoincrementing integer that orders messages; `user_id` links the message to its user; `role` is `user` or `assistant`; `content` is the message text; `created_at` defaults to the insert time. An index on `(user_id, id)` serves history reads. The AI request uses the 10 most recent messages.

User, board, column, and card identifiers are generated as UUID text. Foreign keys connect boards to users, columns to boards, cards to columns, and chat messages to users. Deleting a parent cascades to its dependent rows. Unique position constraints keep columns ordered within a board and cards ordered within a column. Moving or deleting cards updates the affected positions to keep them consecutive.

An AI chat reply's board changes and the user and assistant messages are saved in one transaction. If any change is invalid, nothing is saved.

The full table definition is in [database-schema.json](./database-schema.json).

## Database file and startup

`BoardDatabase.initialize()` creates the database directory, file, and tables if they do not exist. FastAPI calls it during application startup. When the database file is new, it also seeds the `user` account with a demo board of five columns and sample cards. An existing database is never reseeded.

The path comes from `KANBAN_DATABASE_PATH`, defaulting to `backend/data/kanban.sqlite3`. Docker Compose mounts `backend/data` into the container at `/app/backend/data`, so data survives container restarts. The file is gitignored.

## Future multi-user support

The users table can hold multiple users. The unique `boards.user_id` constraint preserves the one-board-per-user requirement, while foreign keys keep each user's board, columns, cards, and chat history linked to their owner.
