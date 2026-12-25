import { expect, test } from "vitest";
import { orderText, whatsapp } from "./order";

test("the order list as a message to nobody in particular", () => {
  const text = orderText("Sharma & Sons", [{ name: "चीनी", quantity: null }, { name: "Maggi", quantity: "2 carton" }]);
  expect(text).toBe("*Sharma & Sons*\n• चीनी\n• Maggi: 2 carton");
  const link = new URL(whatsapp(text));
  expect([link.host, link.pathname]).toEqual(["wa.me", "/"]); // no phone number in the link
  expect(link.searchParams.get("text")).toBe(text);
});
