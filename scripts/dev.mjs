// Postgres, the API and the web app together. Ctrl+C stops all three.
import { spawn } from "node:child_process";
import net from "node:net";
import { createServer } from "vite";
import { startPostgres } from "./pg.mjs";
import { python } from "./python.mjs";

const isFree = (port) => new Promise((resolve) => {
  const probe = net.createServer();
  probe.once("error", () => resolve(false));
  probe.listen(port, "127.0.0.1", () => probe.close(() => resolve(true)));
});

/** 8000 is a popular port. If another program has it, use the next free one. */
async function freePort(first) {
  for (let port = first; port < first + 20; port++) if (await isFree(port)) return port;
  throw new Error(`No free port between ${first} and ${first + 19}`);
}

/** Waits up to 30 seconds, so the page never opens before the API is ready. */
async function answers(url) {
  for (let tries = 0; tries < 100; tries++) {
    if (await fetch(url).then((r) => r.ok, () => false)) return;
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
}

const apiPort = await freePort(8000);
const stop = process.env.DATABASE_URL ? async () => {} : await startPostgres();
const api = spawn(python, ["-m", "uvicorn", "galla.main:app", "--port", String(apiPort), "--reload", "--reload-dir", "galla"], { stdio: "inherit" });
const web = await createServer({ root: "web", server: { proxy: { "/api": `http://127.0.0.1:${apiPort}` } } });
await web.listen();
await answers(`http://127.0.0.1:${apiPort}/api/health`);
web.printUrls();
if (apiPort !== 8000) console.log(`  Port 8000 is busy, so the API is on ${apiPort}`);

let closing = false;
async function close(code = 0) {
  if (closing) return;
  closing = true;
  api.kill();
  await Promise.allSettled([web.close(), stop()]);
  process.exit(code);
}
api.on("exit", (code) => void close(code ?? 1));
process.on("SIGINT", () => void close());
process.on("SIGTERM", () => void close());
