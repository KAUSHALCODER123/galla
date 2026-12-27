import assert from "node:assert/strict";

export async function trialFlow(browser, url) {
  const page = await browser.newPage({ viewport: { width: 360, height: 740 }, serviceWorkers: "block" });
  page.setDefaultTimeout(6000);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const task = page.locator(".trial-task");
  const posts = [];
  page.on("request", (request) => {
    if (request.method() === "POST") posts.push(new URL(request.url()).pathname);
  });
  await page.goto(url + "/try?test=1");
  await button("Nahi, rehne do").waitFor();
  await page.evaluate(() => document.fonts.ready);
  const decline = await button("Nahi, rehne do").boundingBox();
  assert.ok(decline.y + decline.height <= page.viewportSize().height);
  await button("Nahi, rehne do").click();
  await page.getByText("Theek hai, kuch save nahi hua.").waitFor();
  assert.deepEqual(posts, []);
  await page.reload();
  await button("Haan, theek hai").click();
  await page.getByText("Sharma General Store").waitFor();
  assert.match(await task.innerText(), /test · 1\/3.*Ramesh/);
  assert.doesNotMatch(await task.innerText(), /Sunita/);
  await page.locator('a[href="#/khata"]').click();
  await page.locator('input[type="search"]').waitFor();
  await button("Main atak gaya").click();
  await button("Phir try karun").click();
  await page.locator("header button").first().click();
  const enter = async (words) => {
    await page.locator(".talk input").fill(words);
    await page.locator(".talk input").press("Enter");
    await page.locator(".card").waitFor();
  };
  await enter("Ramesh ne 500 ka saman udhaar liya");
  await button("Ho gaya").click();
  await page.getByText("Abhi nahi hua. Phir se koshish karein.").waitFor();
  await button("Haan, likho").click();
  await page.locator(".said").waitFor();
  await button("Ho gaya").click();
  await page.getByLabel("Kitne rupaye?").fill("4,000");
  await button("Jawab dein").click();
  await task.getByText(/Sunita/).waitFor();
  await enter("Sunita ne 300 wapas diye");
  await button("Haan, likho").click();
  await page.locator(".said", { hasText: "Sunita" }).waitFor();
  await button("Ho gaya").click();
  await page.getByText("Kahan atke, ya kya ajeeb laga?", { exact: false }).waitFor();
  assert.equal(await page.locator('[aria-pressed="true"]').count(), 0);
  assert.equal(await page.locator("input").count(), 0);
  const sent = page.waitForRequest((request) => request.url().endsWith("/api/try/feedback"));
  await button("Jawab bhejein").click();
  assert.deepEqual((await sent).postDataJSON(), { role: null, daily: null, feedback: null });
  await page.getByText("Shukriya!").waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  assert.equal(posts.filter((p) => p === "/api/try").length, 1);
  await page.close();
}
