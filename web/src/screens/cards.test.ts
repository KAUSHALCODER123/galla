import { expect, test } from "vitest";
import { reviewOrder } from "./cards";

const bill = { id: "bill" };
const ramesh = { id: "ramesh", version: 2 };
const order = { id: "order" };

test("the new entry comes before an earlier bill", () => {
  expect(reviewOrder([bill, ramesh], ["ramesh"])).toEqual([ramesh, bill]);
});

test("a whole day stays in spoken order, skipping closed cards and retaining updated versions", () => {
  const first = ["closed", "ramesh", "order"];
  expect(reviewOrder([bill, order, ramesh], first)).toEqual([ramesh, order, bill]);
  expect(reviewOrder([bill, order], first)).toEqual([order, bill]);
  expect(reviewOrder([bill], first)).toEqual([bill]);
});
