import type { BoardData, Card } from "@/lib/kanban";

const BOARD_API = "/api/users/user/board";
const AI_CHAT_API = "/api/users/user/ai/chat";

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

async function request(url: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as {
      detail?: unknown;
    };
    const message =
      typeof body.detail === "string"
        ? body.detail
        : `The request failed (${response.status}).`;
    throw new Error(message);
  }

  return response;
}

export async function fetchBoard(): Promise<BoardData> {
  const response = await request(BOARD_API);
  return (await response.json()) as BoardData;
}

export async function fetchAIChatHistory(): Promise<ChatMessage[]> {
  const response = await request(AI_CHAT_API);
  const result = (await response.json()) as { messages: ChatMessage[] };
  return result.messages;
}

export async function clearAIChatHistory(): Promise<void> {
  await request(`${AI_CHAT_API}/history`, { method: "DELETE" });
}

export async function sendAIChatMessage(
  message: string
): Promise<{ message: string }> {
  const response = await request(AI_CHAT_API, {
    method: "POST",
    body: JSON.stringify({ message }),
  });
  return (await response.json()) as { message: string };
}

export async function renameColumn(
  columnId: string,
  title: string
): Promise<void> {
  await request(`${BOARD_API}/columns/${encodeURIComponent(columnId)}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export async function createCard(
  columnId: string,
  title: string,
  details: string
): Promise<Card> {
  const response = await request(
    `${BOARD_API}/columns/${encodeURIComponent(columnId)}/cards`,
    {
      method: "POST",
      body: JSON.stringify({ title, details }),
    }
  );
  return (await response.json()) as Card;
}

export async function editCard(
  cardId: string,
  title: string,
  details: string
): Promise<Card> {
  const response = await request(
    `${BOARD_API}/cards/${encodeURIComponent(cardId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ title, details }),
    }
  );
  return (await response.json()) as Card;
}

export async function moveCard(
  cardId: string,
  columnId: string,
  position: number
): Promise<void> {
  await request(`${BOARD_API}/cards/${encodeURIComponent(cardId)}/move`, {
    method: "PATCH",
    body: JSON.stringify({ columnId, position }),
  });
}

export async function deleteCard(cardId: string): Promise<void> {
  await request(`${BOARD_API}/cards/${encodeURIComponent(cardId)}`, {
    method: "DELETE",
  });
}
