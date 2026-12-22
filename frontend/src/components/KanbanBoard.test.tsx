import { beforeEach, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { KanbanBoard } from "@/components/KanbanBoard";
import type { BoardData } from "@/lib/kanban";
import { initialData } from "@/test/fixtures";
import {
  BOARD_TITLE_MAX_LENGTH,
  CARD_DETAILS_MAX_LENGTH,
  CARD_TITLE_MAX_LENGTH,
  CHAT_MESSAGE_MAX_LENGTH,
  COLUMN_TITLE_MAX_LENGTH,
  PASSWORD_MAX_LENGTH,
  USERNAME_MAX_LENGTH,
} from "@/lib/limits";

const api = vi.hoisted(() => ({
  fetchCurrentUser: vi.fn(),
  signIn: vi.fn(),
  signUp: vi.fn(),
  signOut: vi.fn(),
  fetchBoards: vi.fn(),
  createBoard: vi.fn(),
  renameBoard: vi.fn(),
  deleteBoard: vi.fn(),
  fetchBoard: vi.fn(),
  fetchAIChatHistory: vi.fn(),
  clearAIChatHistory: vi.fn(),
  sendAIChatMessage: vi.fn(),
  renameColumn: vi.fn(),
  createCard: vi.fn(),
  editCard: vi.fn(),
  moveCard: vi.fn(),
  deleteCard: vi.fn(),
}));

vi.mock("@/lib/api", () => api);

const getFirstColumn = () => screen.getAllByTestId(/column-/i)[0];

const signIn = async (username = "user", password = "password") => {
  await userEvent.type(await screen.findByLabelText("Username"), username);
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
};

const loadBoard = async () => {
  await screen.findAllByTestId(/column-/i);
};

const loadChat = async () => {
  await screen.findByText("Your conversation will appear here.");
};

describe("KanbanBoard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.clearAllMocks();
    api.fetchCurrentUser.mockRejectedValue(new Error("Please sign in."));
    api.signIn.mockImplementation(async (username: string) => username);
    api.signUp.mockImplementation(async (username: string) => username);
    api.signOut.mockResolvedValue(undefined);
    api.fetchBoards.mockResolvedValue([{ id: "board-1", title: "My board" }]);
    api.createBoard.mockImplementation(async (title: string) => ({
      id: "board-new",
      title,
    }));
    api.renameBoard.mockResolvedValue(undefined);
    api.deleteBoard.mockResolvedValue(undefined);
    api.fetchBoard.mockResolvedValue(structuredClone(initialData));
    api.fetchAIChatHistory.mockResolvedValue([]);
    api.clearAIChatHistory.mockResolvedValue(undefined);
    api.sendAIChatMessage.mockResolvedValue({ message: "I can help with that." });
    api.renameColumn.mockResolvedValue(undefined);
    api.createCard.mockImplementation(
      async (_boardId: string, _columnId: string, title: string, details: string) => ({
        id: "created-card",
        title,
        details,
      })
    );
    api.editCard.mockImplementation(
      async (_boardId: string, cardId: string, title: string, details: string) => ({
        id: cardId,
        title,
        details,
      })
    );
    api.moveCard.mockResolvedValue(undefined);
    api.deleteCard.mockResolvedValue(undefined);
  });

  it("shows the API error when sign-in fails", async () => {
    api.signIn.mockRejectedValueOnce(
      new Error("Incorrect username or password.")
    );
    render(<KanbanBoard />);

    await signIn("user", "wrong");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Incorrect username or password."
    );
    expect(api.signIn).toHaveBeenCalledWith("user", "wrong");
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();
    expect(api.fetchBoard).not.toHaveBeenCalled();
  });

  it("loads the board after signing in", async () => {
    render(<KanbanBoard />);

    expect(
      await screen.findByRole("heading", { name: "Sign in to Kanban Studio" })
    ).toBeInTheDocument();
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();

    await signIn("  alice  ", "secret password");
    await loadBoard();

    expect(api.signIn).toHaveBeenCalledWith("alice", "secret password");
    expect(screen.getByRole("heading", { name: "Kanban Studio" })).toBeInTheDocument();
    expect(screen.getByText("alice")).toBeInTheDocument();
    expect(screen.getAllByTestId(/column-/i)).toHaveLength(5);
    expect(api.fetchBoard).toHaveBeenCalledTimes(1);
  });

  it("restores an existing session without asking to sign in", async () => {
    api.fetchCurrentUser.mockResolvedValue("alice");
    render(<KanbanBoard />);

    await loadBoard();

    expect(screen.getByText("alice")).toBeInTheDocument();
    expect(screen.queryByLabelText("Username")).not.toBeInTheDocument();
    expect(api.signIn).not.toHaveBeenCalled();
  });

  it("creates an account and opens its board", async () => {
    render(<KanbanBoard />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Create an account" })
    );
    expect(
      screen.getByRole("heading", { name: "Create your Kanban Studio account" })
    ).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Username"), "new-user");
    await userEvent.type(screen.getByLabelText("Password"), "long password");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await loadBoard();

    expect(api.signUp).toHaveBeenCalledWith("new-user", "long password");
    expect(api.signIn).not.toHaveBeenCalled();
    expect(screen.getByText("new-user")).toBeInTheDocument();
  });

  it("shows the API error when the username is taken", async () => {
    api.signUp.mockRejectedValueOnce(
      new Error("That username is already taken.")
    );
    render(<KanbanBoard />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Create an account" })
    );
    await userEvent.type(screen.getByLabelText("Username"), "alice");
    await userEvent.type(screen.getByLabelText("Password"), "long password");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That username is already taken."
    );
    expect(api.fetchBoard).not.toHaveBeenCalled();
  });

  it("keeps the board and reports a failed sign-out", async () => {
    api.signOut.mockRejectedValueOnce(new Error("API unavailable"));
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();

    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));

    expect(await screen.findByTestId("api-error")).toHaveTextContent(
      "Could not sign out: API unavailable"
    );
    expect(screen.getAllByTestId(/column-/i)).toHaveLength(5);
  });

  it("loads saved chat history after signing in", async () => {
    api.fetchAIChatHistory.mockResolvedValue([
      { role: "user", content: "What is in my backlog?" },
      { role: "assistant", content: "There are two cards." },
    ]);
    render(<KanbanBoard />);

    await signIn();

    expect(await screen.findByText("There are two cards.")).toBeInTheDocument();
    expect(screen.getByText("What is in my backlog?")).toBeInTheDocument();
    expect(api.fetchAIChatHistory).toHaveBeenCalledTimes(1);
    expect(api.fetchAIChatHistory).toHaveBeenCalledWith("board-1");
  });

  it("confirms before clearing chat and keeps it empty after reopening", async () => {
    let savedMessages: Array<{ role: "user" | "assistant"; content: string }> =
      [];
    api.fetchAIChatHistory.mockImplementation(async () =>
      structuredClone(savedMessages)
    );
    api.sendAIChatMessage.mockImplementation(async (_boardId: string, message: string) => {
      savedMessages = [
        ...savedMessages,
        { role: "user", content: message },
        { role: "assistant", content: "I can help with that." },
      ];
      return { message: "I can help with that." };
    });
    api.clearAIChatHistory.mockImplementation(async () => {
      savedMessages = [];
    });
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { unmount } = render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    await loadChat();

    await userEvent.type(screen.getByLabelText("Message"), "Help me.");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("I can help with that.")).toBeInTheDocument();

    const clearButton = screen.getByRole("button", { name: "Clear chat" });
    expect(clearButton).toBeEnabled();
    await userEvent.click(clearButton);
    expect(confirm).toHaveBeenCalledWith("Clear the whole conversation?");
    expect(api.clearAIChatHistory).not.toHaveBeenCalled();
    expect(screen.getByText("Help me.")).toBeInTheDocument();

    confirm.mockReturnValue(true);
    await userEvent.click(clearButton);
    await loadChat();
    expect(api.clearAIChatHistory).toHaveBeenCalledTimes(1);
    expect(api.clearAIChatHistory).toHaveBeenCalledWith("board-1");
    expect(clearButton).toBeDisabled();
    expect(screen.queryByText("Help me.")).not.toBeInTheDocument();

    unmount();
    render(<KanbanBoard />);
    await signIn();
    await loadChat();
    expect(screen.queryByText("Help me.")).not.toBeInTheDocument();
    confirm.mockRestore();
  });

  it("keeps chat visible and reports a clear-history failure", async () => {
    api.fetchAIChatHistory.mockResolvedValue([
      { role: "user", content: "Keep this message." },
    ]);
    api.clearAIChatHistory.mockRejectedValue(new Error("API unavailable"));
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<KanbanBoard />);
    await signIn();

    await userEvent.click(
      await screen.findByRole("button", { name: "Clear chat" })
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not clear chat: API unavailable"
    );
    expect(screen.getByText("Keep this message.")).toBeInTheDocument();
    confirm.mockRestore();
  });

  it("shows a loading state while the board request is pending", async () => {
    let resolveBoard!: (board: BoardData) => void;
    api.fetchBoard.mockReturnValue(
      new Promise<BoardData>((resolve) => {
        resolveBoard = resolve;
      })
    );
    render(<KanbanBoard />);

    await signIn();
    expect(await screen.findByRole("status")).toHaveTextContent("Loading board...");

    resolveBoard(structuredClone(initialData));
    await loadBoard();
    expect(screen.queryByText("Loading board...")).not.toBeInTheDocument();
  });

  it("signs out through the API and loads the next user's board", async () => {
    const nextBoard = structuredClone(initialData);
    nextBoard.columns[0].title = "Bob backlog";
    api.fetchBoard
      .mockResolvedValueOnce(structuredClone(initialData))
      .mockResolvedValueOnce(nextBoard);
    render(<KanbanBoard />);
    await signIn("alice");
    await loadBoard();

    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(api.signOut).toHaveBeenCalledTimes(1);
    expect(
      await screen.findByRole("heading", { name: "Sign in to Kanban Studio" })
    ).toBeInTheDocument();
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();

    await signIn("bob");
    expect(await screen.findByDisplayValue("Bob backlog")).toBeInTheDocument();
    expect(screen.getByText("bob")).toBeInTheDocument();
    expect(api.fetchBoard).toHaveBeenCalledTimes(2);
  });

  it("shows a clear error and retry action when loading fails", async () => {
    api.fetchBoard.mockRejectedValueOnce(new Error("API unavailable"));
    render(<KanbanBoard />);

    await signIn();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load your board: API unavailable"
    );
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("renames a column through the API", async () => {
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();

    const column = getFirstColumn();
    const input = within(column).getByLabelText("Column title");
    await userEvent.clear(input);
    await userEvent.type(input, "New Name");
    await userEvent.tab();

    expect(
      await within(getFirstColumn()).findByDisplayValue("New Name")
    ).toBeInTheDocument();
    expect(api.renameColumn).toHaveBeenCalledWith(
      "board-1",
      initialData.columns[0].id,
      "New Name"
    );
  });

  it("adds a card through the API and deletes it", async () => {
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    const column = getFirstColumn();
    await userEvent.click(
      within(column).getByRole("button", { name: /add a card/i })
    );
    await userEvent.type(
      within(column).getByPlaceholderText("Card title"),
      "New card"
    );
    await userEvent.type(within(column).getByPlaceholderText("Details"), "Notes");
    await userEvent.click(
      within(column).getByRole("button", { name: /add card/i })
    );

    expect(await within(column).findByText("New card")).toBeInTheDocument();
    expect(api.createCard).toHaveBeenCalledWith(
      "board-1",
      initialData.columns[0].id,
      "New card",
      "Notes"
    );

    await userEvent.click(
      within(column).getByRole("button", { name: "Delete New card" })
    );
    expect(within(column).queryByText("New card")).not.toBeInTheDocument();
    expect(api.deleteCard).toHaveBeenCalledWith("board-1", "created-card");
  });

  it("edits a card through the API", async () => {
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();

    const column = getFirstColumn();
    const card = within(column).getByTestId(
      `card-${initialData.columns[0].cardIds[0]}`
    );
    await userEvent.click(
      within(card).getByRole("button", { name: /edit align roadmap themes/i })
    );
    await userEvent.clear(within(card).getByLabelText("Edit card title"));
    await userEvent.type(
      within(card).getByLabelText("Edit card title"),
      "Updated roadmap"
    );
    await userEvent.clear(within(card).getByLabelText("Edit card details"));
    await userEvent.type(
      within(card).getByLabelText("Edit card details"),
      "Updated details"
    );
    await userEvent.click(within(card).getByRole("button", { name: "Save" }));

    expect(await within(card).findByText("Updated roadmap")).toBeInTheDocument();
    expect(api.editCard).toHaveBeenCalledWith(
      "board-1",
      initialData.columns[0].cardIds[0],
      "Updated roadmap",
      "Updated details"
    );
  });

  it("keeps the existing card visible and reports a failed save", async () => {
    api.createCard.mockRejectedValueOnce(new Error("API unavailable"));
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    const column = getFirstColumn();
    await userEvent.click(
      within(column).getByRole("button", { name: /add a card/i })
    );
    await userEvent.type(
      within(column).getByPlaceholderText("Card title"),
      "Unsaved card"
    );
    await userEvent.click(
      within(column).getByRole("button", { name: /add card/i })
    );

    expect(await screen.findByTestId("api-error")).toHaveTextContent(
      "Could not save your change: API unavailable"
    );
    expect(within(column).queryByText("Unsaved card")).not.toBeInTheDocument();
    expect(within(column).getByPlaceholderText("Card title")).toHaveValue(
      "Unsaved card"
    );
  });

  it("shows chat loading and reply, then refreshes multiple AI card changes", async () => {
    const updatedBoard = structuredClone(initialData);
    const backlog = updatedBoard.columns[0];
    const firstNewCard = {
      id: "ai-card-one",
      title: "AI card one",
      details: "First update from chat.",
    };
    const secondNewCard = {
      id: "ai-card-two",
      title: "AI card two",
      details: "Second update from chat.",
    };
    updatedBoard.cards[firstNewCard.id] = firstNewCard;
    updatedBoard.cards[secondNewCard.id] = secondNewCard;
    backlog.cardIds.push(firstNewCard.id, secondNewCard.id);
    api.fetchBoard
      .mockResolvedValueOnce(structuredClone(initialData))
      .mockResolvedValueOnce(updatedBoard);

    let resolveChat!: (response: { message: string }) => void;
    api.sendAIChatMessage.mockReturnValue(
      new Promise<{ message: string }>((resolve) => {
        resolveChat = resolve;
      })
    );
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    await loadChat();

    await userEvent.type(
      screen.getByLabelText("Message"),
      "Create two planning cards."
    );
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("Thinking...")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Clear chat" })).toBeDisabled();
    expect(api.sendAIChatMessage).toHaveBeenCalledWith(
      "board-1",
      "Create two planning cards."
    );
    resolveChat({ message: "I created both cards." });

    expect(await screen.findByText("I created both cards.")).toBeInTheDocument();
    expect(await screen.findByText("AI card one")).toBeInTheDocument();
    expect(await screen.findByText("AI card two")).toBeInTheDocument();
    expect(api.fetchBoard).toHaveBeenCalledTimes(2);
  });

  it("shows refreshed column titles and card text after an AI update", async () => {
    const updatedBoard = structuredClone(initialData);
    const firstColumn = updatedBoard.columns[0];
    const firstCardId = firstColumn.cardIds[0];
    firstColumn.title = "AI renamed";
    updatedBoard.cards[firstCardId] = {
      id: firstCardId,
      title: "AI edited title",
      details: "AI edited details",
    };
    api.fetchBoard
      .mockResolvedValueOnce(structuredClone(initialData))
      .mockResolvedValueOnce(updatedBoard);
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    await loadChat();

    await userEvent.type(screen.getByLabelText("Message"), "Update the board.");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    const column = getFirstColumn();
    expect(
      await within(column).findByDisplayValue("AI renamed")
    ).toHaveAccessibleName("Column title");
    await userEvent.click(
      within(column).getByRole("button", { name: "Edit AI edited title" })
    );
    expect(within(column).getByLabelText("Edit card title")).toHaveValue(
      "AI edited title"
    );
    expect(within(column).getByLabelText("Edit card details")).toHaveValue(
      "AI edited details"
    );
  });

  it("shows a clear error when chat submission fails", async () => {
    api.sendAIChatMessage.mockRejectedValueOnce(new Error("AI is unavailable"));
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    await loadChat();
    await userEvent.type(screen.getByLabelText("Message"), "Help me.");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not send your message: AI is unavailable"
    );
    expect(screen.getByLabelText("Message")).toHaveValue("Help me.");
  });

  it("shows the rate limit message and keeps the unsent chat message", async () => {
    api.sendAIChatMessage.mockRejectedValueOnce(
      new Error("Too many AI requests. Please wait 45 seconds and try again.")
    );
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    await loadChat();

    await userEvent.type(screen.getByLabelText("Message"), "One more change.");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not send your message: Too many AI requests. Please wait 45 seconds and try again."
    );
    expect(screen.getByLabelText("Message")).toHaveValue("One more change.");
    expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();
  });

  it("caps sign-in and board title inputs at their length limits", async () => {
    render(<KanbanBoard />);
    const pastLimit = async (input: HTMLElement, limit: number) => {
      await userEvent.clear(input);
      await userEvent.click(input);
      await userEvent.paste("x".repeat(limit + 1));
      expect(input).toHaveValue("x".repeat(limit));
    };

    await pastLimit(await screen.findByLabelText("Username"), USERNAME_MAX_LENGTH);
    await pastLimit(screen.getByLabelText("Password"), PASSWORD_MAX_LENGTH);
    await userEvent.click(screen.getByRole("button", { name: "Create an account" }));
    await pastLimit(screen.getByLabelText("Username"), USERNAME_MAX_LENGTH);
    await pastLimit(screen.getByLabelText("Password"), PASSWORD_MAX_LENGTH);

    await userEvent.click(
      screen.getByRole("button", { name: "I already have an account" })
    );
    await userEvent.clear(screen.getByLabelText("Username"));
    await userEvent.clear(screen.getByLabelText("Password"));
    await signIn();
    await loadBoard();
    await pastLimit(screen.getByLabelText("Board title"), BOARD_TITLE_MAX_LENGTH);
  });

  it("caps board and chat inputs at their length limits", async () => {
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    await loadChat();
    const column = getFirstColumn();

    const fillPastLimit = async (input: HTMLElement, limit: number) => {
      await userEvent.clear(input);
      await userEvent.click(input);
      await userEvent.paste("x".repeat(limit + 1));
      expect(input).toHaveValue("x".repeat(limit));
    };

    await userEvent.click(
      within(column).getByRole("button", { name: /add a card/i })
    );
    await fillPastLimit(
      within(column).getByPlaceholderText("Card title"),
      CARD_TITLE_MAX_LENGTH
    );
    await fillPastLimit(
      within(column).getByPlaceholderText("Details"),
      CARD_DETAILS_MAX_LENGTH
    );
    await fillPastLimit(screen.getByLabelText("Message"), CHAT_MESSAGE_MAX_LENGTH);
    await fillPastLimit(
      within(column).getByLabelText("Column title"),
      COLUMN_TITLE_MAX_LENGTH
    );
  });

  it("does not save whitespace-only card or column titles", async () => {
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    const column = getFirstColumn();
    const firstCard = initialData.cards[initialData.columns[0].cardIds[0]];

    const columnTitle = within(column).getByLabelText("Column title");
    await userEvent.clear(columnTitle);
    await userEvent.type(columnTitle, "   ");
    await userEvent.tab();
    expect(columnTitle).toHaveValue(initialData.columns[0].title);
    expect(api.renameColumn).not.toHaveBeenCalled();

    await userEvent.click(
      within(column).getByRole("button", { name: `Edit ${firstCard.title}` })
    );
    const titleInput = within(column).getByLabelText("Edit card title");
    await userEvent.clear(titleInput);
    await userEvent.type(titleInput, "   ");
    await userEvent.click(within(column).getByRole("button", { name: "Save" }));
    expect(api.editCard).not.toHaveBeenCalled();
    expect(titleInput).toBeInTheDocument();

    await userEvent.click(
      within(column).getByRole("button", { name: /add a card/i })
    );
    await userEvent.type(within(column).getByPlaceholderText("Card title"), "   ");
    await userEvent.click(
      within(column).getByRole("button", { name: /add card/i })
    );
    expect(api.createCard).not.toHaveBeenCalled();
  });

  it("does not send a whitespace-only chat message", async () => {
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();
    await loadChat();

    await userEvent.type(screen.getByLabelText("Message"), "   ");

    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(api.sendAIChatMessage).not.toHaveBeenCalled();
  });

  describe("multiple boards", () => {
    const secondBoard = {
      ...structuredClone(initialData),
      id: "board-2",
      title: "Launch",
      columns: initialData.columns.map((column) => ({
        ...column,
        id: `launch-${column.id}`,
        title: `Launch ${column.title}`,
        cardIds: [],
      })),
      cards: {},
    };

    beforeEach(() => {
      api.fetchBoards.mockResolvedValue([
        { id: "board-1", title: "My board" },
        { id: "board-2", title: "Launch" },
      ]);
      api.fetchBoard.mockImplementation(async (boardId: string) =>
        structuredClone(boardId === "board-2" ? secondBoard : initialData)
      );
    });

    it("opens the first board and switches to another board", async () => {
      render(<KanbanBoard />);
      await signIn();
      await loadBoard();
      expect(api.fetchBoard).toHaveBeenCalledWith("board-1");
      expect(screen.getByLabelText("Board")).toHaveValue("board-1");

      await userEvent.selectOptions(screen.getByLabelText("Board"), "board-2");

      expect(await screen.findByDisplayValue("Launch Backlog")).toBeInTheDocument();
      expect(screen.getByLabelText("Board")).toHaveValue("board-2");
      expect(screen.getByLabelText("Board title")).toHaveValue("Launch");
      expect(screen.queryByText("Align roadmap themes")).not.toBeInTheDocument();

      const column = getFirstColumn();
      await userEvent.click(
        within(column).getByRole("button", { name: /add a card/i })
      );
      await userEvent.type(
        within(column).getByPlaceholderText("Card title"),
        "Launch task"
      );
      await userEvent.click(
        within(column).getByRole("button", { name: /add card/i })
      );
      expect(await within(column).findByText("Launch task")).toBeInTheDocument();
      expect(api.createCard).toHaveBeenCalledWith(
        "board-2",
        "launch-col-backlog",
        "Launch task",
        ""
      );

      await loadChat();
      await userEvent.type(screen.getByLabelText("Message"), "Help.");
      await userEvent.click(screen.getByRole("button", { name: "Send" }));
      await screen.findByText("I can help with that.");
      expect(api.sendAIChatMessage).toHaveBeenCalledWith("board-2", "Help.");
      expect(api.fetchBoard).toHaveBeenLastCalledWith("board-2");
    });

    it("shows and clears only the selected board's chat", async () => {
      api.fetchAIChatHistory.mockImplementation(async (boardId: string) => [
        { role: "user", content: `Question about ${boardId}` },
      ]);
      const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
      render(<KanbanBoard />);
      await signIn();
      expect(await screen.findByText("Question about board-1")).toBeInTheDocument();

      await userEvent.selectOptions(
        await screen.findByLabelText("Board"),
        "board-2"
      );

      expect(await screen.findByText("Question about board-2")).toBeInTheDocument();
      expect(screen.queryByText("Question about board-1")).not.toBeInTheDocument();
      expect(api.fetchAIChatHistory).toHaveBeenLastCalledWith("board-2");

      await userEvent.click(screen.getByRole("button", { name: "Clear chat" }));
      await loadChat();
      expect(api.clearAIChatHistory).toHaveBeenCalledWith("board-2");
      confirm.mockRestore();
    });

    it("ignores an AI reply for a board the user has left", async () => {
      let resolveChat!: (response: { message: string }) => void;
      api.sendAIChatMessage.mockReturnValue(
        new Promise<{ message: string }>((resolve) => {
          resolveChat = resolve;
        })
      );
      render(<KanbanBoard />);
      await signIn();
      await loadBoard();
      await loadChat();

      await userEvent.type(screen.getByLabelText("Message"), "Change board one.");
      await userEvent.click(screen.getByRole("button", { name: "Send" }));
      await screen.findByText("Thinking...");
      await userEvent.selectOptions(screen.getByLabelText("Board"), "board-2");
      expect(await screen.findByDisplayValue("Launch Backlog")).toBeInTheDocument();
      await loadChat();
      const boardReads = api.fetchBoard.mock.calls.length;

      resolveChat({ message: "Board one changed." });

      await waitFor(() =>
        expect(screen.getByLabelText("Board")).toHaveValue("board-2")
      );
      expect(screen.queryByText("Board one changed.")).not.toBeInTheDocument();
      expect(screen.getByDisplayValue("Launch Backlog")).toBeInTheDocument();
      expect(api.fetchBoard).toHaveBeenCalledTimes(boardReads);
    });

    it("creates a board and opens it", async () => {
      api.fetchBoard.mockImplementation(async (boardId: string) =>
        structuredClone(
          boardId === "board-new"
            ? { ...secondBoard, id: "board-new", title: "Untitled board" }
            : initialData
        )
      );
      render(<KanbanBoard />);
      await signIn();
      await loadBoard();

      await userEvent.click(screen.getByRole("button", { name: "New board" }));

      expect(api.createBoard).toHaveBeenCalledWith("Untitled board");
      await waitFor(() =>
        expect(screen.getByLabelText("Board")).toHaveValue("board-new")
      );
      expect(screen.getByLabelText("Board title")).toHaveValue("Untitled board");
      expect(
        screen.getByRole("option", { name: "Untitled board" })
      ).toBeInTheDocument();
    });

    it("renames the current board", async () => {
      render(<KanbanBoard />);
      await signIn();
      await loadBoard();

      const title = screen.getByLabelText("Board title");
      await userEvent.clear(title);
      await userEvent.type(title, "Roadmap{Enter}");

      expect(api.renameBoard).toHaveBeenCalledWith("board-1", "Roadmap");
      expect(
        await screen.findByRole("option", { name: "Roadmap" })
      ).toBeInTheDocument();
      expect(screen.getByLabelText("Board title")).toHaveValue("Roadmap");
    });

    it("keeps the old board title when a rename fails", async () => {
      api.renameBoard.mockRejectedValueOnce(new Error("API unavailable"));
      render(<KanbanBoard />);
      await signIn();
      await loadBoard();

      const title = screen.getByLabelText("Board title");
      await userEvent.clear(title);
      await userEvent.type(title, "Roadmap{Enter}");

      expect(await screen.findByTestId("api-error")).toHaveTextContent(
        "Could not save your change: API unavailable"
      );
      expect(screen.getByLabelText("Board title")).toHaveValue("My board");
      expect(screen.getByRole("option", { name: "My board" })).toBeInTheDocument();
    });

    it("confirms before deleting a board and opens the remaining one", async () => {
      const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
      render(<KanbanBoard />);
      await signIn();
      await loadBoard();

      await userEvent.click(screen.getByRole("button", { name: "Delete board" }));
      expect(confirm).toHaveBeenCalledWith(
        'Delete the board "My board" and all of its cards?'
      );
      expect(api.deleteBoard).not.toHaveBeenCalled();

      confirm.mockReturnValue(true);
      await userEvent.click(screen.getByRole("button", { name: "Delete board" }));

      expect(api.deleteBoard).toHaveBeenCalledWith("board-1");
      expect(await screen.findByDisplayValue("Launch Backlog")).toBeInTheDocument();
      expect(screen.queryByRole("option", { name: "My board" })).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Delete board" })).toBeDisabled();
      confirm.mockRestore();
    });
  });
});
