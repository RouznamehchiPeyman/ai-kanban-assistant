# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Project requirements, technical decisions, color scheme, and coding standards live in `AGENTS.md` (root). Follow them strictly: keep it simple, no over-engineering, no unnecessary defensive code, no emojis, prove root cause before fixing. Directory guides with more detail: `backend/AGENTS.md`, `frontend/AGENTS.md`. The phased plan and its status is `docs/PLAN.md` (Parts 1-15 complete); keep these docs in sync when behavior changes. `backend/test_docs.py` fails if `docs/database-schema.json`, the API list in `backend/AGENTS.md`, or the file lists in the AGENTS.md guides drift from the code.

## Commands

Run the app (Docker, http://localhost:8000, create an account on the sign-in page):

```sh
./scripts/start.sh      # docker compose up --build -d  (start.ps1 on Windows)
./scripts/stop.sh
```

Backend (from repo root):

```sh
uv run --directory backend pytest                                   # all tests
uv run --directory backend pytest test_app.py::test_name -q         # single test
```

Frontend:

```sh
npm --prefix frontend run test:unit                     # Vitest
npm --prefix frontend run test:unit -- src/lib/kanban.test.ts -t "name"   # single file / test
npm --prefix frontend run test:e2e                      # Playwright
npm --prefix frontend run lint
npm --prefix frontend run build                         # static export to frontend/out
```

- `test:e2e` builds and starts a separate compose project (`kanban-playwright`) on port 8001 with a disposable DB (`backend/test-data`), using installed Google Chrome, and tears it down afterwards. Docker must be running. Each test signs up its own user through `page.request`, which shares cookies with the page.
- Automated tests mock OpenAI. `docs/evals/run_evals.py` sends real, billable requests to a running local app (it signs in with `--username` and a password prompt, works on a temporary board, and waits out the AI rate limit); `docs/AI_CHAT_TESTING.md` describes a manual live check.

## Architecture

```text
Browser -> static Next.js (served by FastAPI at /) -> FastAPI /api/* -> SQLite
                                                           \-> OpenAI Responses API
```

- **Single container.** The Dockerfile builds the Next.js app as a static export (`output: "export"`), copies `frontend/out` into `backend/static`, and runs uvicorn on `backend/app.py`. There is no Next.js server at runtime, so no server components/API routes/SSR. The frontend calls same-origin `/api/...` (`frontend/src/lib/api.ts`).
- **Auth.** `POST /api/auth/signup` and `/api/auth/login` set an HttpOnly, SameSite=Strict `kanban_session` cookie (random token, 7 days). Passwords are salted scrypt hashes (`auth.py`); the `sessions` table stores only the token's SHA-256. Every other route depends on `CurrentUser` (401 without a valid session), and board-scoped routes go through `_user_board()`, which returns 404 for a board the user does not own. Routes are `/api/boards` and `/api/boards/{board_id}/...`; the full list is in `backend/AGENTS.md`.
- **Backend modules.** `app.py` (routes, JSON shaping to the frontend board shape, readable 422 messages, AI rate limit), `auth.py` (password hashing, session tokens), `database.py` (`BoardDatabase`: schema, migrations, user/session/board/card/chat operations), `openai_client.py` (OpenAI SDK call, env config, error types), `ai_chat.py` (prompt, structured-output JSON schema, Pydantic validation of the AI response), `limits.py` (input lengths, AI rate limit; `frontend/src/lib/limits.ts` must match, enforced by `test_safety.py`), `rate_limit.py` (in-memory sliding window per user). Tests share fixtures from `backend/conftest.py`.
- **Database.** SQLite path from `KANBAN_DATABASE_PATH` (default `backend/data/kanban.sqlite3`, bind-mounted into the container). `initialize()` creates missing tables and migrates older databases (before accounts, multiple boards, and per-board chat); it seeds nothing, and each new account gets a "My board" board with example cards. Foreign keys enabled on every connection. A user has many boards (the last one cannot be deleted); each board has exactly five fixed columns ordered by position; cards ordered by position within a column. Schema docs: `docs/database.md`, `docs/database-schema.json`.
- **AI chat flow.** The browser sends only the message to `POST /api/boards/{board_id}/ai/chat`. After the ownership check and the rate limit (10 AI requests per user per minute, shared with `/api/ai/check`, 429 with `Retry-After`), the backend loads that board and its last 10 chat messages from SQLite, asks OpenAI for a structured response (`message` plus optional `board_update` operations: create/edit/move/delete cards, rename columns), validates it with Pydantic, then `apply_ai_chat_result` applies all operations and saves the exchange to that board's history in one transaction - any invalid operation rejects the whole update (502, nothing applied). The frontend then re-fetches the board.
- **Config.** `OPENAI_API_KEY` and `OPENAI_MODEL` (default `gpt-6.1-terra`) come from the root `.env`, loaded via compose `env_file`. When running the backend outside Docker, these env vars must be set manually.
- **Frontend state.** `KanbanBoard.tsx` checks the session (`GET /api/auth/me`), shows `SignInForm` when signed out, and owns the board list, the selected board, and all API mutations, passing callbacks to children (`BoardSwitcher`, columns, `AIChatSidebar` keyed by board id); card moves are applied immediately and reverted on failure; other changes update state only after the API succeeds. Errors show the backend's `detail` message. Pure board types/transforms live in `src/lib/kanban.ts`; the unit-test board fixture is `src/test/fixtures.ts`. Drag and drop uses dnd-kit.
