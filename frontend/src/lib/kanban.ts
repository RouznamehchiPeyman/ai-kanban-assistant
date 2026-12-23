export type Card = {
  id: string;
  title: string;
  details: string;
};

export type Column = {
  id: string;
  title: string;
  cardIds: string[];
};

export type BoardSummary = {
  id: string;
  title: string;
};

export type BoardData = BoardSummary & {
  columns: Column[];
  cards: Record<string, Card>;
};

const findColumn = (columns: Column[], id: string) =>
  columns.find((column) => column.id === id || column.cardIds.includes(id));

/** Move a card to another card's position, or to the end of a column. */
export const moveCard = (
  columns: Column[],
  activeId: string,
  overId: string
): Column[] => {
  const activeColumn = findColumn(columns, activeId);
  const overColumn = findColumn(columns, overId);
  if (!activeColumn || !overColumn) {
    return columns;
  }

  const overIndex = overColumn.cardIds.indexOf(overId);
  return columns.map((column) => {
    if (column !== activeColumn && column !== overColumn) {
      return column;
    }
    const cardIds = column.cardIds.filter((cardId) => cardId !== activeId);
    if (column === overColumn) {
      const insertIndex = overIndex === -1 ? cardIds.length : overIndex;
      cardIds.splice(insertIndex, 0, activeId);
    }
    return { ...column, cardIds };
  });
};
