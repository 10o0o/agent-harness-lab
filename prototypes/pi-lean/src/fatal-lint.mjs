import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const HOME_RUFF = path.join(os.homedir(), ".local", "bin", "ruff");

function resolveRuffBin() {
  if (fs.existsSync(HOME_RUFF)) return HOME_RUFF;
  return "ruff";
}

function capErrorLines(raw, maxLines = 4) {
  const lines = String(raw ?? "")
    .split("\n")
    .map((l) => l.trimEnd())
    .filter(Boolean);
  if (lines.length === 0) return "";
  const head = lines.slice(0, maxLines).join("\n");
  return lines.length > maxLines ? `${head}\n... (+${lines.length - maxLines} more fatal syntax lines)` : head;
}

/**
 * Experiment 1 `ADOPT` winner: `+0` prompt-token fatal syntax & undefined-symbol checker.
 * Emits `""` (0 bytes) when clean; emits <= 4 concise lines ONLY on fatal syntax/name errors:
 *   - `.py`: `ruff check --select E9,F821,F822,F823` (fallback `python3 -m py_compile`)
 *   - `.sh` / `.bash`: `bash -n`
 *   - `.js` / `.mjs` / `.cjs`: `node --check`
 *
 * Never runs noisy style/formatter rules (`gofmt`, `eslint` formatting, `ruff` style).
 *
 * @param {string} fullPath
 * @returns {string}
 */
export function checkFatalSyntax(fullPath) {
  const ext = path.extname(fullPath).toLowerCase();

  if (ext === ".py") {
    const ruff = spawnSync(
      resolveRuffBin(),
      ["check", "--no-cache", "--output-format", "concise", "--select", "E9,F821,F822,F823", fullPath],
      { encoding: "utf8", timeout: 2500 }
    );
    if (!ruff.error) {
      if (ruff.status === 0) return "";
      const msg = capErrorLines(`${ruff.stdout ?? ""}\n${ruff.stderr ?? ""}`);
      return msg ? `[fatal-syntax] ${msg}` : "";
    }

    // Fallback when `ruff` is unavailable on PATH.
    const pyc = spawnSync("python3", ["-m", "py_compile", fullPath], {
      encoding: "utf8",
      timeout: 2000,
    });
    if (pyc.status === 0 || pyc.error) return "";
    const msg = capErrorLines(`${pyc.stderr ?? ""}\n${pyc.stdout ?? ""}`);
    return msg ? `[fatal-syntax] ${msg}` : "";
  }

  if (ext === ".sh" || ext === ".bash") {
    const sh = spawnSync("bash", ["-n", fullPath], { encoding: "utf8", timeout: 1500 });
    if (sh.status === 0 || sh.error) return "";
    const msg = capErrorLines(sh.stderr || sh.stdout);
    return msg ? `[fatal-syntax] ${msg}` : "";
  }

  if (ext === ".js" || ext === ".mjs" || ext === ".cjs") {
    const nd = spawnSync(process.execPath, ["--check", fullPath], { encoding: "utf8", timeout: 1500 });
    if (nd.status === 0 || nd.error) return "";
    const msg = capErrorLines(nd.stderr || nd.stdout);
    return msg ? `[fatal-syntax] ${msg}` : "";
  }

  return "";
}
