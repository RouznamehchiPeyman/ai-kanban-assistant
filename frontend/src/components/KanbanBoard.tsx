"use client";

import { useCallback, useEffect, useState } from "react";
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  closestCorners,
  pointerWithin,
  type CollisionDetection,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { sortableKeyboardCoordinates } from "@dnd-kit/sortable";
import { KanbanColumn } from "@/components/KanbanColumn";
import { KanbanCardPreview } from "@/components/KanbanCardPreview";
import { AIChatSidebar } from "@/components/AIChatSidebar";
import { BoardSwitcher } from "@/components/BoardSwitcher";
import { SignInForm } from "@/components/SignInForm";
import {
  createBoard as createBoardRequest,
  createCard as createCardRequest,
  deleteBoard as deleteBoardRequest,
  deleteCard as deleteCardRequest,
  editCard as editCardRequest,
  fetchBoard,
  fetchBoards,
  fetchCurrentUser,
  moveCard as moveCardRequest,
  renameBoard as renameBoardRequest,
  renameColumn as renameColumnRequest,
  signOut,
} from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import {
  moveCard as reorderCard,
  type BoardData,
  type BoardSummary,
  type Column,
} from "@/lib/kanban";

const collisionDetection: CollisionDetection = (args) => {
  const pointerCollisions = pointerWithin(args).filter(
    (collision) => collision.id !== args.active.id
  );
  if (pointerCollisions.length > 0) {
    return pointerCollisions;
  }
  return closestCorners(args).filter(
    (collision) => collision.id !== args.active.id
  );
};

