# Project Management MVP Implementation Plan

## Execution rules

- [ ] Complete phases in order; do not begin the next phase until its user approval gate is satisfied.
- [ ] Keep changes focused on the current phase.
- [ ] Use latest stable, idiomatic libraries that satisfy the project requirements.
- [ ] Add or update tests in the same phase as the behavior.
- [ ] Run the smallest relevant test suite first, then the phase integration suite.
- [ ] Record no secrets in source files or documentation.

## Part 1: Planning and frontend inventory

- [x] Review the project requirements and the existing [AGENTS.md](/Users/peymanrouznamehchi/AIEngineer-AICoder/pm/AGENTS.md).
- [x] Inspect the existing frontend structure, dependencies, board model, components, and test setup.
- [x] Obtain user approval for this plan.
- [x] Create [frontend/AGENTS.md](/Users/peymanrouznamehchi/AIEngineer-AICoder/pm/frontend/AGENTS.md) describing the existing frontend.

Success criteria:
- This document contains an ordered checklist, test gate, and success criterion for every implementation phase.
- The frontend guide accurately describes the current demo and its conventions.
- The user approves the plan before implementation begins.

Approval gate:
- Stop after completing this part and wait for explicit approval.

## Part 2: Docker and backend scaffolding

- [x] Add a Python backend with FastAPI and `uv`.
- [x] Add a root Dockerfile that runs the complete application.
- [x] Add minimal Docker start/stop support for local use.
- [x] Add start and stop scripts for macOS/Linux and Windows in [scripts/](/Users/peymanrouznamehchi/AIEngineer-AICoder/pm/scripts).
- [x] Add a FastAPI health or hello endpoint.
- [x] Configure FastAPI to serve static frontend files after the frontend is built.
- [x] Add backend dependency and test configuration.

Tests:
- [x] Verify FastAPI starts in Docker.
- [x] Verify `/` serves the scaffold page.
- [x] Verify the frontend can call a backend API endpoint.
- [x] Verify macOS/Linux scripts start and stop the container. Tested on macOS.
- [ ] Verify the Windows script starts and stops the container. Not tested, no Windows machine.

Success criteria:
- `docker build` succeeds.
- The container starts locally and serves `/`.
- A frontend or browser request reaches a backend API response.
- Start and stop scripts are usable on their target platforms.

## Part 3: Static frontend integration

- [x] Configure Next.js for static export.
- [x] Update asset and routing configuration for static hosting.
- [x] Build the demo into static output.
- [x] Configure FastAPI to serve that output at `/`.
- [x] Confirm the existing demo Kanban renders in the Docker app.

Tests:
- [x] Run frontend unit tests.
- [x] Run Playwright tests against the Docker-served site.
- [x] Verify the static build contains no server-only runtime dependency.

Success criteria:
- The demo board is available at `/` from the container.
- Drag and drop, column renaming, card creation, and card removal continue to work.
- Existing Vitest and Playwright suites pass.

## Part 4: Dummy sign-in

Superseded by Part 11: the dummy credentials were replaced by real accounts.

- [x] Add a login view that is shown before the board.
- [x] Accept only the dummy credentials `user` and `password`.
- [x] Add a simple signed-in state without adding unnecessary authentication infrastructure.
- [x] Add a logout action that returns to the login view.
- [x] Preserve the board state only in the existing frontend session until persistence is introduced.

Tests:
- [x] Reject incorrect usernames and passwords.
- [x] Accept the dummy credentials.
- [x] Verify board access is hidden before login.
- [x] Verify logout prevents board access until login succeeds again.
- [x] Verify login and logout UI behavior in Playwright.

Success criteria:
- An unauthenticated user sees login rather than the board.
- `user` / `password` grants access.
- Logout works and the authenticated view does not remain accessible.

## Part 5: Database model

The one-board-per-user rule was lifted in Part 12. The current schema is in [database.md](./database.md).

- [x] Separate board persistence from the frontend demo model.
- [x] Propose a SQLite schema for users, one board per user, fixed-order columns, and cards.
- [x] Save the proposed schema as JSON under [docs/](/Users/peymanrouznamehchi/AIEngineer-AICoder/pm/docs).
- [x] Document relationships, identifiers, ordering, constraints, and future multi-user behavior.
- [x] Include startup behavior for creating a missing SQLite database.

