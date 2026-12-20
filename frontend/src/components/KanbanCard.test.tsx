import { vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DndContext } from "@dnd-kit/core";
import { KanbanCard } from "@/components/KanbanCard";
import type { Card } from "@/lib/kanban";

const renderCard = (card: Card) => (
  <DndContext>
    <KanbanCard
      card={card}
      onDelete={vi.fn()}
      onUpdate={vi.fn().mockResolvedValue(true)}
      disabled={false}
    />
  </DndContext>
);

describe("KanbanCard", () => {
  it("opens the edit form with the latest card values after new props", async () => {
    const { rerender } = render(
      renderCard({ id: "card-1", title: "Old title", details: "Old details" })
    );
    rerender(
      renderCard({ id: "card-1", title: "New title", details: "New details" })
    );

    await userEvent.click(screen.getByRole("button", { name: "Edit New title" }));

    expect(screen.getByLabelText("Edit card title")).toHaveValue("New title");
    expect(screen.getByLabelText("Edit card details")).toHaveValue(
      "New details"
    );
  });
});
