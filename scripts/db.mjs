import { startPostgres } from "./pg.mjs";
const stop = await startPostgres();
console.log(`Postgres is running on 127.0.0.1:${process.env.GALLA_PG_PORT ?? 54329}. Press Ctrl+C to stop.`);
process.on("SIGINT", () => void stop().then(() => process.exit()));
setInterval(() => {}, 1 << 30);
