# Backend agent guide

## Purpose

This directory contains the FastAPI backend and SQLite data layer. The API owns board and AI chat data.

## Structure

- `app.py` creates the FastAPI app, initializes SQLite at startup, and defines Kanban routes.
- `database.py` defines the SQLite schema, data models, startup seed, board/card operations, and chat history storage.
- `openai_client.py` calls the OpenAI Responses API, reads `OPENAI_API_KEY` and `OPENAI_MODEL`, and maps missing-key, timeout, and request failures to errors.
- `ai_chat.py` builds the board-aware prompt and Structured Output schema and validates the AI response with Pydantic.
- `limits.py` defines the maximum lengths for card titles, card details, column titles, and chat messages. Request models and AI operations apply them after trimming.
- `static/` contains the static site served from `/`.
- `test_app.py` tests startup and HTTP routes.
- `test_database.py` tests schema, constraints, cascading deletes, card ordering, and AI result transactions.
- `test_openai_client.py` tests OpenAI request construction and error handling with mocks.
- `test_ai_chat.py` tests AI prompt contents and structured response validation with mocks.

## Database

- The SQLite file is `backend/data/kanban.sqlite3`, overridable with `KANBAN_DATABASE_PATH`.
- `BoardDatabase.initialize()` creates missing tables and seeds the `user` demo board only when the database file is new.
- Keep SQLite foreign keys enabled for every connection.
- Columns stay fixed at five, ordered by position. Card positions are ordered within each column.
- `apply_ai_chat_result()` applies all AI board operations and saves the user and assistant messages in one transaction; any invalid operation rolls back everything.
- Schema details are in `docs/database.md` and `docs/database-schema.json`.

## API

- `GET /api/hello` returns the backend hello response.
- `GET /api/ai/check` asks the model "2 + 2" and returns `{"answer": ...}` to verify OpenAI connectivity.
- `GET /api/users/{username}/board` reads a board in the frontend board-data shape.
- `PATCH /api/users/{username}/board/columns/{column_id}` renames a column.
- `POST /api/users/{username}/board/columns/{column_id}/cards` creates a card.
- `PATCH /api/users/{username}/board/cards/{card_id}` edits a card.
- `PATCH /api/users/{username}/board/cards/{card_id}/move` moves or reorders a card.
- `DELETE /api/users/{username}/board/cards/{card_id}` deletes a card.
- `GET` and `POST /api/users/{username}/ai/chat` read chat history and send a message. The POST body is only `{"message": ...}`; the backend loads the board and the 10 most recent messages. It returns the reply and updated board, or 502 with no changes applied when the AI output or its operations are invalid.
- `DELETE /api/users/{username}/ai/chat/history` clears only that user's chat history.

## Testing

Run backend tests with `uv run pytest -q` from this directory.