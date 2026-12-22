# Code review

Date: 2026-12-20. Scope: the whole repository at commit `3c9ec2a` (backend, frontend, Docker, scripts, tests, docs).

## Status

Checked on 2026-12-22 against the code at commit `6f66e05`. Sixteen items are fixed. M4 is still open.

| Check | Result |
|-------|--------|
| Backend tests | 56 passed |
| Frontend unit tests | 26 passed |
| ESLint | clean |
| TypeScript | clean |
| Playwright | not run |

| Item | Status | Fixed in | Notes |
|------|--------|----------|-------|
| H1 | Fixed | `483fe5d` | Columns are keyed by id and title. A unit test covers an AI column rename. |
| H2 | Fixed | `483fe5d` | Edit loads the current card values. Covered in `KanbanCard.test.tsx` and `KanbanBoard.test.tsx`. |
| H3 | Fixed | `483fe5d` | Empty details are accepted and the `"No details yet."` placeholder is gone. Backend test added. |
| H4 | Fixed | `483fe5d` | The reply length limit is removed. Backend test added. |
| M1 | Fixed | `483fe5d` | The database layer receives `BoardOperation` objects and only checks that IDs belong to the board. |
| M2 | Fixed | `319d7c1` | Board and chat-history routes are `def`. `chat_with_board` stays `async def` as planned, so its database calls still run on the event loop. |
| M3 | Fixed | `319d7c1` | Limits live in `backend/limits.py` and apply after trimming. Tests added. `frontend/src/lib/limits.ts` repeats the same values. Since `e94a9d5`, `backend/test_safety.py` fails if they differ. |
| M4 | Open | - | Still a 15-second timeout with `max_retries=0`. No latency measurement has been recorded yet. |
| M5 | Fixed | `319d7c1` | Non-JSON error bodies fall back to the status message. Covered in `api.test.ts`. |
| M6 | Fixed | `319d7c1` | `_column_reference` is a plain comprehension. |
| L1 | Fixed | `6f66e05` | `createId`, `/api/hello` and four test-only database methods are removed, and `initialData` moved to `src/test/fixtures.ts`. `create_user`, `create_board` and `get_board` are kept for test setup. |
| L2 | Fixed | `6f66e05` | One API call. Unset `instructions` and `text` are omitted. |
| L3 | Fixed | `6f66e05` | Moves between columns use `_rewrite_card_order` for both columns. |
| L4 | Fixed | `6f66e05` | Moves apply immediately and revert if the save fails. No test covers the revert. |
| L5 | Fixed | `6f66e05` | `KeyboardSensor` with `sortableKeyboardCoordinates` is registered. No test covers it. |
| L6 | Fixed | `6f66e05` | Both files are removed from git, and their folders are in `.gitignore`. |
| L7 | Fixed | `6f66e05` | `frontend/README.md` points to `./scripts/start.sh`. |

Test gaps: new tests cover props changing after a refresh, empty details, long replies and the input limits. There is still no end-to-end test for an AI column rename shown in the column input.

## Summary

The codebase is small, readable, and consistent with the plan. SQL is parameterized, React escapes all rendered text, the app binds only to `127.0.0.1`, and AI board changes are applied in one transaction with ownership checks. The main problems are two confirmed frontend state bugs that show stale data after the AI changes the board, AI validation rules that reject reasonable requests, and validation logic that is duplicated across layers.

Current checks:

| Check | Result |
|-------|--------|
| Backend tests (`uv run --directory backend pytest`) | 49 passed |
| Frontend unit tests (`npm run test:unit`) | 19 passed |
| ESLint (`npm run lint`) | clean |
| TypeScript (`npx tsc --noEmit`) | clean |
| Playwright (`npm run test:e2e`) | not run for this review (needs a Docker build) |

"Confirmed" below means the behavior was reproduced during the review with a temporary test or script. The temporary files were removed.

## High priority

### H1. Column title input goes stale after the board refreshes (confirmed)