Tests:
- [x] Define schema validation cases.
- [x] Define cases for one board per user and card movement.
- [x] Define cases for column renaming and fixed column count.
- [x] Obtain user sign-off on the schema before starting Part 6.

Success criteria:
- The schema is small, complete, and represents the current board.
- The database approach and JSON schema are documented.
- The user signs off on the schema before backend implementation.

Approval gate:
- [x] Schema approved by the user.

## Part 6: Kanban backend API

The one-board rule was lifted in Part 12, and the routes moved under `/api/boards/{board_id}`.

- [x] Create SQLite models or a small data access layer.
- [x] Create the database and seed data on first startup.
- [x] Add routes to read and update a user's board.
- [x] Support column renaming and card create, edit, move, and delete operations.
- [x] Enforce one board and five fixed columns per MVP user.
- [x] Keep API request and response shapes aligned with the frontend board model.

Tests:
- [x] Test database creation and seeding.
- [x] Test read, create, edit, rename, move, and delete operations.
- [x] Test invalid identifiers and invalid card/column operations.
- [x] Test isolation between users.
- [x] Test one-board-per-user behavior.

Success criteria:
- A clean database creates successfully.
- The API fully reads and changes the board.
- Backend unit and integration tests pass.

## Part 7: Frontend and backend integration

- [x] Replace the frontend demo state with API-backed loading and updates.
- [x] Add concise loading and API error handling.
- [x] Preserve drag and drop, renaming, editing, creating, and deleting behavior.
- [x] Synchronize the frontend after successful mutations.
- [x] Seed or migrate demo board data for the MVP user.

Tests:
- [x] Test API loading and mutation through the frontend.
- [x] Test page refresh persistence.
- [x] Test card movement and editing persist across refresh.
- [x] Test column renaming persists across refresh.
- [x] Test backend and frontend failures show usable UI feedback.
- [x] Run Vitest, Playwright, and backend integration suites.

Success criteria:
- A card or column change survives reload and Docker restart.
- The frontend and API use the same board data model.
- Comprehensive frontend and backend tests pass.

## Part 8: OpenAI connectivity

- [x] Add the official OpenAI Python SDK to the backend.
- [x] Read `OPENAI_API_KEY` from the project-root `.env` file; keep `.env` gitignored and add `.env.example` with an empty key placeholder.
- [x] Read the model from `OPENAI_MODEL`, defaulting to `gpt-6.1-terra`.
- [x] Add a backend connectivity endpoint or test-only command.
- [x] Add timeout and basic HTTP error handling.

Tests:
- [x] Test request construction with a mocked OpenAI response.
- [x] Test API-key-missing behavior.
- [x] Test timeout and OpenAI API error handling.
- [x] Perform a live `2 + 2` connectivity check when an API key is available. `/api/ai/check` returned `{"answer":"4"}`.

Success criteria:
- The backend returns the model's correct simple answer in the live connectivity check.
- OpenAI API failures are surfaced clearly and do not corrupt board data.

## Part 9: Board-aware AI structured responses

- [x] Include the current Kanban JSON in each AI request.
- [x] Include the user's current question and recent conversation history.
- [x] Define a Structured Output contract containing:
  - [x] A response message for the user.
  - [x] An optional complete or patch-style board update.
- [x] Validate provider output before applying board changes.
- [x] Apply returned board updates through the backend data layer.
- [x] Persist valid conversation history for the MVP user or board session.

Tests:
- [x] Test chat requests contain board JSON and conversation history.
- [x] Test text-only structured responses.
- [x] Test create, edit, move, delete, and column rename updates.
- [x] Test invalid structured output is rejected.
- [x] Test unknown card or column IDs do not corrupt the board.
- [x] Test AI output can update multiple cards or columns in one response.

Manual real-API test instructions: [AI_CHAT_TESTING.md](./AI_CHAT_TESTING.md).

