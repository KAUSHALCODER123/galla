import { existsSync } from "node:fs";
import path from "node:path";
const venv = path.resolve(process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
/** The project's own Python, or the one on PATH in CI. */
export const python = existsSync(venv) ? venv : "python";
