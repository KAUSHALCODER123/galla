// Run with node tests/mobile-flow.mjs against the built local app on port 8015, with MOCK_SARVAM=true.
import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({ viewport: { width: 360, height: 740 }, serviceWorkers: "block" });
  page.setDefaultTimeout(5000);
  const at = (selector) => page.locator(selector).first();
  const type = async (words) => {
    await at(".talk input").fill(words);
    await at(".talk input").press("Enter");
  };
  await page.goto("http://127.0.0.1:8015");
  await at(".start .stack button").click();
  await at(".talk .small").waitFor(); // mock voice notice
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
} finally {
  await browser.close();
}
