// Everything CI runs, side by side. Prints only what failed.
import { spawn } from "node:child_process";
import { startPostgres } from "./pg.mjs";
import { python } from "./python.mjs";

const node = process.execPath;
const checks = {
  "python lint": [python, "-m", "ruff", "check", "galla", "tests"],
  "python types": [python, "-m", "mypy"],
  "python tests": [python, "-m", "pytest", "-q", "-n", "4", "--tb=short"],
  "api types": [node, "scripts/api-types.mjs", "--check"],
  "web types": [node, "node_modules/typescript/bin/tsc", "-p", "web"],
  "web lint": [node, "node_modules/oxlint/bin/oxlint", "--deny-warnings", "web/src"],
  "web tests": [node, "node_modules/vitest/vitest.mjs", "run", "--root", "web"],
  "web build": [node, "node_modules/vite/bin/vite.js", "build", "web"],
};

const stop = process.env.DATABASE_URL ? async () => {} : await startPostgres();
const failed = (await Promise.all(Object.entries(checks).map(([name, [command, ...args]]) => new Promise((resolve) => {
  const started = Date.now();
  let output = "";
  const run = spawn(command, args);
  run.stdout.on("data", (d) => (output += d));
  run.stderr.on("data", (d) => (output += d));
  run.on("error", (e) => (output += e.message));
  run.on("close", (code) => {
    console.log(`${code === 0 ? "ok  " : "FAIL"} ${name} (${((Date.now() - started) / 1000).toFixed(1)}s)`);
    if (code !== 0) console.log(output.trimEnd());
    resolve(code !== 0);
  });
})))).some(Boolean);
await stop();
process.exit(failed ? 1 : 0);
