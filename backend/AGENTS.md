# Backend agent guide

## Purpose

This directory contains the FastAPI backend and SQLite data layer. The API owns board and AI chat data.

## Structure

- `app.py` creates the FastAPI app, initializes SQLite at startup, and defines Kanban routes.
- `database.py` defines the SQLite schema, data models, startup seed, and board/card operations.
- `static/` contains the static site served from `/`.
- `test_app.py` tests startup and HTTP routes.
- `test_database.py` tests schema, constraints, cascading deletes, and card ordering.

## Database

- The SQLite file is `backend/data/kanban.sqlite3`.
- `BoardDatabase.initialize()` creates missing tables and seeds the `user` demo board only when the database file is new.
- Keep SQLite foreign keys enabled for every connection.
- Columns stay fixed at five, ordered by position. Card positions are ordered within each column.

## API

- `GET /api/hello` returns the backend hello response.
- `GET /api/users/{username}/board` reads a board in the frontend board-data shape.
- `PATCH /api/users/{username}/board/columns/{column_id}` renames a column.
- `POST /api/users/{username}/board/columns/{column_id}/cards` creates a card.
- `PATCH /api/users/{username}/board/cards/{card_id}` edits a card.
- `PATCH /api/users/{username}/board/cards/{card_id}/move` moves or reorders a card.
- `DELETE /api/users/{username}/board/cards/{card_id}` deletes a card.
- `GET` and `POST /api/users/{username}/ai/chat` read chat history and send a message.
- `DELETE /api/users/{username}/ai/chat/history` clears only that user's chat history.

## Testing

Run backend tests with `uv run pytest -q` from this directory.