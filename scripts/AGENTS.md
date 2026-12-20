# Scripts agent guide

Start and stop the Docker app from the project root with Docker Compose.

- `start.sh` (macOS/Linux) and `start.ps1` (Windows) run `docker compose up --build -d`. The app is served at http://localhost:8000.
- `stop.sh` (macOS/Linux) and `stop.ps1` (Windows) run `docker compose down`.

The scripts change to the project root first, so they can be run from any directory. Compose reads `.env` for `OPENAI_API_KEY` and mounts `backend/data` for the SQLite database.
