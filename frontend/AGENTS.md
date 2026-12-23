# Frontend agent guide

## Purpose

This directory contains the Next.js Kanban app. Accounts, boards, and chat load and save through the FastAPI backend, which keeps the session in an HttpOnly cookie.

## Structure

- `src/app/page.tsx` renders `KanbanBoard`.
- `src/app/layout.tsx` defines metadata and loads the display and body fonts.
- `src/app/globals.css` defines the Tailwind import and project color variables.
- `src/components/KanbanBoard.tsx` checks the session, loads the user's boards and the selected board, and coordinates API-backed updates and drag and drop.
- `src/components/SignInForm.tsx` renders the sign-in and create-account forms.
- `src/components/BoardSwitcher.tsx` renders the board select, board title input, and New board and Delete board buttons.
- `src/components/AIChatSidebar.tsx` loads the selected board's chat history, sends AI messages, requests a board refresh after each reply, and confirms before clearing chat history.
- `src/components/KanbanColumn.tsx` renders an editable column and new-card form.
- `src/components/TitleInput.tsx` is the board and column title input; it saves on blur or Enter and restores the title when a save fails.
- `src/components/KanbanCard.tsx` renders a sortable card with edit and remove actions.
- `src/components/KanbanCardPreview.tsx` renders the drag overlay.
- `src/components/NewCardForm.tsx` owns the add-card form state.
- `src/lib/api.ts` contains same-origin requests to the auth, board, and chat API, and turns failed requests into errors with readable messages.
- `src/lib/errors.ts` turns a caught error into its display message.
- `src/lib/limits.ts` defines input length limits that match `backend/limits.py`; `backend/test_safety.py` fails if they differ.
- `src/lib/kanban.ts` defines board types and card movement helpers.

## Current behavior

- On load, `GET /api/auth/me` restores an existing session; otherwise a sign-in view gates the board. Users can create an account or sign in; signing out calls the API and returns to sign-in.
- Each user can have many boards. The board row in the header switches, renames, creates ("Untitled board"), and deletes boards; deleting asks for confirmation and is disabled for the last board. The first board opens after sign-in or reload.
- Each board has five fixed columns, by default Backlog, Discovery, In Progress, Review, and Done.
- Column titles can be renamed and saved through the API.
- Cards support drag and drop, reordering, cross-column movement, creation, editing, and removal through the API.
- `@dnd-kit/core` and `@dnd-kit/sortable` implement drag and drop.
- The selected board is loaded from `/api/boards/{id}`; successful changes are sent to that board's API routes and reflected in React state.
- The AI chat sidebar is keyed by board id. It loads history from `/api/boards/{id}/ai/chat` and sends only the user's message there; the backend supplies the board context. A reply that arrives after the user switched boards is ignored.
- Clearing chat requires confirmation and removes only saved conversation history; it does not change board data.
- The full-width header sits above the board and chat. At 1280px and wider, the 360px chat sidebar is sticky beside the board; at 1440px all five columns fit without horizontal scrolling. Below 1280px, the chat stacks below the board. Successful replies trigger a fresh board read from the API.
- Loading and API failures are shown in the board UI with the backend's message, such as a validation, session, or AI rate limit message; failed changes do not replace the displayed board state. An unreachable server shows "Could not reach the server...".
- Text inputs use `maxLength` from `src/lib/limits.ts`.
- A new account starts with one board of example cards created by the backend; the host database file is `backend/data/kanban.sqlite3` and is mounted into the container.
- `initialData` in `src/test/fixtures.ts` is a unit-test fixture; production board state comes from the API.
- Card moves update the board immediately and are reverted if the API request fails. Cards can also be moved with the keyboard.

## Stack

- Next.js 16
- React 19
- TypeScript
- Tailwind CSS 4
- dnd-kit
- Vitest and Testing Library
- Playwright

## Conventions

- Use the `@/` TypeScript alias for imports inside `src`.
- Keep board types and pure board transformations in `src/lib/kanban.ts`.
- Keep API mutations in `KanbanBoard` and pass focused callbacks into child components.
- Preserve the project color variables and existing component naming patterns.
- Keep client components explicitly marked with `"use client"` when they use browser or React state APIs.
- Add unit coverage for pure data behavior and component interaction coverage for UI behavior.

## Testing

- `npm run test:unit` runs Vitest.
- `npm run test:e2e` starts a dedicated Docker app on port 8001 with a disposable SQLite database, runs Playwright using installed Chrome, then stops the test container. Each test signs up its own user, and AI replies are mocked with route handlers.
- `npm run test:all` runs unit and end-to-end tests.
- `npm run lint` runs ESLint.
- `npm run build` creates a production Next.js build.
