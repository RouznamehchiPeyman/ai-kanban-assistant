# Manual AI chat test

The chat endpoint uses the OpenAI API, so this test sends a real, billable request. Make sure the project-root `.env` has `OPENAI_API_KEY` set before starting the app. Do not commit the key.

Start the Docker app from the project root:

```sh
./scripts/start.sh
```

Create a throwaway account for the test, so it cannot change your own boards. The session cookie is saved to a temporary file. If the account already exists from an earlier run, replace `signup` with `login`.

```sh
COOKIES=$(mktemp)
curl --fail-with-body --cookie-jar "$COOKIES" --request POST \
  http://127.0.0.1:8000/api/auth/signup \
  --header 'Content-Type: application/json' \
  --data '{"username":"manual-ai-test","password":"manual test password"}'
```

Find the account's board id:

```sh
BOARD_ID=$(curl --fail --silent --cookie "$COOKIES" http://127.0.0.1:8000/api/boards \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["boards"][0]["id"])')
```

Send a real request to add a test card:

```sh
curl --fail-with-body --cookie "$COOKIES" --request POST \
  "http://127.0.0.1:8000/api/boards/$BOARD_ID/ai/chat" \
  --header 'Content-Type: application/json' \
  --data '{"message":"Create a card in Backlog titled Manual AI test with details Created from the manual chat test."}'
```

The response includes the assistant's message and the updated board. To read the board again:

```sh
curl --fail --cookie "$COOKIES" "http://127.0.0.1:8000/api/boards/$BOARD_ID"
```

You can also sign in as `manual-ai-test` in the browser to see the card. AI requests are limited to 10 per user per minute; a 429 response says how long to wait.

When finished, sign out, remove the cookie file, and stop Docker:

```sh
curl --fail --cookie "$COOKIES" --request POST http://127.0.0.1:8000/api/auth/logout
rm "$COOKIES"
./scripts/stop.sh
```
