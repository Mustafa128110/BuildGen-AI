import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";

export const backendDirectory = fileURLToPath(new URL("../backend/", import.meta.url));
const localPython = fileURLToPath(new URL(
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
  new URL("../backend/", import.meta.url),
));
export const python = process.env.BUILDGEN_PYTHON
  ? (/[/\\]/.test(process.env.BUILDGEN_PYTHON) ? resolve(process.env.BUILDGEN_PYTHON) : process.env.BUILDGEN_PYTHON)
  : existsSync(localPython) ? localPython : process.platform === "win32" ? "python" : "python3";

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const result = spawnSync(python, process.argv.slice(2), { cwd: backendDirectory, stdio: "inherit" });
  if (result.error) console.error(result.error.message);
  process.exitCode = result.status ?? 1;
}