`frontend/src/components/KanbanColumn.tsx:36` initializes `titleDraft` from `column.title` once. When the AI renames a column and `loadBoard()` refreshes the board, the header pills show the new name, but the column's title input keeps the old one. If the user then focuses and blurs the input, nothing is saved, so the two stay out of sync until a page reload. Reproduced by re-rendering `KanbanColumn` with a new title: the input still read `Old`.

Action: in `KanbanBoard.tsx:375`, key each column by id and title (`key={`${column.id}:${column.title}`}`) so the draft resets when the title changes. Add a unit test that re-renders with a new title.

### H2. Card edit form opens with stale values (confirmed)

`frontend/src/components/KanbanCard.tsx:21-22` initializes the `title` and `details` state once. After the AI edits a card, the card displays the new text, but clicking Edit fills the form with the old text, and saving it would undo the AI's change. Reproduced: after re-rendering with title `New`, the edit input contained `Old`.

Action: set the form state from `card` when entering edit mode (in the Edit button's `onClick`, call `setTitle(card.title)` and `setDetails(card.details)`), and add a unit test.

### H3. AI cannot create cards without details or clear details (confirmed)

`backend/ai_chat.py:199-200` and `:218` require non-blank `details` for `create_card` and `edit_card`, and `backend/database.py:490` and `:500` enforce the same rule again. A request such as "add a card called Fix login" makes the model invent details or fail with a 502. The model also cannot change only a card's title when the card's details are empty. The manual UI works around a similar gap by storing the placeholder text "No details yet." (`frontend/src/components/KanbanBoard.tsx:172`), which writes UI text into the data.

Action: allow an empty string for `details` in both operations and in the database layer, and remove the `"No details yet."` fallback so empty details are stored as `""`.

### H4. A long AI reply discards valid board changes (confirmed)

`backend/ai_chat.py:229` sets `max_length=500` on the reply message. The JSON schema sent to OpenAI does not state this limit, so a 501-character reply fails validation and the whole response, including valid board operations, is rejected with a 502.

Action: remove `max_length`. The instructions already ask for a short message.

## Medium priority

### M1. AI operations are validated twice

`BoardOperation` (`backend/ai_chat.py:180-223`) validates types, required fields, and positions. `app.py:212-214` then converts the operations to dicts with `model_dump()`, and `BoardDatabase.apply_ai_chat_result` (`backend/database.py:481-545`) re-checks the type, required text, and position with `_required_operation_text` and `_invalid_operation`. This is duplicate defensive code that must change in two places (see H3).

Action: pass `BoardOperation` objects to the database layer and keep only the checks that need the database: that card and column IDs belong to the user's board.

### M2. Blocking SQLite calls run on the event loop

All routes in `backend/app.py` are `async def` but call the synchronous `sqlite3` layer, which blocks the event loop for every database call. FastAPI runs plain `def` routes in a thread pool.

Action: change the board and chat-history routes to `def`. Keep `chat_with_board` and `openai_connectivity_check` as `async def` because they await OpenAI.

### M3. No input limits on titles, details, or chat messages (confirmed)

`backend/app.py:35-46` accepts empty strings: creating a card with title `""` returned 201, and renaming a column to `""` returned 200. `AIChatRequest.message` (`backend/ai_chat.py:169`) has no maximum length, so a 200,000-character message was accepted and would be sent to OpenAI at the user's cost. On the frontend, `KanbanCard.tsx:33` trims the title after the browser's `required` check, so a title of spaces is sent as `""`.

Action: add `Field(min_length=1, max_length=...)` to the request title fields and a `max_length` to the chat message, applied to the trimmed value. Use a single limit constant per field.

### M4. OpenAI timeout and retries may be too strict (not verified live)

`backend/openai_client.py:7` and `:37` set a 15-second timeout and `max_retries=0`. A structured-output request with board context can take longer, and a transient 429 or 5xx response fails immediately.

Action: measure real response times with `docs/evals/run_evals.py`. If needed, raise the timeout (for example to 60 seconds) and use the SDK's default retries.

### M5. Non-JSON error responses show a confusing message

`frontend/src/lib/api.ts:18` calls `response.json()` on every error response. An unhandled server error returns plain-text `Internal Server Error`, so the user sees a JSON parse error instead of the status.

Action: use `await response.json().catch(() => ({}))` so the existing fallback message is used.

### M6. Defensive checks on data the backend builds itself

`_column_reference` (`backend/ai_chat.py:149-163`) type-checks a board dict that `app.py:_board_json` has just built. It can only fail if the backend itself is wrong, and its `ValueError` would surface as an unhandled 500.

Action: build the column reference with a simple comprehension, or pass the `Board` object and build both the board JSON and the reference from it.

## Low priority

- **L1. Unused or test-only code.**
  - `createId` (`frontend/src/lib/kanban.ts:164`) is not used anywhere.
  - `initialData` (`kanban.ts:18-72`) is only a test fixture but ships in the production module.
  - Only tests use `create_user`, `get_user`, `update_user`, `delete_user`, `create_board`, `get_board` and `delete_board` in `backend/database.py`; the app never calls them.
  - `/api/hello` (`backend/app.py:164`) is leftover scaffolding.

  Action: delete `createId` and `/api/hello` and move `initialData` into the test folder. Remove the test-only database methods, or keep the few the tests genuinely need for setup.
- **L2. Two branches in `create_openai_response`.** `backend/openai_client.py:40-48` calls the API in two ways, and the first branch silently ignores `instructions`. Action: make one call and pass `instructions` and `text` only when they are set.
- **L3. Card move logic is hard to follow.** The cross-column branch of `move_card` (`backend/database.py:391-407`) uses its own offset arithmetic instead of the existing `_rewrite_card_order` helper. Action: after removing and inserting the card ID in memory, call `_rewrite_card_order` for the source and target columns.
- **L4. Drag and drop is not optimistic.** `KanbanBoard.tsx:132-139` waits for the API before updating state, so a dropped card snaps back and then jumps into place. Action: apply `nextColumns` immediately and restore the previous columns if the save fails.
- **L5. Keyboard drag and drop.** Only `PointerSensor` is registered (`KanbanBoard.tsx:55-59`), but cards get `role="button"` and `tabIndex` from dnd-kit, which suggests keyboard support that does not exist. Action: add `KeyboardSensor` with `sortableKeyboardCoordinates`.
- **L6. Committed generated files.**
  - `backend/static/index.html` is the old scaffold page. Docker overwrites it, but running uvicorn outside Docker serves that stale page.
  - `frontend/test-results/.last-run.json` is Playwright output.

  Action: remove both from git and add `backend/static/` and `frontend/test-results/` to `.gitignore`.
- **L7. Frontend README is misleading.** `frontend/README.md` says to run `npm run dev`, but the dev server has no `/api` backend, so the board fails to load. Action: point to `./scripts/start.sh`, or add a Next.js dev rewrite to `http://127.0.0.1:8000` if a hot-reload workflow is wanted.

## Accepted for the MVP (no action)

- The API has no authentication, and the username in the URL is trusted. This is documented in `README.md` under Limitations.
- Each database method opens its own connection, so route-level "check then update" steps run in separate transactions. With one local user this cannot cause a conflict.
- The container runs as root and has no health check. It is acceptable for local use only.
- Board text is sent to the model and could contain prompt-injection text. Its effect is limited to the user's own board, and every operation is checked against that board.

## Test gaps

- No test covers props changing after a board refresh. Adding one would have caught H1 and H2.
- No end-to-end test covers an AI column rename being shown in the column input.
- No tests cover the empty-details and long-message cases (H3, H4) or the input limits (M3).

## Suggested order

1. Fix H1 and H2 with their unit tests.
2. Fix H3, H4, and M1 together, since they touch the same validation code.
3. Add the input limits (M3) and the error-body fallback (M5).
4. Change the routes to `def` (M2), simplify the code in M6 and L1-L3, then clean up the repository (L6, L7).
5. Measure AI latency, then decide on M4.
