// Runs one command with Postgres up, then stops Postgres if this script started it.
import { spawn } from "node:child_process";
import { startPostgres } from "./pg.mjs";
const stop = await startPostgres();
const [command, ...args] = process.argv.slice(2);
const code = await new Promise((resolve) => spawn(command, args, { stdio: "inherit" }).on("exit", resolve));
await stop();
process.exit(code ?? 1);
