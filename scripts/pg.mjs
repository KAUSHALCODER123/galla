// A real Postgres for development and tests, kept in .pgdata. Nothing to install.
import { existsSync } from "node:fs";
import net from "node:net";
import EmbeddedPostgres from "embedded-postgres";

const PORT = Number(process.env.GALLA_PG_PORT ?? 54329); // another one lets two checkouts run side by side

export function isUp() {
  return new Promise((resolve) => {
    const socket = net.connect(PORT, "127.0.0.1", () => { socket.end(); resolve(true); });
    socket.on("error", () => resolve(false));
  });
}

/** Starts Postgres unless it is already running. Returns a function that stops what this call started. */
export async function startPostgres() {
  if (await isUp()) return async () => {};
  const pg = new EmbeddedPostgres({
    databaseDir: ".pgdata", port: PORT, user: "postgres", password: "postgres", persistent: true,
    initdbFlags: ["--encoding=UTF8", "--locale=C"], onLog: () => {}, onError: () => {},
  });
  if (!existsSync(".pgdata/PG_VERSION")) await pg.initialise();
  await pg.start();
  await pg.createDatabase("galla").catch(() => {}); // already there after the first run
  return () => pg.stop();
}
