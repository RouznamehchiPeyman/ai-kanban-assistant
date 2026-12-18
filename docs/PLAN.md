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
- [ ] Verify macOS/Linux scripts start and stop the container.
- [ ] Verify the Windows script starts and stops the container.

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

- [x] Separate board persistence from the frontend demo model.
- [x] Propose a SQLite schema for users, one board per user, fixed-order columns, and cards.
- [x] Save the proposed schema as JSON under [docs/](/Users/peymanrouznamehchi/AIEngineer-AICoder/pm/docs).
- [x] Document relationships, identifiers, ordering, constraints, and future multi-user behavior.
- [x] Include startup behavior for creating a missing SQLite database.

Tests:
- [x] Define schema validation cases.
- [x] Define cases for one board per user and card movement.
- [x] Define cases for column renaming and fixed column count.
- [ ] Obtain user sign-off on the schema before starting Part 6.

Success criteria:
- The schema is small, complete, and represents the current board.
- The database approach and JSON schema are documented.
- The user signs off on the schema before backend implementation.

Approval gate:
- [ ] Schema approval pending. Do not start Part 6 until approved.

## Part 6: Kanban backend API

- [ ] Create SQLite models or a small data access layer.
- [ ] Create the database and seed data on first startup.
- [ ] Add routes to read and update a user's board.
- [ ] Support column renaming and card create, edit, move, and delete operations.
- [ ] Enforce one board and five fixed columns per MVP user.
- [ ] Keep API request and response shapes aligned with the frontend board model.

Tests:
- [ ] Test database creation and seeding.
- [ ] Test read, create, edit, rename, move, and delete operations.
- [ ] Test invalid identifiers and invalid card/column operations.
- [ ] Test isolation between users.
- [ ] Test one-board-per-user behavior.

Success criteria:
- A clean database creates successfully.
- The API fully reads and changes the board.
- Backend unit and integration tests pass.

## Part 7: Frontend and backend integration

- [ ] Replace the frontend demo state with API-backed loading and updates.
- [ ] Add concise loading and API error handling.
- [ ] Preserve drag and drop, renaming, editing, creating, and deleting behavior.
- [ ] Synchronize the frontend after successful mutations.
- [ ] Seed or migrate demo board data for the MVP user.

Tests:
- [ ] Test API loading and mutation through the frontend.
- [ ] Test page refresh persistence.
- [ ] Test card movement and editing persist across refresh.
- [ ] Test column renaming persists across refresh.
- [ ] Test backend and frontend failures show usable UI feedback.
- [ ] Run Vitest, Playwright, and backend integration suites.

Success criteria:
- A card or column change survives reload and Docker restart.
- The frontend and API use the same board data model.
- Comprehensive frontend and backend tests pass.

## Part 8: OpenAI connectivity

- [ ] Add the official OpenAI Python SDK to the backend.
- [ ] Read `OPENAI_API_KEY` from the project-root `.env` file; keep `.env` gitignored and add `.env.example` with an empty key placeholder.
- [ ] Read the model from `OPENAI_MODEL`, defaulting to `gpt-6.1-terra`.
- [ ] Add a backend connectivity endpoint or test-only command.
- [ ] Add timeout and basic HTTP error handling.

Tests:
- [ ] Test request construction with a mocked OpenAI response.
- [ ] Test API-key-missing behavior.
- [ ] Test timeout and OpenAI API error handling.
- [ ] Perform a live `2 + 2` connectivity check when an API key is available.

Success criteria:
- The backend returns the model's correct simple answer in the live connectivity check.
- OpenAI API failures are surfaced clearly and do not corrupt board data.

## Part 9: Board-aware AI structured responses

- [ ] Include the current Kanban JSON in each AI request.
- [ ] Include the user's current question and recent conversation history.
- [ ] Define a Structured Output contract containing:
  - [ ] A response message for the user.
  - [ ] An optional complete or patch-style board update.
- [ ] Validate provider output before applying board changes.
- [ ] Apply returned board updates through the backend data layer.
- [ ] Persist valid conversation history for the MVP user or board session.

Tests:
- [ ] Test chat requests contain board JSON and conversation history.
- [ ] Test text-only structured responses.
- [ ] Test create, edit, move, delete, and column rename updates.
- [ ] Test invalid structured output is rejected.
- [ ] Test unknown card or column IDs do not corrupt the board.
- [ ] Test AI output can update multiple cards or columns in one response.

Success criteria:
- The AI receives the full relevant board context.
- Structured output is schema-validated before use.
- Valid updates persist; invalid updates leave the board unchanged.

## Part 10: AI chat sidebar

- [ ] Add a responsive sidebar with an input, send action, and message history.
- [ ] Display loading and error states clearly.
- [ ] Send board context from the backend automatically rather than relying on client-provided board state.
- [ ] Apply valid AI board updates and refresh the board immediately.
- [ ] Keep the sidebar layout readable on desktop and narrow screens.

Tests:
- [ ] Test user message submission.
- [ ] Test assistant response rendering.
- [ ] Test loading and error states.
- [ ] Test a board update returned by the AI refreshes the UI.
- [ ] Test multiple-card updates in one AI response.
- [ ] Run focused unit, integration, and Playwright tests.

Success criteria:
- Users can conduct a complete chat with the board-aware assistant.
- AI-applied changes are visible automatically after the response.
- The sidebar and Kanban remain usable together.
