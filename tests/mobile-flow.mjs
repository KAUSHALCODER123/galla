// Entries, bills and the khata as a shopkeeper uses them, on a phone-size screen. scripts/walk.mjs runs it with the mock.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "playwright-core";

export async function mobileFlow(browser, url) {
  const page = await browser.newPage({ viewport: { width: 360, height: 740 }, serviceWorkers: "block" });
  page.setDefaultTimeout(5000);
  const at = (selector) => page.locator(selector).first();
  const type = async (words) => {
    await at(".talk input").fill(words);
    await at(".talk input").press("Enter");
  };
  await page.goto(url);
  await at(".start .stack button").click();
  await at(".talk .small").waitFor(); // mock voice notice
  await page.getByRole("button", { name: "Paisa chhupayein" }).click();
  await type("Aaj ki bikri 7000");
  assert.equal(await at(".card .amount").innerText(), "₹ •••");
  await page.getByRole("button", { name: "Paisa dikhayein" }).click();
  assert.equal(await at(".card .amount").innerText(), "₹7,000");
  await page.getByRole("button", { name: "Nahi, rehne do" }).click();
  await at(".plan").waitFor();
  await at('a[href="/bill"]').click();
  await at(".inbox li:nth-child(2) button").click();
  await at(".card").waitFor();
  await at("header button").click();
  await at(".card").waitFor();
  await type("Ramesh ko 375 ka saman udhaar diya");
  await page.locator(".card .amount", { hasText: "375" }).waitFor();
  await type("haan");
  assert.match(await at(".said").innerText(), /Ramesh/);
  assert.match(await at(".card .heard").innerText(), /Gupta/);
  await page.waitForFunction(() => document.querySelector(".card").getBoundingClientRect().bottom <=
    document.querySelector(".talk").getBoundingClientRect().top);
  await type("nahi");
  await at(".plan").waitFor();
  await at('a[href="/khata"]').click();
  await at('input[type="search"]').fill("Ramesh");
  await at("li a").click();
  await at(".big").waitFor();
  await at("header button").click();
  assert.equal(await at('input[type="search"]').inputValue(), "Ramesh");
  await page.goBack();
  await at(".plan").waitFor();
  await page.context().setOffline(true);
  await type("Ramesh ko 320 ka saman udhaar diya");
  await at(".warn").waitFor();
  await page.context().setOffline(false);
  await at(".card").waitFor();
  assert.equal(await page.locator(".bad").count(), 0);
  await type("nahi");
  await at(".plan").waitFor();

  await at('a[href="/bill"]').click();
  const down = (route) => route.fulfill({ status: 503, json: { code: "bill_down" } });
  await page.route("**/api/messages", down);
  const text = "Rs 640.00 credited to A/c XX4417 by UPI from IMRAN.";
  await at("textarea").fill(text);
  await at("form button").click();
  await at(".bad").waitFor();
  assert.equal(await at("textarea").inputValue(), text);
  await at('a[href="/"]').click();
  await at('a[href="/bill"]').click();
  await at(".inbox li:nth-child(2) button").click();
  await at(".card .main").click();
  await page.route("**/api/originals/*", down, { times: 1 });
  await at("main > button.wide").click();
  await at(".bad").waitFor();
  assert.equal(await page.locator("main > section > button.main").count(), 0);
  await at("main > button.wide").click();
  await page.locator(".said").nth(1).waitFor();
  assert.equal(await page.locator(".card").count(), 0);

  // The monthly page: asked first, then made, then checked. The mock makes it here.
  await page.goto(`${url}/settings`);
  const make = page.getByRole("button", { name: "Mahine ka hisaab banao" });
  await make.click();
  assert.match(await page.locator(".note.warn").first().innerText(), /customers ke naam/);
  await page.getByRole("button", { name: "Haan, file bhejo" }).click();
  await page.locator(".month a[href='/api/month/page']").waitFor({ timeout: 12000 });
  const [pdf] = await Promise.all([page.waitForEvent("download"), page.locator(".month a").click()]);
  assert.equal(pdf.suggestedFilename(), "galla-hisaab.pdf");

  // The month guide copies the same instructions that are in the repo.
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"], { origin: url });
  await page.goto(`${url}/settings`);
  const guide = page.locator("details", { has: page.locator(".steps") });
  await guide.locator("summary").click();
  await guide.locator("button").click();
  const plain = (text) => text.replaceAll("\r", "");
  await page.waitForFunction(() => document.querySelector(".steps [role=status]"));
  assert.equal(plain(await page.evaluate(() => navigator.clipboard.readText())), plain(readFileSync("cowork/agent.md", "utf8")));
}
