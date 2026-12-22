# Kanban Studio

A multi-board Kanban app with user accounts and an AI assistant that reads and edits the selected board using OpenAI Structured Outputs.

## Demo

<!-- Add a screenshot at docs/images/board.png. -->
![Kanban board](docs/images/board.webp)

<!-- Add a screenshot at docs/images/ai-chat.png. -->
![AI chat](docs/images/ai-chat.webp)

## Features

- Accounts with sign-up, sign-in, and sign-out. Passwords are stored as salted scrypt hashes, and sessions use an HttpOnly cookie. Each user sees only their own boards and chat.
- Multiple boards per user: create, rename, switch, and delete.
- Drag-and-drop cards across each board's five fixed, renameable columns.
- AI chat per board that can create, edit, move, and delete cards, and rename columns. Each board keeps its own conversation.
- Input length limits, an AI rate limit of 10 requests per user per minute, and readable error messages.
- Persistent accounts, boards, and conversations stored in SQLite.
- Responsive layout that places chat beside the board on wide screens and below it when space is limited.

## Architecture

```text
Browser → Next.js frontend → FastAPI backend → SQLite
                                  └──────────→ OpenAI API
```

FastAPI serves the static Next.js frontend and provides the auth, board, and chat APIs. When a user sends a chat message, the backend checks that the selected board belongs to them and loads that board and its conversation history from SQLite; the browser does not send board data. The backend sends the board JSON, message, and recent history to OpenAI, then validates the structured response with Pydantic. It applies all valid board changes in one SQLite transaction, or rejects the update without applying partial changes.

## Tech stack

Next.js, TypeScript, FastAPI, Python, uv, SQLite, OpenAI API, Docker, Vitest, and Playwright.

## Run locally

1. Copy `.env.example` to `.env` and add your `OPENAI_API_KEY` to `.env`. Keep `.env` private and do not commit it.
2. Start the app:

   ```sh
   ./scripts/start.sh
   ```

3. Open [http://localhost:8000](http://localhost:8000).
4. Create an account, or sign in to an existing one.

The app runs in Docker. Stop it with `./scripts/stop.sh`.

An existing database from an earlier version is migrated when the app starts. Its old `user` board and chat are kept; create an account named `user` to claim them.

## Testing

Run backend tests:

```sh
uv run --directory backend pytest
```

Run frontend unit tests:

```sh
npm --prefix frontend run test:unit
```

Playwright starts a dedicated Docker app on port 8001 with a disposable SQLite database, uses the installed Google Chrome, and stops that test app when the suite finishes:

```sh
npm --prefix frontend run test:e2e
```

Automated AI tests use mocks and do not make real OpenAI requests. `docs/evals/run_evals.py` runs live, billable AI checks against a running app, and [docs/AI_CHAT_TESTING.md](docs/AI_CHAT_TESTING.md) describes a manual check.

## Limitations

- The app is designed for local use over plain HTTP and is not production-ready: the session cookie is not marked `Secure`, and there is no password reset or account deletion.
- The AI rate limit is kept in memory, so it resets when the app restarts.
- The selected board is not remembered; the first board opens after a reload.

## Roadmap

- Set up continuous integration with GitHub Actions.
- Prepare and deploy a hosted version, served over HTTPS with `Secure` cookies.

## Credits

Started from the starter template of Ed Donner's AI Coder course. Parts 1-10 implemented by Peyman Rouznamehchi.
