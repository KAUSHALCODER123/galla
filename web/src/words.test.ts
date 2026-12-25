import { expect, test } from "vitest";
import bn from "./lang/bn.json";
import { LANGUAGES, problem, rupees, speak } from "./words";

test.each([[400000, "₹4,000"], [12345600, "₹1,23,456"], [50, "₹0.5"], [0, "₹0"]])("%i paise is %s", (paise, shown) => {
  expect(rupees(paise)).toBe(shown);
});

test("a code we don't know still gets a sentence", () => {
  const say = speak("en");
  expect(problem(say, "locked")).toMatch(/15 minutes/);
  expect(problem(say, "surprise")).toBe(say("err_error"));
});

test.each(LANGUAGES)("%s has every word", (code) => {
  const say = speak(code);
  const words = Object.keys(bn) as (keyof typeof bn)[];
  expect(words.filter((word) => !say(word)?.trim())).toEqual([]);
});
