# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Project requirements, technical decisions, color scheme, and coding standards live in `AGENTS.md` (root). Follow them strictly: keep it simple, no over-engineering, no unnecessary defensive code, no emojis, prove root cause before fixing. Directory guides with more detail: `backend/AGENTS.md`, `frontend/AGENTS.md`. The phased plan and its status is `docs/PLAN.md` (Parts 1-10 complete); keep these docs in sync when behavior changes.

## Commands

Run the app (Docker, http://localhost:8000, sign in with `user` / `password`):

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

- `test:e2e` builds and starts a separate compose project (`kanban-playwright`) on port 8001 with a disposable DB (`backend/test-data`), using installed Google Chrome, and tears it down afterwards. Docker must be running.
- Automated tests mock OpenAI. `docs/evals/run_evals.py` sends real, billable requests to a running local app; `docs/AI_CHAT_TESTING.md` describes a manual live check.

## Architecture

```text
Browser -> static Next.js (served by FastAPI at /) -> FastAPI /api/* -> SQLite
                                                           \-> OpenAI Responses API
```

- **Single container.** The Dockerfile builds the Next.js app as a static export (`output: "export"`), copies `frontend/out` into `backend/static`, and runs uvicorn on `backend/app.py`. There is no Next.js server at runtime, so no server components/API routes/SSR. The frontend calls same-origin `/api/...` (`frontend/src/lib/api.ts`), hardcoded to user `user`.
- **Auth is client-only.** Sign-in is checked in React state; the backend API is keyed by `{username}` in the URL with no auth.
- **Backend modules.** `app.py` (routes, JSON shaping to the frontend board shape), `database.py` (`BoardDatabase`: schema, seed, all board/card/chat operations), `openai_client.py` (OpenAI SDK call, env config, error types), `ai_chat.py` (prompt, structured-output JSON schema, Pydantic validation of the AI response).
- **Database.** SQLite path from `KANBAN_DATABASE_PATH` (default `backend/data/kanban.sqlite3`, bind-mounted into the container). `initialize()` creates tables and seeds the demo board only for a new DB file. Foreign keys enabled on every connection. Exactly five fixed columns ordered by position; cards ordered by position within a column. Schema docs: `docs/database.md`, `docs/database-schema.json`.
- **AI chat flow.** The browser sends only the message. The backend loads the board and last 10 chat messages from SQLite, asks OpenAI for a structured response (`message` plus optional `board_update` operations: create/edit/move/delete cards, rename columns), validates it with Pydantic, then `apply_ai_chat_result` applies all operations and saves the exchange in one transaction - any invalid operation rejects the whole update (502, nothing applied). The frontend then re-fetches the board.
- **Config.** `OPENAI_API_KEY` and `OPENAI_MODEL` (default `gpt-6.1-terra`) come from the root `.env`, loaded via compose `env_file`. When running the backend outside Docker, these env vars must be set manually.
- **Frontend state.** `KanbanBoard.tsx` owns board state and all API mutations, passing callbacks to children; card moves are applied immediately and reverted on failure; other changes update state only after the API succeeds. Pure board types/transforms live in `src/lib/kanban.ts`; the unit-test board fixture is `src/test/fixtures.ts`. Drag and drop uses dnd-kit.