export const KanbanBoard = () => {
  const [boards, setBoards] = useState<BoardSummary[]>([]);
  const [board, setBoard] = useState<BoardData | null>(null);
  const [activeCardId, setActiveCardId] = useState<string | null>(null);
  const [username, setUsername] = useState<string | null>(null);
  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: { distance: 6 },
    }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  const load = useCallback(async (readBoard: () => Promise<BoardData>) => {
    setIsLoading(true);
    setError(null);
    try {
      setBoard(await readBoard());
      return true;
    } catch (reason) {
      setError(`Could not load your board: ${errorMessage(reason)}`);
      return false;
    } finally {
      setIsLoading(false);
    }
  }, []);

  const loadBoard = (boardId: string) => load(() => fetchBoard(boardId));

  const loadFirstBoard = useCallback(
    () =>
      load(async () => {
        const summaries = await fetchBoards();
        setBoards(summaries);
        return fetchBoard(summaries[0].id);
      }),
    [load]
  );

  useEffect(() => {
    void fetchCurrentUser()
      .then(setUsername, () => setUsername(null))
      .finally(() => setIsCheckingSession(false));
  }, []);

  const isSignedIn = username !== null;
  useEffect(() => {
    if (isSignedIn) {
      void loadFirstBoard();
    }
  }, [isSignedIn, loadFirstBoard]);

  const handleSignIn = (signedInUsername: string) => {
    setIsLoading(true);
    setUsername(signedInUsername);
  };

  const handleSignOut = async () => {
    setError(null);
    try {
      await signOut();
    } catch (reason) {
      setError(`Could not sign out: ${errorMessage(reason)}`);
      return;
    }
    setBoard(null);
    setBoards([]);
    setUsername(null);
  };

  if (isCheckingSession) {
    return null;
  }

  if (!isSignedIn) {
    return <SignInForm onSignIn={handleSignIn} />;
  }

  if (!board) {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <section className="w-full max-w-md rounded-[32px] border border-[var(--stroke)] bg-white p-8 shadow-[var(--shadow)]">
          <h1 className="font-display text-2xl font-semibold text-[var(--navy-dark)]">
            Kanban Studio
          </h1>
          {isLoading ? (
            <p role="status" className="mt-4 text-sm text-[var(--gray-text)]">
              Loading board...
            </p>
          ) : (
            <>
              <p role="alert" className="mt-4 text-sm text-red-700">
                {error ?? "Your board could not be loaded."}
              </p>
              <button
                type="button"
                onClick={() => void loadFirstBoard()}
                className="mt-5 rounded-full bg-[var(--secondary-purple)] px-5 py-3 text-sm font-semibold text-white"
              >
                Try again
              </button>
            </>
          )}
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="ml-3 rounded-full border border-[var(--stroke)] px-5 py-3 text-sm font-semibold text-[var(--navy-dark)]"
          >
            Sign out
          </button>
        </section>
      </main>
    );
  }

  const save = async (operation: () => Promise<void>) => {
    setIsSaving(true);
    setError(null);
    try {
      await operation();
      return true;
    } catch (reason) {
      setError(`Could not save your change: ${errorMessage(reason)}`);
      return false;
    } finally {
      setIsSaving(false);
    }
  };

  const updateBoard = (update: (current: BoardData) => BoardData) =>
    setBoard((current) => current && update(current));

  const handleDragStart = (event: DragStartEvent) => {
    setActiveCardId(String(event.active.id));
  };

  const handleDragEnd = async ({ active, over }: DragEndEvent) => {
    setActiveCardId(null);
    if (!over) {
      return;
    }

    const cardId = String(active.id);
    const hasCard = (column: Column) => column.cardIds.includes(cardId);
    const previousColumns = board.columns;
    const nextColumns = reorderCard(previousColumns, cardId, String(over.id));
    const sourceColumn = previousColumns.find(hasCard);
    const targetColumn = nextColumns.find(hasCard);
    if (!sourceColumn || !targetColumn) {
      return;
    }

    const targetPosition = targetColumn.cardIds.indexOf(cardId);
    if (
      sourceColumn.id === targetColumn.id &&
      sourceColumn.cardIds.indexOf(cardId) === targetPosition
    ) {
      return;
    }

    updateBoard((current) => ({ ...current, columns: nextColumns }));
    const saved = await save(() =>
      moveCardRequest(board.id, cardId, targetColumn.id, targetPosition)
    );
    if (!saved) {
      updateBoard((current) => ({ ...current, columns: previousColumns }));
    }
  };

  const handleRenameColumn = (columnId: string, title: string) =>
    save(async () => {
      await renameColumnRequest(board.id, columnId, title);
      updateBoard((current) => ({
        ...current,
        columns: current.columns.map((column) =>
          column.id === columnId ? { ...column, title } : column
        ),
      }));
    });

  const handleAddCard = (columnId: string, title: string, details: string) =>
    save(async () => {
      const card = await createCardRequest(board.id, columnId, title, details);
      updateBoard((current) => ({
        ...current,
        cards: { ...current.cards, [card.id]: card },
        columns: current.columns.map((column) =>
          column.id === columnId
            ? { ...column, cardIds: [...column.cardIds, card.id] }
            : column
        ),
      }));
    });

  const handleUpdateCard = (cardId: string, title: string, details: string) =>
    save(async () => {
      const card = await editCardRequest(board.id, cardId, title, details);
      updateBoard((current) => ({
        ...current,
        cards: { ...current.cards, [card.id]: card },
      }));
    });

  const handleDeleteCard = (columnId: string, cardId: string) =>
    save(async () => {
      await deleteCardRequest(board.id, cardId);
      updateBoard((current) => ({
        ...current,
        cards: Object.fromEntries(
          Object.entries(current.cards).filter(([id]) => id !== cardId)
        ),
        columns: current.columns.map((column) =>
          column.id === columnId
            ? {
                ...column,
                cardIds: column.cardIds.filter((id) => id !== cardId),
              }
            : column
        ),
      }));
    });

  const handleCreateBoard = () =>
    save(async () => {
      const created = await createBoardRequest("Untitled board");
      setBoards((current) => [...current, created]);
      await loadBoard(created.id);
    });

  const handleRenameBoard = (title: string) =>
    save(async () => {
      await renameBoardRequest(board.id, title);
      setBoards((current) =>
        current.map((item) =>
          item.id === board.id ? { ...item, title } : item
        )
      );
      updateBoard((current) => ({ ...current, title }));
    });

  const handleDeleteBoard = async () => {
    if (
      !window.confirm(`Delete the board "${board.title}" and all of its cards?`)
    ) {
      return;
    }
    await save(async () => {
      await deleteBoardRequest(board.id);
      const remaining = boards.filter((item) => item.id !== board.id);
      setBoards(remaining);
      await loadBoard(remaining[0].id);
    });
  };

  const activeCard = activeCardId ? board.cards[activeCardId] : null;
  const isBusy = isLoading || isSaving;

  return (
    <div className="relative overflow-x-clip">
      <div className="pointer-events-none absolute left-0 top-0 h-[420px] w-[420px] -translate-x-1/3 -translate-y-1/3 rounded-full bg-[radial-gradient(circle,_rgba(32,157,215,0.25)_0%,_rgba(32,157,215,0.05)_55%,_transparent_70%)]" />
      <div className="pointer-events-none absolute bottom-0 right-0 h-[520px] w-[520px] translate-x-1/4 translate-y-1/4 rounded-full bg-[radial-gradient(circle,_rgba(117,57,145,0.18)_0%,_rgba(117,57,145,0.05)_55%,_transparent_75%)]" />

      <main className="relative mx-auto min-h-screen max-w-[1500px] px-6 pb-16 pt-12 xl:pt-6">
        <header className="flex flex-col gap-6 rounded-[32px] border border-[var(--stroke)] bg-white/80 p-8 shadow-[var(--shadow)] backdrop-blur">
          <div className="flex flex-wrap items-start justify-between gap-6">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.35em] text-[var(--gray-text)]">
                Multi-board Kanban
              </p>
              <h1 className="mt-3 font-display text-4xl font-semibold text-[var(--navy-dark)]">
                Kanban Studio
              </h1>
              <p className="mt-3 max-w-xl text-sm leading-6 text-[var(--gray-text)]">
                Keep momentum visible. Rename columns, drag cards between
                stages, and capture quick notes without getting buried in
                settings.
              </p>
            </div>
            <div className="flex shrink-0 flex-col items-end gap-3">
              <div className="flex items-center gap-3">
                <p className="text-sm text-[var(--gray-text)]">
                  Signed in as{" "}
                  <span className="font-semibold text-[var(--navy-dark)]">
                    {username}
                  </span>
                </p>
                <button
                  type="button"
                  onClick={() => void handleSignOut()}
                  disabled={isBusy}
                  className="rounded-full border border-[var(--stroke)] px-4 py-2 text-sm font-semibold text-[var(--navy-dark)] transition hover:border-[var(--primary-blue)]"
                >
                  Sign out
                </button>
              </div>
              <div className="rounded-2xl border border-[var(--stroke)] bg-[var(--surface)] px-5 py-4">
                <p className="text-xs font-semibold uppercase tracking-[0.25em] text-[var(--gray-text)]">
                  Focus
                </p>
                <p className="mt-2 text-lg font-semibold text-[var(--primary-blue)]">
                  Many boards. Five columns. Zero clutter.
                </p>
              </div>
            </div>
          </div>
          <BoardSwitcher
            key={`${board.id}:${board.title}`}
            boards={boards}
            currentBoard={board}
            onSelect={(boardId) => void loadBoard(boardId)}
            onCreate={() => void handleCreateBoard()}
            onRename={handleRenameBoard}
            onDelete={() => void handleDeleteBoard()}
            disabled={isBusy}
          />
          <div className="flex flex-wrap items-center gap-4">
            {board.columns.map((column) => (
              <div
                key={column.id}
                className="flex items-center gap-2 rounded-full border border-[var(--stroke)] px-4 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-[var(--navy-dark)]"
              >
                <span className="h-2 w-2 rounded-full bg-[var(--accent-yellow)]" />
                {column.title}
              </div>
            ))}
          </div>
        </header>

        {isBusy && (
          <p role="status" className="mt-6 text-sm text-[var(--gray-text)]">
            {isLoading ? "Loading board..." : "Saving..."}
          </p>
        )}
        {error && (
          <p
            role="alert"
            data-testid="api-error"
            className="mt-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            {error}
          </p>
        )}

        <div className="mt-6 grid min-w-0 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div
            role="region"
            aria-label="Kanban board"
            tabIndex={0}
            className="min-w-0 overflow-x-auto xl:overscroll-x-contain"
          >
            <DndContext
              sensors={sensors}
              collisionDetection={collisionDetection}
              onDragStart={handleDragStart}
              onDragEnd={handleDragEnd}
            >
              <section className="grid min-w-full grid-cols-1 gap-6 sm:grid-cols-2 xl:grid-cols-5 xl:gap-3">
                {board.columns.map((column) => (
                  <KanbanColumn
                    key={`${column.id}:${column.title}`}
                    column={column}
                    cards={column.cardIds.map((cardId) => board.cards[cardId])}
                    onRename={handleRenameColumn}
                    onAddCard={handleAddCard}
                    onDeleteCard={handleDeleteCard}
                    onUpdateCard={handleUpdateCard}
                    disabled={isBusy}
                  />
                ))}
              </section>
              <DragOverlay>
                {activeCard ? (
                  <div className="w-[260px]">
                    <KanbanCardPreview card={activeCard} />
                  </div>
                ) : null}
              </DragOverlay>
            </DndContext>
          </div>
          <AIChatSidebar
            key={board.id}
            boardId={board.id}
            onBoardUpdate={() => loadBoard(board.id)}
          />
        </div>
      </main>
    </div>
  );
};
