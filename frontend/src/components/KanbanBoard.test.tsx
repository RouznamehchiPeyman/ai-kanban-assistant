import { beforeEach, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { KanbanBoard } from "@/components/KanbanBoard";
import { initialData, type BoardData } from "@/lib/kanban";

const api = vi.hoisted(() => ({
  fetchBoard: vi.fn(),
  fetchAIChatHistory: vi.fn(),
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
  await userEvent.type(screen.getByLabelText("Username"), username);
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
    vi.clearAllMocks();
    api.fetchBoard.mockResolvedValue(structuredClone(initialData));
    api.fetchAIChatHistory.mockResolvedValue([]);
    api.sendAIChatMessage.mockResolvedValue({ message: "I can help with that." });
    api.renameColumn.mockResolvedValue(undefined);
    api.createCard.mockImplementation(
      async (_columnId: string, title: string, details: string) => ({
        id: "created-card",
        title,
        details,
      })
    );
    api.editCard.mockImplementation(
      async (cardId: string, title: string, details: string) => ({
        id: cardId,
        title,
        details,
      })
    );
    api.moveCard.mockResolvedValue(undefined);
    api.deleteCard.mockResolvedValue(undefined);
  });

  it("rejects an incorrect username", async () => {
    render(<KanbanBoard />);

    await signIn("wrong", "password");

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Incorrect username or password."
    );
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();
    expect(api.fetchBoard).not.toHaveBeenCalled();
  });

  it("rejects an incorrect password", async () => {
    render(<KanbanBoard />);

    await signIn("user", "wrong");

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Incorrect username or password."
    );
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();
    expect(api.fetchBoard).not.toHaveBeenCalled();
  });

  it("loads the board after signing in with the dummy credentials", async () => {
    render(<KanbanBoard />);

    expect(
      screen.getByRole("heading", { name: "Sign in to Kanban Studio" })
    ).toBeInTheDocument();
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();

    await signIn();
    await loadBoard();

    expect(screen.getByRole("heading", { name: "Kanban Studio" })).toBeInTheDocument();
    expect(screen.getAllByTestId(/column-/i)).toHaveLength(5);
    expect(api.fetchBoard).toHaveBeenCalledTimes(1);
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

  it("loads the board again after signing out and back in", async () => {
    render(<KanbanBoard />);
    await signIn();
    await loadBoard();

    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(
      screen.getByRole("heading", { name: "Sign in to Kanban Studio" })
    ).toBeInTheDocument();
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();

    await signIn();
    await loadBoard();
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

    expect(await within(column).findByDisplayValue("New Name")).toBeInTheDocument();
    expect(api.renameColumn).toHaveBeenCalledWith(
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
      initialData.columns[0].id,
      "New card",
      "Notes"
    );

    await userEvent.click(
      within(column).getByRole("button", { name: "Delete New card" })
    );
    expect(within(column).queryByText("New card")).not.toBeInTheDocument();
    expect(api.deleteCard).toHaveBeenCalledWith("created-card");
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
    expect(api.sendAIChatMessage).toHaveBeenCalledWith(
      "Create two planning cards."
    );
    resolveChat({ message: "I created both cards." });

    expect(await screen.findByText("I created both cards.")).toBeInTheDocument();
    expect(await screen.findByText("AI card one")).toBeInTheDocument();
    expect(await screen.findByText("AI card two")).toBeInTheDocument();
    expect(api.fetchBoard).toHaveBeenCalledTimes(2);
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
});
