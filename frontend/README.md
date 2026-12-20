# Kanban Studio frontend

The frontend is a static Next.js export served by the FastAPI backend. It needs the backend for its `/api` calls, so run the whole app from the project root:

```bash
./scripts/start.sh
```

Then open http://localhost:8000.

## Tests

```bash
npm run test:unit
npm run test:e2e
npm run lint
```

The Playwright suite starts and stops an isolated Docker app on port 8001 with a disposable SQLite database. It uses the installed Google Chrome.
