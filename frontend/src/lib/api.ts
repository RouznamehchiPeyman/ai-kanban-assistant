import type { BoardData, Card } from "@/lib/kanban";

const BOARD_API = "/api/users/user/board";

async function request(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(`${BOARD_API}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  if (!response.ok) {
    const body = (await response.json()) as { detail?: unknown };
    const message =
      typeof body.detail === "string"
        ? body.detail
        : `The request failed (${response.status}).`;
    throw new Error(message);
  }

  return response;
}

export async function fetchBoard(): Promise<BoardData> {
  const response = await request("");
  return (await response.json()) as BoardData;
}

export async function renameColumn(
  columnId: string,
  title: string
): Promise<void> {
  await request(`/columns/${encodeURIComponent(columnId)}`, {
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
    `/columns/${encodeURIComponent(columnId)}/cards`,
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
  const response = await request(`/cards/${encodeURIComponent(cardId)}`, {
    method: "PATCH",
    body: JSON.stringify({ title, details }),
  });
  return (await response.json()) as Card;
}

export async function moveCard(
  cardId: string,
  columnId: string,
  position: number
): Promise<void> {
  await request(`/cards/${encodeURIComponent(cardId)}/move`, {
    method: "PATCH",
    body: JSON.stringify({ columnId, position }),
  });
}

export async function deleteCard(cardId: string): Promise<void> {
  await request(`/cards/${encodeURIComponent(cardId)}`, {
    method: "DELETE",
  });
}
