/** Keep the spoken order, using the latest version of each open card. */
export function reviewOrder<T extends { id: string }>(open: T[], first: string[]): T[] {
  const remaining = new Map(open.map((card) => [card.id, card]));
  const ordered: T[] = [];
  for (const id of first) {
    const card = remaining.get(id);
    if (card) ordered.push(card);
    remaining.delete(id);
  }
  return [...ordered, ...remaining.values()];
}
