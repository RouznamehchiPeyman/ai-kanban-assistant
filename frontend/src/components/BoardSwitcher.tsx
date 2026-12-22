"use client";

import { useState } from "react";
import type { BoardSummary } from "@/lib/kanban";
import { BOARD_TITLE_MAX_LENGTH } from "@/lib/limits";

type BoardSwitcherProps = {
  boards: BoardSummary[];
  currentBoard: BoardSummary;
  onSelect: (boardId: string) => void;
  onCreate: () => void;
  onRename: (title: string) => Promise<boolean>;
  onDelete: () => void;
  disabled: boolean;
};

const labelClass =
  "text-xs font-semibold uppercase tracking-[0.2em] text-[var(--gray-text)]";
const fieldClass =
  "rounded-xl border border-[var(--stroke)] bg-white px-3 py-2 text-sm text-[var(--navy-dark)] outline-none transition focus:border-[var(--primary-blue)]";
const buttonClass =
  "rounded-full border border-[var(--stroke)] px-4 py-2 text-sm font-semibold text-[var(--navy-dark)] transition hover:border-[var(--primary-blue)] disabled:cursor-not-allowed disabled:opacity-50";

export const BoardSwitcher = ({
  boards,
  currentBoard,
  onSelect,
  onCreate,
  onRename,
  onDelete,
  disabled,
}: BoardSwitcherProps) => {
  const [titleDraft, setTitleDraft] = useState(currentBoard.title);

  const saveTitle = async () => {
    const title = titleDraft.trim();
    if (!title || title === currentBoard.title) {
      setTitleDraft(currentBoard.title);
      return;
    }

    if (!(await onRename(title))) {
      setTitleDraft(currentBoard.title);
    }
  };

  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="flex flex-col gap-1">
        <label htmlFor="board-select" className={labelClass}>
          Board
        </label>
        <select
          id="board-select"
          value={currentBoard.id}
          onChange={(event) => onSelect(event.target.value)}
          disabled={disabled}
          className={fieldClass}
        >
          {boards.map((board) => (
            <option key={board.id} value={board.id}>
              {board.title}
            </option>
          ))}
        </select>
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor="board-title" className={labelClass}>
          Board title
        </label>
        <input
          id="board-title"
          value={titleDraft}
          onChange={(event) => setTitleDraft(event.target.value)}
          onBlur={() => void saveTitle()}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              event.currentTarget.blur();
            }
          }}
          maxLength={BOARD_TITLE_MAX_LENGTH}
          disabled={disabled}
          className={fieldClass}
        />
      </div>
      <button
        type="button"
        onClick={onCreate}
        disabled={disabled}
        className={buttonClass}
      >
        New board
      </button>
      <button
        type="button"
        onClick={onDelete}
        disabled={disabled || boards.length === 1}
        className={buttonClass}
      >
        Delete board
      </button>
    </div>
  );
};
