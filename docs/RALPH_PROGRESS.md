# Ralph loop progress

One phase per iteration, in order. A phase is ticked only when its new unit and integration tests exist and backend tests, Vitest, ESLint, TypeScript, and the isolated Playwright run on port 8001 all pass. Each ticked phase has one local commit.

## Checklist

- [x] 1. Real users: sign up, login, logout, hashed passwords (no plaintext), session or token auth. Remove the hardcoded user/password. Each user can only access their own boards and AI chat.
- [x] 2. Multiple boards per user: create, rename, delete, switch boards. Migrate existing data safely.
- [x] 3. AI chat works per board (the AI reads and edits only the selected board).
- [x] 4. Safety: input length limits, a rate limit on the AI endpoint, clear error messages.
- [x] 5. Docs: update README.md, docs/PLAN.md, docs/database.md, CLAUDE.md.

## Notes

### Phase 1 (done)

- Passwords are hashed with salted `hashlib.scrypt` (stdlib) in `backend/auth.py`; only `scrypt$salt$digest` is stored.
- Sessions: a random token in an HttpOnly, SameSite=Strict cookie (`kanban_session`, 7 days). The `sessions` table stores only the token's SHA-256. Logout deletes the row and clears the cookie.
- Routes are no longer keyed by username: `/api/auth/{signup,login,logout,me}`, `/api/board/...`, `/api/ai/chat`. Every board, chat and `/api/ai/check` route requires a session (401 otherwise) and only reads the session user's data.
- The hardcoded `user`/`password` and the startup demo seed are gone. Each new account gets a starter board with the example cards.
- Migration: `initialize()` adds `users.password_hash` to an existing database. A legacy account with no password (the old `user`) can be claimed by signing up with that username, which keeps its board and chat.
- Tests: `backend/test_auth.py` (new), updated backend tests with a shared `conftest.py`, new Vitest cases for sign-in, sign-up, session restore and sign-out, and Playwright tests for the UI auth flow, taken usernames, and two-user isolation. Each Playwright test signs up its own user.
- Docs (README, AGENTS.md files, docs/) still describe the old sign-in; phase 5 updates them.

### Phase 2 (done)

- `boards` has a `title` and `created_at` and no longer has `UNIQUE (user_id)`. Boards list in creation order. A new account gets one starter board, "My board", with the example cards; boards created later have the five default columns and no cards.
- Migration: an existing single-board database is rebuilt with SQLite's documented table rebuild, with foreign keys off; with them on, dropping the old table would cascade-delete every column and card (a test proves this fails without the pragma). Existing boards get the title "My board". Checked on a scratch copy of the real dev database: same row counts, no foreign key violations.
- API: `GET/POST /api/boards`, `GET/PATCH/DELETE /api/boards/{id}`, and all column and card routes under `/api/boards/{id}/...`. Every route checks that the board belongs to the session user (404 otherwise). Deleting the only board returns 409.
- The chat POST moved to `/api/boards/{id}/ai/chat`, so the AI already reads and edits only the selected board. Chat history is still per user; phase 3 makes it per board.
- UI: a board row in the header (select, title input, New board, Delete board with a confirm). Copy that said "single board" now says "multi-board". The selected board is not remembered across reloads; the first board opens.
- Tests: `backend/test_boards.py` (new), migration and board tests in `test_database.py`, selected-board chat tests in `test_ai_chat.py`, Vitest board switching, create, rename, failed rename, and delete, API client board tests, and a Playwright board create, rename, switch, reload, and delete test.

### Phase 3 (done)

