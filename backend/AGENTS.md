# Backend agent guide

## Purpose

This directory contains the FastAPI backend and SQLite data layer. The API owns accounts, sessions, boards, and AI chat data.

## Structure

- `app.py` creates the FastAPI app, initializes SQLite at startup, and defines the auth, board, and AI chat routes. It also turns validation errors into one readable sentence and applies the AI rate limit.
- `auth.py` hashes and verifies passwords with salted `hashlib.scrypt`, and creates session tokens and their SHA-256 hashes.
- `database.py` defines the SQLite schema, migrations, data models, user and session storage, board/card operations, and per-board chat history.
- `openai_client.py` calls the OpenAI Responses API, reads `OPENAI_API_KEY` and `OPENAI_MODEL`, and maps missing-key, timeout, and request failures to errors with user-facing messages and HTTP status codes.
- `ai_chat.py` builds the board-aware prompt and Structured Output schema and validates the AI response with Pydantic.
- `limits.py` defines the input length limits (usernames, passwords, board, column, and card titles, card details, chat messages) and the AI rate limit. Request models and AI operations apply the lengths after trimming.
- `rate_limit.py` is an in-memory sliding-window limiter keyed by user id.
- `static/` holds the Next.js export served from `/`. The Docker build creates it; it is gitignored.
- `conftest.py` provides test clients with a temporary database, a signed-up user, and a fresh rate limiter, plus the shared sign-up and OpenAI mock helpers.
- `test_app.py` tests startup, the board read shape, the column and card routes, and isolation between users.
- `test_auth.py` tests password hashing, sign-up, sign-in, sign-out, session expiry, protected routes, claiming a legacy account, and privacy between users.
- `test_boards.py` tests creating, listing, reading, renaming, and deleting boards, keeping cards on their own board, and board ownership checks.
- `test_database.py` tests schema, constraints, cascading deletes, card ordering, AI result transactions, and each migration.
- `test_openai_client.py` tests OpenAI request construction and error handling with mocks.
- `test_ai_chat.py` tests AI prompt contents, structured response validation, and per-board chat with mocks.
- `test_safety.py` tests the rate limiter, readable validation messages, and that `frontend/src/lib/limits.ts` matches `limits.py`.
- `test_docs.py` checks that `docs/database-schema.json` matches the real schema and that this guide and `frontend/AGENTS.md` list every route and source file.

## Database

- The SQLite file is `backend/data/kanban.sqlite3`, overridable with `KANBAN_DATABASE_PATH`.
- `BoardDatabase.initialize()` creates missing tables and migrates older databases. It seeds no data; each new account gets a "My board" board with example cards.
- Keep SQLite foreign keys enabled for every connection.
- Columns stay fixed at five, ordered by position. Card positions are ordered within each column.
- `apply_ai_chat_result()` applies all AI board operations and saves the user and assistant messages in one transaction; any invalid operation rolls back everything.
- Schema details are in `docs/database.md` and `docs/database-schema.json`.

## Auth

- Signing up or in sets an HttpOnly, SameSite=Strict `kanban_session` cookie holding a random token, valid for 7 days. Only the token's SHA-256 is stored.
- Every route except sign-up, sign-in, and sign-out depends on `current_user` and returns 401 without a valid session: "Please sign in." with no cookie, "Your session has ended. Please sign in again." with an expired or unknown one.
- Board-scoped routes load the board through `_user_board()`, which returns 404 when the board does not belong to the session user.

## API

- `POST /api/auth/signup` creates an account with a starter board and starts a session (201). A taken username returns 409.
- `POST /api/auth/login` starts a session. Wrong credentials return 401.
- `POST /api/auth/logout` deletes the session and clears the cookie (204).
- `GET /api/auth/me` returns the signed-in `{"username": ...}`.
- `GET /api/boards` lists the user's boards as `{"boards": [{"id", "title"}]}` in creation order.
- `POST /api/boards` creates an empty board from `{"title": ...}` (201).
- `GET /api/boards/{board_id}` reads a board in the frontend board-data shape: `id`, `title`, `columns`, `cards`.
- `PATCH /api/boards/{board_id}` renames a board.
- `DELETE /api/boards/{board_id}` deletes a board with its cards and chat (204). Deleting the user's last board returns 409.
- `PATCH /api/boards/{board_id}/columns/{column_id}` renames a column.
- `POST /api/boards/{board_id}/columns/{column_id}/cards` creates a card.
- `PATCH /api/boards/{board_id}/cards/{card_id}` edits a card.
- `PATCH /api/boards/{board_id}/cards/{card_id}/move` moves or reorders a card.
- `DELETE /api/boards/{board_id}/cards/{card_id}` deletes a card.
- `GET /api/ai/check` asks the model "2 + 2" and returns `{"answer": ...}` to verify OpenAI connectivity.
- `GET /api/boards/{board_id}/ai/chat` reads that board's chat history.
- `POST /api/boards/{board_id}/ai/chat` sends a message. The body is only `{"message": ...}`; the backend loads the board and its 10 most recent messages. It returns the reply and updated board, or 502 with no changes applied when the AI output or its operations are invalid.
- `DELETE /api/boards/{board_id}/ai/chat/history` clears only that board's chat history.

## Errors and limits

- Validation errors return 422 with one sentence in `detail`, for example "Title must be at most 200 characters."
- The two AI routes share a limit of 10 requests per user per 60 seconds. Over the limit returns 429 with a `Retry-After` header. The check runs after the board ownership check and body validation, so rejected requests do not count. The limiter is in memory and resets when the app restarts.

## Testing

Run backend tests with `uv run pytest -q` from this directory. Tests mock OpenAI and never send real requests.
