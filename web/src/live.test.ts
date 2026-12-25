import { expect, test } from "vitest";
import { repeats, together } from "./live";

test("one answer that arrives twice is one answer", () => {
  expect(together("", "हाँ।")).toBe("हाँ।");
  expect(together("हाँ।", "हाँ, लिख दो।")).toBe("हाँ, लिख दो।");
  expect(together("नहीं, बस।", "नहीं।")).toBe("नहीं, बस।");
  expect(together("Haan.", "Nahi, ruko.")).toBe("Haan. Nahi, ruko.");
});

test("the agent's voice is played only when it repeats Galla", () => {
  const galla = "Ramesh से पैसा मिला: एक हज़ार रुपये। लिख दूँ?";
  expect(repeats("Ramesh से पैसा मिला, एक हज़ार रुपये. लिख दूँ?", galla)).toBe(true);
  expect(repeats("लिख दूँ?", galla)).toBe(true);
  expect(repeats("Ramesh से पैसा मिला: दो हज़ार रुपये। लिख दूँ?", galla)).toBe(false);
  expect(repeats("ज़रूर! लिख दिया।", galla)).toBe(false);
  expect(repeats("...", galla)).toBe(false);
});
