# SQLite database model

The backend owns this model independently of the frontend demo data. The database starts empty; this phase creates its schema but does not seed a user or board.

## Tables

- `users`: `id` is the user's text identifier; `username` is unique. The table supports multiple future users.
- `boards`: `id` identifies a board; `user_id` identifies its owner. A unique constraint limits each user to one board.
- `columns`: `id` identifies a column; `board_id` links it to its board; `title` is the editable label; `position` is its order from 0 to 4. Every new board gets five columns: Backlog, Discovery, In Progress, Review, and Done. This model allows renaming but does not add or remove columns.
- `cards`: `id` identifies a card; `column_id` identifies its current column; `title` and `details` contain its text; `position` determines its order within that column, starting from 0.

Identifiers are generated as UUID text. Foreign keys connect boards to users, columns to boards, and cards to columns. Deleting a parent cascades to its dependent rows. Unique position constraints keep columns ordered within a board and cards ordered within a column. Moving or deleting cards updates the affected positions to keep them consecutive.

The full table definition is in [database-schema.json](./database-schema.json).

## Database file and startup

`BoardDatabase.initialize()` creates the database directory, file, and tables if they do not exist. FastAPI calls it during application startup. The local database file is `backend/data/kanban.sqlite3`; inside the Docker image the path is `/app/backend/data/kanban.sqlite3`. This phase does not add an API or connect the frontend to SQLite.

## Future multi-user support

The users table can hold multiple users. The unique `boards.user_id` constraint preserves the one-board-per-user requirement, while foreign keys keep each user's board, columns, and cards linked to their owner.
