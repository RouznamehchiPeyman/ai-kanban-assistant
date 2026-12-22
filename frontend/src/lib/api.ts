import type { BoardData, BoardSummary, Card } from "@/lib/kanban";

const AUTH_API = "/api/auth";
const BOARDS_API = "/api/boards";

const boardApi = (boardId: string) =>
  `${BOARDS_API}/${encodeURIComponent(boardId)}`;

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

async function request(url: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...init,
    });
  } catch {
    throw new Error(
      "Could not reach the server. Check that the app is running and try again."
    );
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as {
      detail?: unknown;
    };
    const message =
      typeof body.detail === "string"
        ? body.detail
        : `The server could not complete the request (${response.status}). Please try again.`;
    throw new Error(message);
  }

  return response;
}

async function authenticate(
  action: "login" | "signup",
  username: string,
  password: string
): Promise<string> {
  const response = await request(`${AUTH_API}/${action}`, {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  return ((await response.json()) as { username: string }).username;
}

export const signIn = (username: string, password: string) =>
  authenticate("login", username, password);

export const signUp = (username: string, password: string) =>
  authenticate("signup", username, password);

export async function signOut(): Promise<void> {
  await request(`${AUTH_API}/logout`, { method: "POST" });
}

export async function fetchCurrentUser(): Promise<string> {
  const response = await request(`${AUTH_API}/me`);
  return ((await response.json()) as { username: string }).username;
}

export async function fetchBoards(): Promise<BoardSummary[]> {
  const response = await request(BOARDS_API);
  return ((await response.json()) as { boards: BoardSummary[] }).boards;
}

export async function createBoard(title: string): Promise<BoardSummary> {
  const response = await request(BOARDS_API, {
    method: "POST",
    body: JSON.stringify({ title }),
  });
  return (await response.json()) as BoardSummary;
}

export async function renameBoard(boardId: string, title: string): Promise<void> {
  await request(boardApi(boardId), {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export async function deleteBoard(boardId: string): Promise<void> {
  await request(boardApi(boardId), { method: "DELETE" });
}

export async function fetchBoard(boardId: string): Promise<BoardData> {
  const response = await request(boardApi(boardId));
  return (await response.json()) as BoardData;
}

export async function fetchAIChatHistory(
  boardId: string
): Promise<ChatMessage[]> {
  const response = await request(`${boardApi(boardId)}/ai/chat`);
  const result = (await response.json()) as { messages: ChatMessage[] };
  return result.messages;
}

export async function clearAIChatHistory(boardId: string): Promise<void> {
  await request(`${boardApi(boardId)}/ai/chat/history`, { method: "DELETE" });
}

export async function sendAIChatMessage(
  boardId: string,
  message: string
): Promise<{ message: string }> {
  const response = await request(`${boardApi(boardId)}/ai/chat`, {
    method: "POST",
    body: JSON.stringify({ message }),
  });
  return (await response.json()) as { message: string };
}

export async function renameColumn(
  boardId: string,
  columnId: string,
  title: string
): Promise<void> {
  await request(`${boardApi(boardId)}/columns/${encodeURIComponent(columnId)}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export async function createCard(
  boardId: string,
  columnId: string,
  title: string,
  details: string
): Promise<Card> {
  const response = await request(
    `${boardApi(boardId)}/columns/${encodeURIComponent(columnId)}/cards`,
    {
      method: "POST",
      body: JSON.stringify({ title, details }),
    }
  );
  return (await response.json()) as Card;
}

export async function editCard(
  boardId: string,
  cardId: string,
  title: string,
  details: string
): Promise<Card> {
  const response = await request(
    `${boardApi(boardId)}/cards/${encodeURIComponent(cardId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ title, details }),
    }
  );
  return (await response.json()) as Card;
}

export async function moveCard(
  boardId: string,
  cardId: string,
  columnId: string,
  position: number
): Promise<void> {
  await request(`${boardApi(boardId)}/cards/${encodeURIComponent(cardId)}/move`, {
    method: "PATCH",
    body: JSON.stringify({ columnId, position }),
  });
}

export async function deleteCard(boardId: string, cardId: string): Promise<void> {
  await request(`${boardApi(boardId)}/cards/${encodeURIComponent(cardId)}`, {
    method: "DELETE",
  });
}
