import { expect, test } from "vitest";
import { people, plain, report, sums } from "./report";

test("the report counts every sentence once and hides no failure", () => {
  const all = sums(report.rows);
  const needless = report.rows.filter((r) => r.result === "asked").length;
  expect(all.right + all.wrong + all.missed + needless).toBe(all.total);
  expect(all.total).toBeGreaterThanOrEqual(60);
  expect(report.rows.map((r) => r.n)).toEqual(report.rows.map((_, i) => i + 1));
});

test("nothing was saved without a yes", () => {
  expect(report.yes.replies).toBeGreaterThan(100);
  expect(report.yes.saved).toBe(0);
});

test("the short form reads like a sentence", () => {
  expect(plain("credit_sale Ramesh 2500 due=2026-12-25")).toBe("credit sale Ramesh ₹2,500 by 25 Dec");
  expect(plain("expense - 299")).toBe("expense ₹299");
});

test("the real voices hide no failure either", () => {
  const all = sums(people.rows);
  expect(all.right + all.wrong + all.missed + people.rows.filter((r) => r.result === "asked").length).toBe(all.total);
  expect(people.yes.saved).toBe(0);
});
