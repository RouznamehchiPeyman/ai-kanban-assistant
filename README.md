# Kanban Studio

A Kanban board with an AI assistant that reads and edits the board using OpenAI Structured Outputs.

## Demo

<!-- Add a screenshot at docs/images/board.png. -->
![Kanban board](docs/images/board.webp)

<!-- Add a screenshot at docs/images/ai-chat.png. -->
![AI chat](docs/images/ai-chat.webp)

## Features

- Drag-and-drop cards across a board with five fixed, renameable columns.
- Persistent board and conversation data stored in SQLite.
- AI chat that can create, edit, move, and delete cards, and rename columns.
- Responsive layout that places chat beside the board on wide screens and below it when space is limited.

## Architecture

```text
Browser → Next.js frontend → FastAPI backend → SQLite
                                  └──────────→ OpenAI API
```

FastAPI serves the static Next.js frontend and provides the board and chat APIs. When a user sends a chat message, the backend loads that user's board and conversation history from SQLite; the browser does not send board data. The backend sends the board JSON, message, and recent history to OpenAI, then validates the structured response with Pydantic. It applies all valid board changes in one SQLite transaction, or rejects the update without applying partial changes.

## Tech stack

Next.js, TypeScript, FastAPI, Python, uv, SQLite, OpenAI API, Docker, Vitest, and Playwright.

## Run locally

1. Copy `.env.example` to `.env` and add your `OPENAI_API_KEY` to `.env`. Keep `.env` private and do not commit it.
2. Start the app:

   ```sh
   ./scripts/start.sh
   ```

3. Open [http://localhost:8000](http://localhost:8000).
4. Sign in with `user` / `password`.

The app runs in Docker. Stop it with `./scripts/stop.sh`.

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

Automated AI tests use mocks and do not make real OpenAI requests.

## Limitations

- Sign-in is a dummy `user` / `password` check, not real authentication.
- The MVP supports one user and one board.
- AI requests do not have rate limiting.
- The app is designed for local use and is not production-ready.

## Roadmap

- Add real authentication.
- Add AI rate limiting and AI evaluations.
- Set up continuous integration with GitHub Actions.
- Prepare and deploy a hosted version.

## Credits

Started from the starter template of Ed Donner's AI Coder course. Parts 1-10 implemented by Peyman Rouznamehchi.
