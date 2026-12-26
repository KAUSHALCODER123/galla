import { expect, test } from "vitest";
import { slip } from "./parchi";

const entry = (balance_change: number, more = {}) =>
  ({ id: `${Math.random()}`, title: "", amount: Math.abs(balance_change), balance_change, day: "", is_undo: false, undone: false, voice: false, was: null, ...more });

test("a parchi adds up, oldest first, whatever was left out", () => {
  const all = [entry(-20000), entry(50000), entry(10000), entry(10000), entry(10000), entry(10000), entry(30000)];
  const made = slip(100000, all)!;
  expect(made.rows).toHaveLength(5);
  expect(made.rows.at(-1)!.balance_change).toBe(-20000);
  expect(made.before + made.rows.reduce((sum, e) => sum + e.balance_change, 0)).toBe(100000);
});

test("an undone entry is not on the parchi", () => {
  expect(slip(50000, [entry(-9000, { is_undo: true }), entry(9000, { undone: true }), entry(50000)])!.rows).toHaveLength(1);
});

test("there is no parchi for someone the shop owes, or with nothing written", () => {
  expect(slip(-50000, [entry(-50000)])).toBeNull();
  expect(slip(0, [entry(50000), entry(-50000)])).toBeNull();
  expect(slip(0, [])).toBeNull();
});
