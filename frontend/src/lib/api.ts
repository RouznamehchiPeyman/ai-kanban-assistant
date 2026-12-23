import type { BoardData, BoardSummary, Card } from "@/lib/kanban";

const AUTH_API = "/api/auth";
const BOARDS_API = "/api/boards";

const boardApi = (boardId: string) =>
  `${BOARDS_API}/${encodeURIComponent(boardId)}`;

const columnApi = (boardId: string, columnId: string) =>
  `${boardApi(boardId)}/columns/${encodeURIComponent(columnId)}`;

const cardApi = (boardId: string, cardId: string) =>
  `${boardApi(boardId)}/cards/${encodeURIComponent(cardId)}`;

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

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await request(url, init);
  return (await response.json()) as T;
}

async function authenticate(
  action: "login" | "signup",
  username: string,
  password: string
): Promise<string> {
  const user = await requestJson<{ username: string }>(
    `${AUTH_API}/${action}`,
    { method: "POST", body: JSON.stringify({ username, password }) }
  );
  return user.username;
}

export const signIn = (username: string, password: string) =>
  authenticate("login", username, password);

export const signUp = (username: string, password: string) =>
  authenticate("signup", username, password);

export async function signOut(): Promise<void> {
  await request(`${AUTH_API}/logout`, { method: "POST" });
}

export async function fetchCurrentUser(): Promise<string> {
  const user = await requestJson<{ username: string }>(`${AUTH_API}/me`);
  return user.username;
}

export async function fetchBoards(): Promise<BoardSummary[]> {
  const result = await requestJson<{ boards: BoardSummary[] }>(BOARDS_API);
  return result.boards;
}

export function createBoard(title: string): Promise<BoardSummary> {
  return requestJson(BOARDS_API, {
    method: "POST",
    body: JSON.stringify({ title }),
  });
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

export function fetchBoard(boardId: string): Promise<BoardData> {
  return requestJson(boardApi(boardId));
}

export async function fetchAIChatHistory(
  boardId: string
): Promise<ChatMessage[]> {
  const result = await requestJson<{ messages: ChatMessage[] }>(
    `${boardApi(boardId)}/ai/chat`
  );
  return result.messages;
}

export async function clearAIChatHistory(boardId: string): Promise<void> {
  await request(`${boardApi(boardId)}/ai/chat/history`, { method: "DELETE" });
}

export function sendAIChatMessage(
  boardId: string,
  message: string
): Promise<{ message: string }> {
  return requestJson(`${boardApi(boardId)}/ai/chat`, {
    method: "POST",
    body: JSON.stringify({ message }),
  });
}

export async function renameColumn(
  boardId: string,
  columnId: string,
  title: string
): Promise<void> {
  await request(columnApi(boardId, columnId), {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export function createCard(
  boardId: string,
  columnId: string,
  title: string,
  details: string
): Promise<Card> {
  return requestJson(`${columnApi(boardId, columnId)}/cards`, {
    method: "POST",
    body: JSON.stringify({ title, details }),
  });
}

export function editCard(
  boardId: string,
  cardId: string,
  title: string,
  details: string
): Promise<Card> {
  return requestJson(cardApi(boardId, cardId), {
    method: "PATCH",
    body: JSON.stringify({ title, details }),
  });
}

export async function moveCard(
  boardId: string,
  cardId: string,
  columnId: string,
  position: number
): Promise<void> {
  await request(`${cardApi(boardId, cardId)}/move`, {
    method: "PATCH",
    body: JSON.stringify({ columnId, position }),
  });
}

export async function deleteCard(boardId: string, cardId: string): Promise<void> {
  await request(cardApi(boardId, cardId), { method: "DELETE" });
}
