# Frontend agent guide

## Purpose

This directory contains the existing Next.js Kanban demo. It is a client-side MVP before Docker, authentication, API persistence, and AI features are integrated.

## Structure

- `src/app/page.tsx` renders `KanbanBoard`.
- `src/app/layout.tsx` defines metadata and loads the display and body fonts.
- `src/app/globals.css` defines the Tailwind import and project color variables.
- `src/components/KanbanBoard.tsx` owns the in-memory board and coordinates drag and drop.
- `src/components/KanbanColumn.tsx` renders a column and new-card form.
- `src/components/KanbanCard.tsx` renders a sortable card and remove action.
- `src/components/KanbanCardPreview.tsx` renders the drag overlay.
- `src/components/NewCardForm.tsx` owns the local add-card form state.
- `src/lib/kanban.ts` defines board types, demo data, and card movement helpers.

## Current behavior

- The board has five fixed demo columns: Backlog, Discovery, In Progress, Review, and Done.
- Column titles are editable with controlled inputs.
- Cards support drag and drop, reordering, cross-column movement, creation, and removal.
- `@dnd-kit/core` and `@dnd-kit/sortable` implement drag and drop.
- Board state is held only in React state in `KanbanBoard`; it does not persist or call a backend.
- Demo data is exported as `initialData` from `src/lib/kanban.ts`.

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
- Keep mutations in `KanbanBoard` and pass focused callbacks into child components.
- Preserve the project color variables and existing component naming patterns.
- Keep client components explicitly marked with `"use client"` when they use browser or React state APIs.
- Add unit coverage for pure data behavior and component interaction coverage for UI behavior.

## Testing

- `npm run test:unit` runs Vitest.
- `npm run test:e2e` runs Playwright against `http://127.0.0.1:3000`.
- `npm run test:all` runs unit and end-to-end tests.
- `npm run lint` runs ESLint.
- `npm run build` creates a production Next.js build.
