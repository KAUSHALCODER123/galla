// Opens every screen of the built app in a real Chrome at phone size and comes back. Fails on a blank or broken screen.
import { spawn } from "node:child_process";
import { chromium } from "playwright-core";
import { python } from "./python.mjs";
import { mobileFlow } from "../tests/mobile-flow.mjs";
import { trialFlow } from "../tests/trial-flow.mjs";

const PORT = Number(process.env.GALLA_WALK_PORT ?? 8013);
const url = `http://127.0.0.1:${PORT}`;
const api = spawn(python, ["-m", "uvicorn", "galla.main:app", "--port", String(PORT), "--log-level", "warning"], {
  stdio: "inherit", env: { ...process.env, MOCK_SARVAM: "true" },
});
const bad = [];
let browser;
try {
  for (let i = 0; ; i++) {
    if (await fetch(`${url}/api/health`).then((r) => r.ok).catch(() => false)) break;
    if (i > 80) throw new Error("the app did not start");
    await new Promise((r) => setTimeout(r, 250));
  }
  browser = await chromium.launch({ channel: "chrome" });
  const page = await browser.newPage({ viewport: { width: 360, height: 740 } });
  page.setDefaultTimeout(8000);
  page.on("pageerror", (e) => bad.push(`error on ${page.url()}: ${e.message}`));
  const open = async (name) => {
    await page.locator("main h1").first().waitFor();
    if (await page.evaluate(() => scrollY > 0)) bad.push(`${name} does not start at its top`);
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) bad.push(`${name} scrolls sideways`);
  };
  await page.goto(url);
  await page.evaluate(() => localStorage.setItem("howto", "seen"));
  await page.locator(".start .stack .button").first().click();
  await page.locator(".tiles").waitFor();
  const tiles = await page.locator(".tiles a").evaluateAll((all) => all.map((a) => a.getAttribute("href")));
  for (const to of [...tiles, "/settings"]) {
    await page.locator(`a[href="${to}"]`).first().click();
    await page.waitForURL(url + to);
    await open(to);
    await page.locator("header button").first().click();
    await page.locator(".tiles").waitFor();
  }
  // Opened with no network, the app says so, and goes on by itself when the network is back.
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.goto(url);
  await page.locator(".tiles").waitFor();
  await page.context().setOffline(true);
  await page.reload();
  await page.locator(".note.bad").waitFor();
  await page.context().setOffline(false);
  await page.locator(".tiles").waitFor();
  await page.goto(`${url}/report`);
  await open("/report");
  console.log(`${tiles.length + 2} screens opened`);
  await mobileFlow(browser, url);
  await trialFlow(browser, url);
} catch (error) {
  bad.push(error.message);
} finally {
  await browser?.close();
  api.kill();
}
if (bad.length) console.log(bad.join("\n"));
process.exit(bad.length ? 1 : 0);
