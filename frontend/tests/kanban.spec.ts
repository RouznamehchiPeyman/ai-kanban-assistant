import { execFileSync } from "node:child_process";
import { expect, test, type Locator, type Page } from "@playwright/test";

type TestBoard = {
  id: string;
  title: string;
  columns: Array<{ id: string; title: string; cardIds: string[] }>;
  cards: Record<string, { id: string; title: string; details: string }>;
};

const PASSWORD = "e2e password";

const uniqueUsername = () =>
  `e2e-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

const signUp = async (page: Page) => {
  const username = uniqueUsername();
  const response = await page.request.post("/api/auth/signup", {
    data: { username, password: PASSWORD },
  });
  expect(response.status()).toBe(201);
  return username;
};

const readBoard = async (page: Page) => {
  const list = await page.request.get("/api/boards");
  expect(list.ok()).toBe(true);
  const { boards } = (await list.json()) as { boards: Array<{ id: string }> };
  const response = await page.request.get(`/api/boards/${boards[0].id}`);
  expect(response.ok()).toBe(true);
  return (await response.json()) as TestBoard;
};

const clearColumn = async (
  page: Page,
  board: TestBoard,
  column: TestBoard["columns"][number]
) => {
  for (const cardId of column.cardIds) {
    const response = await page.request.delete(
      `/api/boards/${board.id}/cards/${cardId}`
    );
    expect(response.status()).toBe(204);
  }
};

const allColumns = (page: Page) => page.locator('[data-testid^="column-"]');

const cardWithText = (scope: Page | Locator, text: string) =>
  scope.locator('[data-testid^="card-"]').filter({ hasText: text });

const getChat = (page: Page) =>
  page.getByRole("complementary", { name: "AI chat" });

const sendChatMessage = async (chat: Locator, message: string) => {
  await chat.getByLabel("Message").fill(message);
  await chat.getByRole("button", { name: "Send" }).click();
};

const addCard = async (column: Locator, title: string, details = "") => {
  await column.getByRole("button", { name: /add a card/i }).click();
  await column.getByPlaceholder("Card title").fill(title);
  await column.getByPlaceholder("Details").fill(details);
  await column.getByRole("button", { name: /add card/i }).click();
};

const getBox = async (locator: Locator) => {
  const box = await locator.boundingBox();
  if (!box) {
    throw new Error(`No bounding box for ${locator}.`);
  }
  return box;
};

const getTestId = async (locator: Locator) => {
  const testId = await locator.getAttribute("data-testid");
  if (!testId) {
    throw new Error(`No test id on ${locator}.`);
  }
  return testId;
};

const getCenter = async (locator: Locator) => {
  const box = await getBox(locator);
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
};

const drag = async (
  page: Page,
  card: Locator,
  target: { x: number; y: number },
  steps = 12
) => {
  const start = await getCenter(card);
  await page.mouse.move(start.x, start.y);
  await page.mouse.down();
  await page.mouse.move(target.x, target.y, { steps });
  await page.mouse.up();
};

test("loads the kanban board", async ({ page }) => {
  const username = await signUp(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Kanban Studio" })).toBeVisible();
  await expect(page.getByText(username, { exact: true })).toBeVisible();
  await expect(allColumns(page)).toHaveCount(5);
});

test("signs up, stays signed in after reload, signs out, and signs back in", async ({
  page,
}) => {
  const username = uniqueUsername();
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Sign in to Kanban Studio" })
  ).toBeVisible();
  await expect(allColumns(page)).toHaveCount(0);
  expect((await page.request.get("/api/boards")).status()).toBe(401);

  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Kanban Studio" })).toBeVisible();
  await expect(page.getByText(username, { exact: true })).toBeVisible();

  await page.reload();
  await expect(allColumns(page)).toHaveCount(5);

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to Kanban Studio" })
  ).toBeVisible();
  await expect(allColumns(page)).toHaveCount(0);
  expect((await page.request.get("/api/boards")).status()).toBe(401);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Sign in to Kanban Studio" })
  ).toBeVisible();

  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill("wrong password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByText("Incorrect username or password.", { exact: true })
  ).toBeVisible();
  await expect(allColumns(page)).toHaveCount(0);

  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(allColumns(page)).toHaveCount(5);
});

test("rejects a taken username on sign-up", async ({ page }) => {
  const username = await signUp(page);
  await page.request.post("/api/auth/logout");
  await page.goto("/");

  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(
    page.getByText("That username is already taken.", { exact: true })
  ).toBeVisible();
});

test("keeps each user's board and chat private", async ({ browser }) => {
  const aliceContext = await browser.newContext();
  const bobContext = await browser.newContext();
  try {
    const alice = await aliceContext.newPage();
    const bob = await bobContext.newPage();
    await signUp(alice);
    await signUp(bob);

    const aliceBoard = await readBoard(alice);
    const created = await alice.request.post(
      `/api/boards/${aliceBoard.id}/columns/${aliceBoard.columns[0].id}/cards`,
      { data: { title: "Alice private card", details: "" } }
    );
    expect(created.status()).toBe(201);
    const aliceCard = (await created.json()) as { id: string };

    await bob.goto("/");
    await expect(bob.locator('[data-testid^="column-"]')).toHaveCount(5);
    await expect(bob.getByText("Alice private card")).toHaveCount(0);
    const bobBoard = await readBoard(bob);
    expect(bobBoard.cards[aliceCard.id]).toBeUndefined();
    expect(
      (
        await bob.request.patch(
          `/api/boards/${bobBoard.id}/cards/${aliceCard.id}`,
          { data: { title: "Taken over", details: "" } }
        )
      ).status()
    ).toBe(404);
    expect(
      (
        await bob.request.delete(
          `/api/boards/${bobBoard.id}/cards/${aliceCard.id}`
        )
      ).status()
    ).toBe(404);
    expect((await bob.request.get(`/api/boards/${aliceBoard.id}`)).status()).toBe(
      404
    );
    expect(
      (await bob.request.delete(`/api/boards/${aliceBoard.id}`)).status()
    ).toBe(404);
    expect(
      (
        await bob.request.patch(
          `/api/boards/${aliceBoard.id}/columns/${aliceBoard.columns[0].id}`,
          { data: { title: "Taken over" } }
        )
      ).status()
    ).toBe(404);
    expect(
      await (await bob.request.get(`/api/boards/${bobBoard.id}/ai/chat`)).json()
    ).toEqual({ messages: [] });
    expect(
      (await bob.request.get(`/api/boards/${aliceBoard.id}/ai/chat`)).status()
    ).toBe(404);
    expect(
      (
        await bob.request.delete(`/api/boards/${aliceBoard.id}/ai/chat/history`)
      ).status()
    ).toBe(404);

    await alice.goto("/");
    await expect(alice.getByText("Alice private card")).toBeVisible();
  } finally {
    await aliceContext.close();
    await bobContext.close();
  }
});

test("creates, renames, switches, and deletes boards", async ({ page }) => {
  await signUp(page);
  await page.goto("/");
  const boardSelect = page.getByLabel("Board", { exact: true });
  const boardTitle = page.getByLabel("Board title");
  const deleteButton = page.getByRole("button", { name: "Delete board" });
  await expect(boardTitle).toHaveValue("My board");
  await expect(deleteButton).toBeDisabled();

  await page.getByRole("button", { name: "New board" }).click();
  await expect(boardTitle).toHaveValue("Untitled board");
  await expect(page.locator('[data-testid^="card-"]')).toHaveCount(0);
  await boardTitle.fill("Launch plan");
  await boardTitle.press("Enter");
  await expect(boardSelect.locator("option")).toHaveText([
    "My board",
    "Launch plan",
  ]);
  await expect(deleteButton).toBeEnabled();

  const firstColumn = allColumns(page).first();
  await addCard(firstColumn, "Launch task");
  await expect(firstColumn.getByText("Launch task", { exact: true })).toBeVisible();

  await boardSelect.selectOption({ label: "My board" });
  await expect(boardTitle).toHaveValue("My board");
  await expect(page.getByText("Align roadmap themes")).toBeVisible();
  await expect(page.getByText("Launch task", { exact: true })).toHaveCount(0);

  await page.reload();
  await expect(boardSelect.locator("option")).toHaveText([
    "My board",
    "Launch plan",
  ]);
  await boardSelect.selectOption({ label: "Launch plan" });
  await expect(page.getByText("Launch task", { exact: true })).toBeVisible();

  page.once("dialog", (dialog) => void dialog.accept());
  await deleteButton.click();
  await expect(boardTitle).toHaveValue("My board");
  await expect(boardSelect.locator("option")).toHaveText(["My board"]);
  await expect(deleteButton).toBeDisabled();
  const response = await page.request.get("/api/boards");
  expect(((await response.json()) as { boards: unknown[] }).boards).toHaveLength(1);
});

test("keeps a separate AI chat for each board", async ({ page }) => {
  type Message = { role: "user" | "assistant"; content: string };
  const chats = new Map<string, Message[]>();
  const boardIdFrom = (url: string) => url.split("/api/boards/")[1].split("/")[0];

  await page.route("**/api/boards/*/ai/chat", async (route) => {
    const boardId = boardIdFrom(route.request().url());
    const history = chats.get(boardId) ?? [];
    if (route.request().method() === "GET") {
      await route.fulfill({ json: { messages: history } });
      return;
    }

    const { message } = route.request().postDataJSON() as { message: string };
    const reply = `Reply about ${message}`;
    chats.set(boardId, [
      ...history,
      { role: "user", content: message },
      { role: "assistant", content: reply },
    ]);
    await route.fulfill({ json: { message: reply } });
  });

  await signUp(page);
  await page.goto("/");
  const chat = getChat(page);
  const boardSelect = page.getByLabel("Board", { exact: true });
  await sendChatMessage(chat, "the first board");
  await expect(chat.getByText("Reply about the first board")).toBeVisible();

  await page.getByRole("button", { name: "New board" }).click();
  await expect(page.getByLabel("Board title")).toHaveValue("Untitled board");
  await expect(chat.getByText("Your conversation will appear here.")).toBeVisible();
  await sendChatMessage(chat, "the second board");
  await expect(chat.getByText("Reply about the second board")).toBeVisible();
  await expect(chat.getByText("Reply about the first board")).toHaveCount(0);

  await boardSelect.selectOption({ label: "My board" });
  await expect(chat.getByText("Reply about the first board")).toBeVisible();
  await expect(chat.getByText("Reply about the second board")).toHaveCount(0);

  await page.reload();
  await boardSelect.selectOption({ label: "Untitled board" });
  await expect(chat.getByText("Reply about the second board")).toBeVisible();
  await expect(chat.getByText("Reply about the first board")).toHaveCount(0);
  expect(chats.size).toBe(2);
});

test("shows readable messages for invalid input and an ended session", async ({
  page,
  context,
}) => {
  await signUp(page);
  const board = await readBoard(page);
  const cardsUrl = `/api/boards/${board.id}/columns/${board.columns[0].id}/cards`;

  const tooLong = await page.request.post(cardsUrl, {
    data: { title: "t".repeat(201), details: "" },
  });
  expect(tooLong.status()).toBe(422);
  expect(await tooLong.json()).toEqual({
    detail: "Title must be at most 200 characters.",
  });
  const badUsername = await page.request.post("/api/auth/signup", {
    data: { username: "bad name!", password: PASSWORD },
  });
  expect(await badUsername.json()).toEqual({
    detail: "Username can only use letters, numbers, dots, dashes, and underscores.",
  });

  await page.goto("/");
  await expect(allColumns(page)).toHaveCount(5);
  await context.addCookies([
    { name: "kanban_session", value: "ended", url: "http://127.0.0.1:8001" },
  ]);
  const firstColumn = allColumns(page).first();
  await addCard(firstColumn, "After the session ended");
  await expect(page.getByTestId("api-error")).toHaveText(
    "Could not save your change: Your session has ended. Please sign in again."
  );
  await expect(firstColumn.getByText("After the session ended")).toHaveCount(0);
});

test("shows clear messages for the AI rate limit and an unreachable server", async ({
  page,
}) => {
  await page.route("**/api/boards/*/ai/chat", async (route) => {
    if (route.request().method() === "GET") {
      await route.continue();
      return;
    }
    await route.fulfill({
      status: 429,
      headers: { "Retry-After": "45" },
      json: {
        detail: "Too many AI requests. Please wait 45 seconds and try again.",
      },
    });
  });
  await page.route("**/api/boards/*/columns/*/cards", (route) => route.abort());

  await signUp(page);
  await page.goto("/");
  const chat = getChat(page);
  await sendChatMessage(chat, "One more change.");
  await expect(chat.getByRole("alert")).toHaveText(
    "Could not send your message: Too many AI requests. Please wait 45 seconds and try again."
  );
  await expect(chat.getByLabel("Message")).toHaveValue("One more change.");

  const firstColumn = allColumns(page).first();
  await addCard(firstColumn, "Offline card");
  await expect(page.getByTestId("api-error")).toHaveText(
    "Could not save your change: Could not reach the server. Check that the app is running and try again."
  );
  await expect(firstColumn.getByText("Offline card", { exact: true })).toHaveCount(0);
});

test("adds a card to a column", async ({ page }) => {
  await signUp(page);
  await page.goto("/");
  const firstColumn = allColumns(page).first();
  const title = `Playwright card ${Date.now()}`;
  await addCard(firstColumn, title, "Added via e2e.");
  await expect(firstColumn.getByText(title)).toBeVisible();
  await cardWithText(firstColumn, title)
    .getByRole("button", { name: `Delete ${title}` })
    .click();
  await expect(firstColumn.getByText(title)).not.toBeVisible();
});

test("creates a card in an empty column and persists it after refresh", async ({
  page,
}) => {
  await signUp(page);
  const board = await readBoard(page);
  const targetColumn = board.columns[4];
  await clearColumn(page, board, targetColumn);

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const column = page.getByTestId(`column-${targetColumn.id}`);
  const title = `Empty column create ${Date.now()}`;
  await expect(column.getByText("Drop a card here")).toBeVisible();
  await addCard(column, title, "Created in an empty column.");
  await expect(column.getByText(title, { exact: true })).toBeVisible();

  await page.reload();
  await expect(
    page.getByTestId(`column-${targetColumn.id}`).getByText(title, { exact: true })
  ).toBeVisible();
});

test("drags a card into an adjacent empty column and persists after refresh", async ({
  page,
}) => {
  await signUp(page);
  const board = await readBoard(page);
  const sourceColumn = board.columns[2];
  const targetColumn = board.columns[1];
  const cardId = sourceColumn.cardIds[0];
  await clearColumn(page, board, targetColumn);

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const sourceCard = page.getByTestId(`card-${cardId}`);
  const destination = page.getByTestId(`column-${targetColumn.id}`);
  await expect(destination.getByText("Drop a card here")).toBeVisible();
  await sourceCard.scrollIntoViewIfNeeded();
  const dropZone = destination.getByText("Drop a card here");
  await drag(page, sourceCard, await getCenter(dropZone), 20);
  await expect(destination.getByTestId(`card-${cardId}`)).toBeVisible();

  await page.reload();
  await expect(
    page.getByTestId(`column-${targetColumn.id}`).getByTestId(`card-${cardId}`)
  ).toBeVisible();
});

test("AI moves a card into an empty column and it persists after refresh", async ({
  page,
}) => {
  await signUp(page);
  const board = await readBoard(page);
  const sourceColumn = board.columns[2];
  const targetColumn = board.columns[4];
  const cardId = sourceColumn.cardIds[0];
  await clearColumn(page, board, targetColumn);

  await page.route("**/api/boards/*/ai/chat", async (route) => {
    if (route.request().method() === "GET") {
      await route.continue();
      return;
    }

    const moved = await page.request.patch(
      `/api/boards/${board.id}/cards/${cardId}/move`,
      { data: { columnId: targetColumn.id, position: 0 } }
    );
    expect(moved.ok()).toBe(true);
    await route.fulfill({ json: { message: "I moved the card into Done." } });
  });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const chat = getChat(page);
  await sendChatMessage(chat, "Move the card into Done.");
  await expect(chat.getByText("I moved the card into Done.")).toBeVisible();
  await expect(
    page.getByTestId(`column-${targetColumn.id}`).getByTestId(`card-${cardId}`)
  ).toBeVisible();

  await page.reload();
  await expect(
    page.getByTestId(`column-${targetColumn.id}`).getByTestId(`card-${cardId}`)
  ).toBeVisible();
});

test("moves a card between columns", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await signUp(page);
  await page.goto("/");
  const columns = allColumns(page);
  const sourceColumn = columns.first();
  const targetColumn = columns.nth(1);
  const sourceTitle = `Move source ${Date.now()}`;
  const targetTitle = `Move target ${Date.now()}`;
  const deleteCard = async (column: Locator, title: string) => {
    const card = cardWithText(column, title);
    if (await card.count()) {
      await card.getByRole("button", { name: `Delete ${title}` }).click();
      await expect(column.getByText(title, { exact: true })).toHaveCount(0);
    }
  };

  try {
    await addCard(sourceColumn, sourceTitle, "Temporary drag test card.");
    await expect(sourceColumn.getByText(sourceTitle, { exact: true })).toBeVisible();
    await addCard(targetColumn, targetTitle, "Temporary drag test card.");
    await expect(targetColumn.getByText(targetTitle, { exact: true })).toBeVisible();
    const card = cardWithText(sourceColumn, sourceTitle);
    const targetCard = cardWithText(targetColumn, targetTitle);
    const cardTestId = await getTestId(card);
    await card.scrollIntoViewIfNeeded();
    await targetCard.scrollIntoViewIfNeeded();
    await drag(page, card, await getCenter(targetCard));
    await expect(targetColumn.getByTestId(cardTestId)).toBeVisible();
  } finally {
    await deleteCard(sourceColumn, sourceTitle);
    await deleteCard(targetColumn, sourceTitle);
    await deleteCard(targetColumn, targetTitle);
  }
});

test("persists card and column changes across refresh and Docker restart", async ({
  page,
}) => {
  const originalTitle = `Persistence card ${Date.now()}`;
  const editedTitle = `${originalTitle} edited`;
  const editedDetails = "Updated through the API and persisted.";
  const renamedColumn = `Persisted column ${Date.now()}`;

  await page.setViewportSize({ width: 1920, height: 1080 });
  await signUp(page);
  await page.goto("/");
  const columns = allColumns(page);
  const firstColumn = columns.first();
  const originalColumnTitle = await firstColumn
    .getByLabel("Column title")
    .inputValue();
  await firstColumn.getByLabel("Column title").fill(renamedColumn);
  await firstColumn.getByLabel("Column title").press("Enter");
  await expect(firstColumn.getByLabel("Column title")).toHaveValue(renamedColumn);

  await addCard(firstColumn, originalTitle, "Created through the API.");

  const card = cardWithText(page, originalTitle);
  await expect(card).toBeVisible();
  const cardTestId = await getTestId(card);
  await card.getByRole("button", { name: `Edit ${originalTitle}` }).click();
  const editableCard = page.getByTestId(cardTestId);
  await editableCard.getByLabel("Edit card title").fill(editedTitle);
  await editableCard.getByLabel("Edit card details").fill(editedDetails);
  await editableCard.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(editedTitle, { exact: true })).toBeVisible();

  const targetColumn = columns.nth(1);
  await targetColumn.scrollIntoViewIfNeeded();
  const columnBox = await getBox(targetColumn);
  await drag(page, editableCard, {
    x: columnBox.x + columnBox.width / 2,
    y: columnBox.y + 120,
  });
  await expect(targetColumn.getByTestId(cardTestId)).toBeVisible();

  const expectPersistedChanges = async () => {
    await expect(firstColumn.getByLabel("Column title")).toHaveValue(renamedColumn);
    await expect(targetColumn.getByTestId(cardTestId)).toContainText(editedTitle);
    await expect(
      editableCard.getByText(editedDetails, { exact: true })
    ).toBeVisible();
  };

  await page.reload();
  await expectPersistedChanges();

  execFileSync(
    "docker",
    [
      "compose",
      "-p",
      "kanban-playwright",
      "-f",
      "../compose.yaml",
      "restart",
      "app",
    ],
    { stdio: "pipe", timeout: 60_000 }
  );
  await expect(async () => {
    expect((await page.request.get("/")).ok()).toBe(true);
  }).toPass({ intervals: [500], timeout: 20_000 });

  await page.reload();
  await expectPersistedChanges();

  await editableCard.getByRole("button", { name: `Delete ${editedTitle}` }).click();
  await firstColumn.getByLabel("Column title").fill(originalColumnTitle);
  await firstColumn.getByLabel("Column title").press("Enter");
  await expect(firstColumn.getByLabel("Column title")).toHaveValue(
    originalColumnTitle
  );
});

test("AI chat layout adapts to mobile and desktop while keeping its composer visible", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });

  let boardReads = 0;
  let refreshedBoard: TestBoard | null = null;
  let submittedPayload: unknown;

  await page.route("**/api/boards/*/ai/chat", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({
        json: {
          messages: Array.from({ length: 30 }, (_, index) => ({
            role: index % 2 === 0 ? "user" : "assistant",
            content: `History item ${index}`,
          })),
        },
      });
      return;
    }

    submittedPayload = route.request().postDataJSON();
    await route.fulfill({ json: { message: "I created both cards.", board: {} } });
  });

  await page.route("**/api/boards/*", async (route) => {
    if (route.request().method() !== "GET") {
      await route.continue();
      return;
    }

    boardReads += 1;
    if (boardReads === 1) {
      const response = await route.fetch();
      refreshedBoard = structuredClone((await response.json()) as TestBoard);
      const backlog = refreshedBoard.columns[0];
      const cards = [
        {
          id: "mock-ai-card-one",
          title: "Mock AI card one",
          details: "First mocked card update.",
        },
        {
          id: "mock-ai-card-two",
          title: "Mock AI card two",
          details: "Second mocked card update.",
        },
      ];
      for (const card of cards) {
        refreshedBoard.cards[card.id] = card;
        backlog.cardIds.push(card.id);
      }
      await route.fulfill({ response });
      return;
    }

    await route.fulfill({ json: refreshedBoard });
  });

  await signUp(page);
  await page.goto("/");
  const chat = getChat(page);
  await sendChatMessage(chat, "Create two cards.");

  await expect(chat.getByText("I created both cards.")).toBeVisible();
  await expect(page.getByText("Mock AI card one", { exact: true })).toBeVisible();
  await expect(page.getByText("Mock AI card two", { exact: true })).toBeVisible();
  expect(submittedPayload).toEqual({ message: "Create two cards." });
  expect(boardReads).toBe(2);

  const finalColumn = allColumns(page).last();
  const columnBox = await getBox(finalColumn);
  const chatBox = await getBox(chat);
  expect(chatBox.y).toBeGreaterThan(columnBox.y + columnBox.height);

  await page.setViewportSize({ width: 1440, height: 800 });
  await page.evaluate(() => window.scrollTo(0, 0));
  const header = page.locator("main > header");
  const boardScroller = page.getByRole("region", { name: "Kanban board" });
  const headerBox = await getBox(header);
  const boardBox = await getBox(boardScroller);
  const chatBoxAtTop = await getBox(chat);
  const firstColumnBox = await getBox(allColumns(page).first());
  expect(headerBox.x).toBeCloseTo(boardBox.x, 0);
  expect(headerBox.x + headerBox.width).toBeCloseTo(
    chatBoxAtTop.x + chatBoxAtTop.width,
    0
  );
  expect(chatBoxAtTop.x).toBeGreaterThanOrEqual(boardBox.x + boardBox.width);
  expect(chatBoxAtTop.width).toBeCloseTo(360, 0);
  expect(chatBoxAtTop.y).toBeCloseTo(firstColumnBox.y, 0);
  expect(chatBoxAtTop.height).toBeCloseTo(752, 0);

  const signOutBox = await getBox(page.getByRole("button", { name: "Sign out" }));
  const focusBox = await getBox(
    page.getByText("Many boards. Five columns. Zero clutter.", { exact: true })
  );
  expect(signOutBox.y).toBeLessThan(focusBox.y);
  expect(signOutBox.x + signOutBox.width).toBeLessThanOrEqual(
    headerBox.x + headerBox.width - 24
  );

  const columnBoxes = await allColumns(page).evaluateAll((elements) =>
    elements.map((element) => {
      const bounds = element.getBoundingClientRect();
      return { left: bounds.left, right: bounds.right };
    })
  );
  expect(columnBoxes).toHaveLength(5);
  expect(
    columnBoxes.every(
      (bounds) => bounds.left >= boardBox.x && bounds.right <= boardBox.x + boardBox.width
    )
  ).toBe(true);

  const scrollSizes = await boardScroller.evaluate((element) => ({
    clientWidth: element.clientWidth,
    scrollWidth: element.scrollWidth,
  }));
  expect(scrollSizes.scrollWidth).toBeLessThanOrEqual(scrollSizes.clientWidth + 1);

  const stickyScroll = Math.round(chatBoxAtTop.y) - 24 + 100;
  await page.evaluate((y) => window.scrollTo(0, y), stickyScroll);
  const stickyChatBox = await getBox(chat);
  expect(stickyChatBox.y).toBeCloseTo(24, 0);

  await page.evaluate(() => window.scrollTo(0, 0));
  await page.setViewportSize({ width: 1279, height: 900 });
  const stackedChatBox = await getBox(chat);
  const lastColumnBox = await getBox(allColumns(page).last());
  expect(stackedChatBox.y).toBeGreaterThan(lastColumnBox.y + lastColumnBox.height);

  await page.setViewportSize({ width: 1280, height: 900 });
  const desktopBoardBox = await getBox(boardScroller);
  const desktopChatBox = await getBox(chat);
  expect(desktopChatBox.x).toBeGreaterThanOrEqual(
    desktopBoardBox.x + desktopBoardBox.width
  );
  expect(desktopChatBox.width).toBeCloseTo(360, 0);
  expect(desktopChatBox.height).toBeGreaterThan(800);

  const historyLog = chat.getByRole("log", { name: "Conversation history" });
  const historySizes = await historyLog.evaluate((element) => ({
    clientHeight: element.clientHeight,
    scrollHeight: element.scrollHeight,
  }));
  expect(historySizes.scrollHeight).toBeGreaterThan(historySizes.clientHeight);

  const sendButton = chat.getByRole("button", { name: "Send" });
  const sendButtonBefore = await getBox(sendButton);
  await historyLog.evaluate((element) => {
    element.scrollTop = element.scrollHeight;
  });
  const sendButtonAfter = await getBox(sendButton);
  expect(sendButtonAfter.y).toBeCloseTo(sendButtonBefore.y, 0);
});

test("clears chat history and keeps it empty after reload", async ({ page }) => {
  let messages: Array<{ role: "user" | "assistant"; content: string }> = [];
  let clearRequests = 0;

  await page.route("**/api/boards/*/ai/chat", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ json: { messages } });
      return;
    }

    const { message } = route.request().postDataJSON() as { message: string };
    messages = [
      ...messages,
      { role: "user", content: message },
      { role: "assistant", content: "I can help with that." },
    ];
    await route.fulfill({ json: { message: "I can help with that.", board: {} } });
  });

  await page.route("**/api/boards/*/ai/chat/history", async (route) => {
    expect(route.request().method()).toBe("DELETE");
    clearRequests += 1;
    messages = [];
    await route.fulfill({ status: 204 });
  });

  await signUp(page);
  await page.goto("/");
  const chat = getChat(page);
  const clearButton = chat.getByRole("button", { name: "Clear chat" });
  await expect(clearButton).toBeDisabled();

  await sendChatMessage(chat, "Help me.");
  await expect(chat.getByText("I can help with that.")).toBeVisible();
  await expect(chat.getByText("Help me.")).toBeVisible();
  await expect(clearButton).toBeEnabled();

  const dialogPromise = page.waitForEvent("dialog");
  const clearClick = clearButton.click();
  const dialog = await dialogPromise;
  expect(dialog.message()).toBe("Clear the whole conversation?");
  await dialog.accept();
  await clearClick;

  await expect(chat.getByText("Your conversation will appear here.")).toBeVisible();
  await expect(clearButton).toBeDisabled();
  expect(clearRequests).toBe(1);

  await page.reload();
  const reloadedChat = getChat(page);
  await expect(
    reloadedChat.getByText("Your conversation will appear here.")
  ).toBeVisible();
  await expect(reloadedChat.getByText("Help me.")).toHaveCount(0);
  await expect(
    reloadedChat.getByRole("button", { name: "Clear chat" })
  ).toBeDisabled();
});
