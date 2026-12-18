# Manual AI chat test

The chat endpoint uses the OpenAI API and can change the `user` board. Make sure the project-root `.env` has `OPENAI_API_KEY` set before starting the app. Do not commit the key.

Start the Docker app from the project root:

```sh
docker compose up --build -d
```

Send a real request to add a test card:

```sh
curl --fail-with-body --request POST \
  http://127.0.0.1:8000/api/users/user/ai/chat \
  --header 'Content-Type: application/json' \
  --data '{"message":"Create a card in Backlog titled Manual AI test with details Created from the manual chat test."}'
```

The response includes the assistant's message and the updated board. To read the board again:

```sh
curl --fail http://127.0.0.1:8000/api/users/user/board
```

Remove the test card from the board when finished, then stop Docker:

```sh
docker compose down
```
