// Postgres, the API and the web app together. Ctrl+C stops all three.
import { spawn } from "node:child_process";
import { createServer } from "vite";
import { startPostgres } from "./pg.mjs";
import { python } from "./python.mjs";

const stop = process.env.DATABASE_URL ? async () => {} : await startPostgres();
const api = spawn(python, ["-m", "uvicorn", "galla.main:app", "--port", "8000", "--reload", "--reload-dir", "galla"], { stdio: "inherit" });
const web = await createServer({ root: "web" });
await web.listen();
web.printUrls();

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
