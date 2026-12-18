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