- `ai_chat_messages` is keyed by `board_id` (cascade on board delete) instead of `user_id`. Each board has its own history, and the AI request for a board contains only that board and its last 10 messages.
- Migration: the chat table is rebuilt and each user's messages move to their first (oldest) board, the board they had before multiple boards. Messages of a user with no board are dropped, since they cannot be attached anywhere.
- API: `GET /api/boards/{id}/ai/chat`, `POST /api/boards/{id}/ai/chat`, `DELETE /api/boards/{id}/ai/chat/history`; the user-level `/api/ai/chat` routes are gone.
- UI: the chat sidebar is keyed by board, so switching boards loads that board's history. A reply that arrives after the user switched boards is ignored, so it cannot reload the old board (a Vitest case fails without the guard).
- `docs/evals/run_evals.py` now signs in (`--username`, password prompt) and runs on a temporary board that it deletes afterward with its cards and chat. Smoke-tested against a local backend with no OpenAI key (stops at the first chat call with 503, then deletes the board); not run live.
- Tests: chat migration and per-board history in `test_database.py`, per-board AI context and history in `test_ai_chat.py`, updated auth and privacy tests, Vitest per-board history and stale-reply cases, API path tests, and a Playwright test with a separate chat per board across switching and reload.
- `docs/AI_CHAT_TESTING.md` still shows the old routes; phase 5 updates it.

### Phase 4 (done)

- Input limits: every text field already had a maximum on both sides (cards, columns, boards, chat, username, password). New: a backend test reads `frontend/src/lib/limits.ts` and fails if any `*_LENGTH` value differs from `backend/limits.py`, which closes the "kept in step by hand" gap from the code review. Vitest now also covers the sign-in and board title caps.
- Rate limit: `backend/rate_limit.py` is an in-memory sliding window per user (10 AI requests per 60 seconds, in `limits.py`), shared by `POST /api/boards/{id}/ai/chat` and `GET /api/ai/check`. It is checked after the board ownership check and body validation, so 404 and 422 do not use it up. Over the limit returns 429 with `Retry-After` and "Too many AI requests. Please wait N seconds and try again." In memory suits the single-process app; it resets on restart.
- Clear errors: validation errors return one sentence in `detail` (for example "Title must be at most 200 characters.", "Username must be at least 3 characters.") instead of FastAPI's error list. A missing session says "Please sign in."; an expired or unknown one says "Your session has ended. Please sign in again." OpenAI and AI-output errors are worded for users. The frontend says "Could not reach the server..." when fetch fails, and uses a plain fallback when an error has no detail.
- `docs/evals/run_evals.py` waits for `Retry-After` and retries on 429, since it sends 15 AI requests. Checked against a local backend with no OpenAI key (10 requests counted, the 11th waited 60 seconds and retried).
- Tests: `backend/test_safety.py` (rate limiter unit tests with a fake clock, chat and check rate limiting per user, rejected requests not counted, readable validation messages, malformed JSON, frontend and backend limit parity), updated message assertions, Vitest for the rate limit message, unreachable server, and input caps, and Playwright for readable API messages, an ended session, the AI rate limit (mocked), and an aborted request.

### Phase 5 (done)

- Updated README.md, CLAUDE.md, AGENTS.md (root, backend, frontend), docs/PLAN.md (Parts 11-15 added; Parts 4-6 marked as superseded where they no longer hold), docs/database.md (sessions, many boards, per-board chat, a Migrations section), docs/database-schema.json (version 2), and docs/AI_CHAT_TESTING.md (now uses a throwaway account and a cookie file; its commands were run against a local backend with no OpenAI key and reached the expected 503). The code review's M3 note now points to the limits parity test.
- Fixed the page metadata description in `frontend/src/app/layout.tsx`, which still said "single-board" after phase 2.
- Tests: `backend/test_docs.py` (new) checks that `docs/database-schema.json` matches the schema `initialize()` creates (tables, columns, types, keys, nullability, foreign keys, unique constraints, indexes, relationships), that `backend/AGENTS.md` lists exactly the API routes the app serves, and that the backend and frontend guides name every source file. All three failed against the old docs before the update.
- The README credit line ("Parts 1-10 implemented by ...") is the owner's own attribution and was left unchanged.

## New dependencies

None.

## BLOCKERS

None.
