import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { KanbanBoard } from "@/components/KanbanBoard";

const getFirstColumn = () => screen.getAllByTestId(/column-/i)[0];

const signIn = async (username = "user", password = "password") => {
  await userEvent.type(screen.getByLabelText("Username"), username);
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
};

describe("KanbanBoard", () => {
  it("rejects an incorrect username", async () => {
    render(<KanbanBoard />);

    await signIn("wrong", "password");

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Incorrect username or password."
    );
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();
  });

  it("rejects an incorrect password", async () => {
    render(<KanbanBoard />);

    await signIn("user", "wrong");

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Incorrect username or password."
    );
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();
  });

  it("signs in with the dummy credentials and hides the board before sign-in", async () => {
    render(<KanbanBoard />);

    expect(
      screen.getByRole("heading", { name: "Sign in to Kanban Studio" })
    ).toBeInTheDocument();
    expect(screen.queryByTestId(/column-/i)).not.toBeInTheDocument();

    await signIn();

    expect(screen.getByRole("heading", { name: "Kanban Studio" })).toBeInTheDocument();
    expect(screen.getAllByTestId(/column-/i)).toHaveLength(5);
  });

  it("logs out and keeps board changes in the frontend session", async () => {
    render(<KanbanBoard />);
    await signIn();

    const column = getFirstColumn();
    await userEvent.click(within(column).getByRole("button", { name: /add a card/i }));
    await userEvent.type(within(column).getByPlaceholderText("Card title"), "Session card");
    await userEvent.click(within(column).getByRole("button", { name: /add card/i }));

    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(
      screen.getByRole("heading", { name: "Sign in to Kanban Studio" })
    ).toBeInTheDocument();
    expect(screen.queryByText("Session card")).not.toBeInTheDocument();

    await signIn();

    expect(screen.getByText("Session card")).toBeInTheDocument();
  });

  it("renders five columns", async () => {
    render(<KanbanBoard />);
    await signIn();
    expect(screen.getAllByTestId(/column-/i)).toHaveLength(5);
  });

  it("renames a column", async () => {
    render(<KanbanBoard />);
    await signIn();
    const column = getFirstColumn();
    const input = within(column).getByLabelText("Column title");
    await userEvent.clear(input);
    await userEvent.type(input, "New Name");
    expect(input).toHaveValue("New Name");
  });

  it("adds and removes a card", async () => {
    render(<KanbanBoard />);
    await signIn();
    const column = getFirstColumn();
    const addButton = within(column).getByRole("button", {
      name: /add a card/i,
    });
    await userEvent.click(addButton);

    const titleInput = within(column).getByPlaceholderText(/card title/i);
    await userEvent.type(titleInput, "New card");
    const detailsInput = within(column).getByPlaceholderText(/details/i);
    await userEvent.type(detailsInput, "Notes");

    await userEvent.click(within(column).getByRole("button", { name: /add card/i }));

    expect(within(column).getByText("New card")).toBeInTheDocument();

    const deleteButton = within(column).getByRole("button", {
      name: /delete new card/i,
    });
    await userEvent.click(deleteButton);

    expect(within(column).queryByText("New card")).not.toBeInTheDocument();
  });
});
