# Ralph loop progress

One phase per iteration, in order. A phase is ticked only when its new unit and integration tests exist and backend tests, Vitest, ESLint, TypeScript, and the isolated Playwright run on port 8001 all pass. Each ticked phase has one local commit.

## Checklist

- [x] 1. Real users: sign up, login, logout, hashed passwords (no plaintext), session or token auth. Remove the hardcoded user/password. Each user can only access their own boards and AI chat.
- [ ] 2. Multiple boards per user: create, rename, delete, switch boards. Migrate existing data safely.
- [ ] 3. AI chat works per board (the AI reads and edits only the selected board).
- [ ] 4. Safety: input length limits, a rate limit on the AI endpoint, clear error messages.
- [ ] 5. Docs: update README.md, docs/PLAN.md, docs/database.md, CLAUDE.md.

## Notes

### Phase 1 (done)

- Passwords are hashed with salted `hashlib.scrypt` (stdlib) in `backend/auth.py`; only `scrypt$salt$digest` is stored.
- Sessions: a random token in an HttpOnly, SameSite=Strict cookie (`kanban_session`, 7 days). The `sessions` table stores only the token's SHA-256. Logout deletes the row and clears the cookie.
- Routes are no longer keyed by username: `/api/auth/{signup,login,logout,me}`, `/api/board/...`, `/api/ai/chat`. Every board, chat and `/api/ai/check` route requires a session (401 otherwise) and only reads the session user's data.
- The hardcoded `user`/`password` and the startup demo seed are gone. Each new account gets a starter board with the example cards.
- Migration: `initialize()` adds `users.password_hash` to an existing database. A legacy account with no password (the old `user`) can be claimed by signing up with that username, which keeps its board and chat.
- Tests: `backend/test_auth.py` (new), updated backend tests with a shared `conftest.py`, new Vitest cases for sign-in, sign-up, session restore and sign-out, and Playwright tests for the UI auth flow, taken usernames, and two-user isolation. Each Playwright test signs up its own user.
- Docs (README, AGENTS.md files, docs/) still describe the old sign-in; phase 5 updates them.

## New dependencies

None.

## BLOCKERS

None.
