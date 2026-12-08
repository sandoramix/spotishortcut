// Regenerates src/lib/api.gen.ts and src/lib/i18n/codes.gen.ts from the
// Python sources (runs before `npm run dev` / `npm run build`).
import { spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../../../..");
const python = process.platform === "win32" ? "python" : "python3";
const result = spawnSync(python, [resolve(root, "run.py"), "--codegen"], { cwd: root, stdio: "inherit" });
process.exit(result.status ?? 1);