Success criteria:
- The AI receives the full relevant board context.
- Structured output is schema-validated before use.
- Valid updates persist; invalid updates leave the board unchanged.

## Part 10: AI chat sidebar

- [x] Add a responsive sidebar with an input, send action, and message history.
- [x] Display loading and error states clearly.
- [x] Send board context from the backend automatically rather than relying on client-provided board state.
- [x] Apply valid AI board updates and refresh the board immediately.
- [x] Keep the sidebar layout readable on desktop and narrow screens.

Tests:
- [x] Test user message submission.
- [x] Test assistant response rendering.
- [x] Test loading and error states.
- [x] Test a board update returned by the AI refreshes the UI.
- [x] Test multiple-card updates in one AI response.
- [x] Run focused unit, integration, and Playwright tests.

Success criteria:
- Users can conduct a complete chat with the board-aware assistant.
- AI-applied changes are visible automatically after the response.
- The sidebar and Kanban remain usable together.

## Part 11: Real user accounts

- [x] Add sign-up, sign-in, and sign-out with a session in an HttpOnly, SameSite=Strict cookie.
- [x] Store passwords only as salted scrypt hashes and sessions only as token hashes.
- [x] Remove the hardcoded `user` / `password` and the startup demo seed; give each new account a starter board.
- [x] Require a session for every board and AI route and scope it to the session user.
- [x] Migrate an existing database; the old passwordless `user` account can be claimed by signing up with that username.

Tests:
- [x] Test hashing, sign-up, sign-in errors, sign-out, session expiry, and taken usernames.
- [x] Test that every protected route returns 401 without a session.
- [x] Test that users cannot read or change each other's boards or chat.
- [x] Test the sign-in and sign-up UI, session restore, and two-user isolation in Vitest and Playwright.

Success criteria:
- No plaintext password is stored, and each user reaches only their own data.

## Part 12: Multiple boards per user

- [x] Allow many titled boards per user, listed in creation order.
- [x] Add routes to list, create, read, rename, and delete boards, and move column and card routes under the board.
- [x] Refuse to delete a user's last board.
- [x] Add a board row to the header to switch, rename, create, and delete boards.
- [x] Migrate the single-board schema without losing columns or cards.

Tests:
- [x] Test board create, list, rename, delete, and ownership checks.
- [x] Test the migration keeps every column and card.
- [x] Test switching, creating, renaming, and deleting boards in Vitest and Playwright.

Success criteria:
- A user can manage several boards, and existing data survives the upgrade.

## Part 13: AI chat per board

- [x] Key chat history by board and delete it with the board.
- [x] Send the AI only the selected board and that board's recent history.
- [x] Load the selected board's history in the sidebar and ignore replies for a board the user has left.
- [x] Migrate each user's existing chat history to their oldest board.

Tests:
- [x] Test the AI request contains only the selected board and its history.
- [x] Test each board keeps its own history and the chat migration.
- [x] Test per-board chat across switching and reload in Vitest and Playwright.

Success criteria:
- The AI reads and edits only the selected board.

## Part 14: Safety

- [x] Apply input length limits to every text field on both the backend and the frontend.
- [x] Rate-limit AI requests to 10 per user per minute, returning 429 with `Retry-After`.
- [x] Return readable validation, session, and AI error messages, and explain an unreachable server in the UI.

Tests:
- [x] Test the rate limiter, that rejected requests do not count, and that users have separate limits.
- [x] Test each validation message and that frontend and backend limits match.
- [x] Test the rate limit, ended session, and unreachable server messages in Vitest and Playwright.

Success criteria:
- Oversized input and excess AI requests are refused with a message the user can act on.

## Part 15: Documentation

- [x] Update README.md, CLAUDE.md, the AGENTS.md guides, docs/database.md, docs/database-schema.json, and docs/AI_CHAT_TESTING.md for accounts, multiple boards, per-board chat, and safety.

Tests:
- [x] Test that docs/database-schema.json matches the real schema.
- [x] Test that backend/AGENTS.md lists exactly the API routes and that the guides list every source file.

Success criteria:
- The docs describe the current app, and a test fails if the schema, route, or file lists drift.
