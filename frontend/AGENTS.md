# Frontend agent guide

## Purpose

This directory contains the Next.js Kanban MVP. The board loads and saves through the FastAPI backend; the dummy sign-in remains client-side only.

## Structure

- `src/app/page.tsx` renders `KanbanBoard`.
- `src/app/layout.tsx` defines metadata and loads the display and body fonts.
- `src/app/globals.css` defines the Tailwind import and project color variables.
- `src/components/KanbanBoard.tsx` loads the signed-in user's board and coordinates API-backed updates and drag and drop.
- `src/components/AIChatSidebar.tsx` loads saved chat history, sends AI messages, requests a board refresh after each reply, and confirms before clearing chat history.
- `src/components/KanbanColumn.tsx` renders an editable column and new-card form.
- `src/components/KanbanCard.tsx` renders a sortable card with edit and remove actions.
- `src/components/KanbanCardPreview.tsx` renders the drag overlay.
- `src/components/NewCardForm.tsx` owns the add-card form state.
- `src/lib/api.ts` contains same-origin requests to the FastAPI board API for user `user`.
- `src/lib/limits.ts` defines input length limits that match `backend/limits.py`.
- `src/lib/kanban.ts` defines board types and card movement helpers.

## Current behavior

- The board has five fixed demo columns: Backlog, Discovery, In Progress, Review, and Done.
- A login view gates the board and accepts only the dummy credentials `user` / `password`; sign-in state is held in React memory.
- Column titles can be renamed and saved through the API.
- Cards support drag and drop, reordering, cross-column movement, creation, editing, and removal through the API.
- `@dnd-kit/core` and `@dnd-kit/sortable` implement drag and drop.
- Sign-in state is held in React memory and accepts only `user` / `password`; signing out returns to login.
- The board is loaded after sign-in from `/api/users/user/board`; successful changes are sent to the API and reflected in React state.
- The AI chat sidebar loads history from `/api/users/user/ai/chat` and sends only the user's message to that endpoint; the backend supplies the board context.
- Clearing chat requires confirmation and removes only saved conversation history; it does not change board data.
- The full-width header sits above the board and chat. At 1280px and wider, the 360px chat sidebar is sticky beside the board; at 1440px all five columns fit without horizontal scrolling. Below 1280px, the chat stacks below the board. Successful replies trigger a fresh board read from the API.
- Loading and API failures are shown in the board UI; failed changes do not replace the displayed board state.
- The backend seeds the SQLite database with the demo board on first startup; the host file is `backend/data/kanban.sqlite3` and is mounted into the container.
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
- `npm run test:e2e` starts a dedicated Docker app on port 8001 with a disposable SQLite database, runs Playwright using installed Chrome, then stops the test container.
- `npm run test:all` runs unit and end-to-end tests.
- `npm run lint` runs ESLint.
- `npm run build` creates a production Next.js build.
