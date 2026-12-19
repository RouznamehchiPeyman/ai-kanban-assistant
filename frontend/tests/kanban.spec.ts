import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";

const signIn = async (page: Page) => {
  await page.getByLabel("Username").fill("user");
  await page.getByLabel("Password").fill("password");
  await page.getByRole("button", { name: "Sign in" }).click();
};

test("loads the kanban board", async ({ page }) => {
  await page.goto("/");
  await signIn(page);
  await expect(page.getByRole("heading", { name: "Kanban Studio" })).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(5);
});

test("requires valid credentials and returns to login after sign-out", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Sign in to Kanban Studio" })
  ).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);

  await page.getByLabel("Username").fill("invalid");
  await page.getByLabel("Password").fill("password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByText("Incorrect username or password.", { exact: true })
  ).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);

  await page.getByLabel("Username").fill("user");
  await page.getByLabel("Password").fill("password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Kanban Studio" })).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to Kanban Studio" })
  ).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);
});

test("adds a card to a column", async ({ page }) => {
  await page.goto("/");
  await signIn(page);
  const firstColumn = page.locator('[data-testid^="column-"]').first();
  const title = `Playwright card ${Date.now()}`;
  await firstColumn.getByRole("button", { name: /add a card/i }).click();
  await firstColumn.getByPlaceholder("Card title").fill(title);
  await firstColumn.getByPlaceholder("Details").fill("Added via e2e.");
  await firstColumn.getByRole("button", { name: /add card/i }).click();
  await expect(firstColumn.getByText(title)).toBeVisible();
  await firstColumn
    .locator('[data-testid^="card-"]')
    .filter({ hasText: title })
    .getByRole("button", { name: `Delete ${title}` })
    .click();
  await expect(firstColumn.getByText(title)).not.toBeVisible();
});

test("moves a card between columns", async ({ page }) => {
  await page.goto("/");
  await signIn(page);
  const sourceColumn = page.locator('[data-testid^="column-"]').first();
  const targetColumn = page.locator('[data-testid^="column-"]').nth(1);
  const card = sourceColumn.locator('[data-testid^="card-"]').first();
  const targetCard = targetColumn.locator('[data-testid^="card-"]').first();
  const cardTestId = await card.getAttribute("data-testid");
  if (!cardTestId) {
    throw new Error("Unable to identify the card to move.");
  }
  await card.scrollIntoViewIfNeeded();
  await targetCard.scrollIntoViewIfNeeded();
  const cardBox = await card.boundingBox();
  const targetCardBox = await targetCard.boundingBox();
  if (!cardBox || !targetCardBox) {
    throw new Error("Unable to resolve drag coordinates.");
  }

  await page.mouse.move(
    cardBox.x + cardBox.width / 2,
    cardBox.y + cardBox.height / 2
  );
  await page.mouse.down();
  await page.mouse.move(
    targetCardBox.x + targetCardBox.width / 2,
    targetCardBox.y + targetCardBox.height / 2,
    { steps: 12 }
  );
  await page.mouse.up();
  const movedCard = targetColumn.getByTestId(cardTestId);
  await expect(movedCard).toBeVisible();

  const sourceTargetCard = sourceColumn.locator('[data-testid^="card-"]').first();
  await sourceTargetCard.scrollIntoViewIfNeeded();
  const movedBox = await movedCard.boundingBox();
  const sourceTargetBox = await sourceTargetCard.boundingBox();
  if (!movedBox || !sourceTargetBox) {
    throw new Error("Unable to resolve coordinates to restore the card.");
  }
  await page.mouse.move(
    movedBox.x + movedBox.width / 2,
    movedBox.y + movedBox.height / 2
  );
  await page.mouse.down();
  await page.mouse.move(
    sourceTargetBox.x + sourceTargetBox.width / 2,
    sourceTargetBox.y + sourceTargetBox.height / 2,
    { steps: 12 }
  );
  await page.mouse.up();
  await expect(sourceColumn.getByTestId(cardTestId)).toBeVisible();
});

