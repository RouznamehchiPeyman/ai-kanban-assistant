# The Project Management MVP web app

## Business Requirements

This project is building a Project Management App. Key features:
- A user can sign up, sign in, and sign out
- When signed in, the user sees their Kanban boards and can create, rename, switch, and delete them
- Each Kanban board has fixed columns that can be renamed
- The cards on the Kanban board can be moved with drag and drop, and edited
- There is an AI chat feature in a sidebar; the AI is able to create / edit / move one or more cards on the selected board, and each board has its own chat history

## Limitations

Users have real accounts: passwords are stored only as salted hashes, and sessions use an HttpOnly cookie. Each user can access only their own boards and chat.

Each user can have multiple Kanban boards.

Inputs have length limits, and AI requests are rate limited per user.

For the MVP, this will run locally (in a docker container)

## Technical Decisions

- NextJS frontend
- Python FastAPI backend, including serving the static NextJS site at /
- Everything packaged into a Docker container
- Use "uv" as the package manager for python in the Docker container
- Use the OpenAI API for AI calls with the official OpenAI Python SDK.
- Read `OPENAI_API_KEY` from the project-root `.env` file (gitignored); `.env.example` contains an empty placeholder.
- Read the model from `OPENAI_MODEL`, defaulting to `gpt-6.1-terra`.
- Use SQLLite local database for the database, creating a new db if it doesn't exist
- Start and Stop server scripts for Mac, PC, Linux in scripts/

## Starting Point

A working MVP of the frontend has been built and is already in frontend. This is not yet designed for the Docker setup. It's a pure frontend-only demo.

## Color Scheme

- Accent Yellow: `#ecad0a` - accent lines, highlights
- Blue Primary: `#209dd7` - links, key sections
- Purple Secondary: `#753991` - submit buttons, important actions
- Dark Navy: `#032147` - main headings
- Gray Text: `#888888` - supporting text, labels

## Coding standards

1. Use latest versions of libraries and idiomatic approaches as of today
2. Keep it simple - NEVER over-engineer, ALWAYS simplify, NO unnecessary defensive programming. No extra features - focus on simplicity.
3. Be concise. Keep README minimal. IMPORTANT: no emojis ever
4. When hitting issues, always identify root cause before trying a fix. Do not guess. Prove with evidence, then fix the root cause.

## Working documentation

All documents for planning and executing this project will be in the docs/ directory.
Please review the docs/PLAN.md document before proceeding.