test("persists card and column changes across refresh and Docker restart", async ({
  page,
}) => {
  test.skip(!process.env.PLAYWRIGHT_BASE_URL, "Requires the Docker-served app.");

  const baseURL = process.env.PLAYWRIGHT_BASE_URL;
  if (!baseURL) {
    return;
  }

  const originalTitle = `Persistence card ${Date.now()}`;
  const editedTitle = `${originalTitle} edited`;
  const editedDetails = "Updated through the API and persisted.";
  const renamedColumn = `Persisted column ${Date.now()}`;

  await page.goto("/");
  await signIn(page);
  const columns = page.locator('[data-testid^="column-"]');
  const firstColumn = columns.first();
  const originalColumnTitle = await firstColumn
    .getByLabel("Column title")
    .inputValue();
  await firstColumn.getByLabel("Column title").fill(renamedColumn);
  await firstColumn.getByLabel("Column title").press("Enter");
  await expect(firstColumn.getByLabel("Column title")).toHaveValue(renamedColumn);

  await firstColumn.getByRole("button", { name: /add a card/i }).click();
  await firstColumn.getByPlaceholder("Card title").fill(originalTitle);
  await firstColumn.getByPlaceholder("Details").fill("Created through the API.");
  await firstColumn.getByRole("button", { name: /add card/i }).click();

  const card = page.locator('[data-testid^="card-"]').filter({
    hasText: originalTitle,
  });
  await expect(card).toBeVisible();
  const cardTestId = await card.getAttribute("data-testid");
  if (!cardTestId) {
    throw new Error("Unable to identify the new card.");
  }
  await card.getByRole("button", { name: `Edit ${originalTitle}` }).click();
  const editableCard = page.getByTestId(cardTestId);
  await editableCard.getByLabel("Edit card title").fill(editedTitle);
  await editableCard.getByLabel("Edit card details").fill(editedDetails);
  await editableCard.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(editedTitle, { exact: true })).toBeVisible();

  const targetColumn = columns.last();
  await targetColumn.scrollIntoViewIfNeeded();
  const cardBox = await page.getByTestId(cardTestId).boundingBox();
  const columnBox = await targetColumn.boundingBox();
  if (!cardBox || !columnBox) {
    throw new Error("Unable to resolve drag coordinates for persistence test.");
  }
  await page.mouse.move(
    cardBox.x + cardBox.width / 2,
    cardBox.y + cardBox.height / 2
  );
  await page.mouse.down();
  await page.mouse.move(
    columnBox.x + columnBox.width / 2,
    columnBox.y + 120,
    { steps: 12 }
  );
  await page.mouse.up();
  await expect(targetColumn.getByTestId(cardTestId)).toBeVisible();

  await page.reload();
  await signIn(page);
  await expect(
    page
      .locator('[data-testid^="column-"]')
      .first()
      .getByLabel("Column title")
  ).toHaveValue(renamedColumn);
  await expect(
    page
      .locator('[data-testid^="column-"]')
      .last()
      .getByTestId(cardTestId)
  ).toContainText(editedTitle);
  await expect(
    page.getByTestId(cardTestId).getByText(editedDetails, { exact: true })
  ).toBeVisible();

  execFileSync(
    "docker",
    ["compose", "-f", "../compose.yaml", "restart", "app"],
    { cwd: process.cwd(), stdio: "pipe", timeout: 60_000 }
  );
  let isReady = false;
  for (let attempt = 0; attempt < 20; attempt += 1) {
    try {
      const response = await page.request.get(baseURL);
      if (response.ok()) {
        isReady = true;
        break;
      }
    } catch (error) {
      if (!(error instanceof Error)) {
        throw error;
      }
    }
    await page.waitForTimeout(500);
  }
  if (!isReady) {
    throw new Error("Docker app did not become ready after restart.");
  }

  await page.reload();
  await signIn(page);
  await expect(
    page
      .locator('[data-testid^="column-"]')
      .first()
      .getByLabel("Column title")
  ).toHaveValue(renamedColumn);
  await expect(
    page
      .locator('[data-testid^="column-"]')
      .last()
      .getByTestId(cardTestId)
  ).toContainText(editedTitle);
  await expect(
    page.getByTestId(cardTestId).getByText(editedDetails, { exact: true })
  ).toBeVisible();

  await page
    .getByTestId(cardTestId)
    .getByRole("button", { name: `Delete ${editedTitle}` })
    .click();
  await firstColumn.getByLabel("Column title").fill(originalColumnTitle);
  await firstColumn.getByLabel("Column title").press("Enter");
  await expect(firstColumn.getByLabel("Column title")).toHaveValue(
    originalColumnTitle
  );
});

test("AI chat refreshes multiple card updates and stacks below the board on mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });

  type TestBoard = {
    columns: Array<{ id: string; title: string; cardIds: string[] }>;
    cards: Record<string, { id: string; title: string; details: string }>;
  };
  let boardReads = 0;
  let refreshedBoard: TestBoard | null = null;
  let submittedPayload: unknown;

  await page.route("**/api/users/user/ai/chat", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ messages: [] }),
      });
      return;
    }

    submittedPayload = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ message: "I created both cards.", board: {} }),
    });
  });

  await page.route("**/api/users/user/board", async (route) => {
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

    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(refreshedBoard),
    });
  });

  await page.goto("/");
  await signIn(page);
  const chat = page.getByRole("complementary", { name: "AI chat" });
  await chat.getByLabel("Message").fill("Create two cards.");
  await chat.getByRole("button", { name: "Send" }).click();

  await expect(chat.getByText("I created both cards.")).toBeVisible();
  await expect(page.getByText("Mock AI card one", { exact: true })).toBeVisible();
  await expect(page.getByText("Mock AI card two", { exact: true })).toBeVisible();
  expect(submittedPayload).toEqual({ message: "Create two cards." });
  expect(boardReads).toBe(2);

  const finalColumn = page.locator('[data-testid^="column-"]').last();
  const columnBox = await finalColumn.boundingBox();
  const chatBox = await chat.boundingBox();
  if (!columnBox || !chatBox) {
    throw new Error("Unable to resolve mobile layout bounds.");
  }
  expect(chatBox.y).toBeGreaterThan(columnBox.y + columnBox.height);

  await page.setViewportSize({ width: 1600, height: 900 });
  const wideColumnBox = await finalColumn.boundingBox();
  const wideChatBox = await chat.boundingBox();
  if (!wideColumnBox || !wideChatBox) {
    throw new Error("Unable to resolve desktop layout bounds.");
  }
  expect(wideChatBox.x).toBeGreaterThan(wideColumnBox.x + wideColumnBox.width);
});
