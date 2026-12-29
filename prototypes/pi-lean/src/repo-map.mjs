import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const IGNORED_DIRS = new Set([
  ".git",
  "node_modules",
  ".venv",
  "venv",
  "dist",
  "build",
  "target",
  ".next",
  "__pycache__",
  ".pytest_cache",
  ".ruff_cache",
  ".mypy_cache",
]);

const ENTRYPOINT_NAMES = new Set([
  "package.json",
  "Cargo.toml",
  "pyproject.toml",
  "go.mod",
  "Makefile",
  "tsconfig.json",
  "README.md",
  "AGENTS.md",
]);

/** @type {Map<string, string>} */
const sessionRepoMapCache = new Map();

function listTrackedOrShallowFiles(cwd) {
  try {
    const out = execFileSync("git", ["-C", cwd, "ls-files"], {
      encoding: "utf8",
      timeout: 1500,
      stdio: ["ignore", "pipe", "ignore"],
      maxBuffer: 4 * 1024 * 1024,
    });
    const files = out.split("\n").map((s) => s.trim()).filter(Boolean);
    if (files.length > 0) return files;
  } catch {
    // Not a git repo or git unavailable; fall back to shallow directory walk.
  }

  /** @type {string[]} */
  const collected = [];
  const walk = (dir, relPrefix, depth) => {
    if (depth > 3 || collected.length >= 2000) return;
    let entries = [];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      if (entry.name.startsWith(".env")) continue;
      if (IGNORED_DIRS.has(entry.name)) continue;
      const rel = relPrefix ? `${relPrefix}/${entry.name}` : entry.name;
      if (entry.isDirectory()) {
        walk(path.join(dir, entry.name), rel, depth + 1);
      } else if (entry.isFile()) {
        collected.push(rel);
      }
    }
  };
  walk(cwd, "", 1);
  return collected.sort();
}

/**
 * Generates a $0, <50ms deterministic cold-start repository map.
 * Cached per `cwd` for the entire session so Turn 1..N `systemPrompt` remains
 * byte-for-byte identical, preserving >93% KV-Cache hit rate.
 *
 * @param {string} cwd
 * @param {{ maxEntries?: number, forceRefresh?: boolean }} [options]
 * @returns {string}
 */
export function getCachedColdRepoMap(cwd, options = {}) {
  const normalizedCwd = path.resolve(cwd);
  const maxEntries = options.maxEntries ?? 40;
  const cacheKey = `${normalizedCwd}::${maxEntries}`;

  if (!options.forceRefresh && sessionRepoMapCache.has(cacheKey)) {
    return sessionRepoMapCache.get(cacheKey) ?? "";
  }

  const files = listTrackedOrShallowFiles(normalizedCwd);
  if (files.length === 0) {
    sessionRepoMapCache.set(cacheKey, "");
    return "";
  }

  const rootEntrypoints = [];
  /** @type {Map<string, { count: number, samples: string[] }>} */
  const buckets = new Map();

  for (const file of files) {
    const parts = file.split("/");
    if (parts.length === 1) {
      if (ENTRYPOINT_NAMES.has(file) || rootEntrypoints.length < 8) {
        rootEntrypoints.push(file);
      }
      continue;
    }
    const bucketKey = parts.length >= 3 ? `${parts[0]}/${parts[1]}` : parts[0];
    const cur = buckets.get(bucketKey) ?? { count: 0, samples: [] };
    cur.count += 1;
    if (cur.samples.length < 2) {
      cur.samples.push(parts.slice(bucketKey.split("/").length).join("/"));
    }
    buckets.set(bucketKey, cur);
  }

  const sortedBuckets = [...buckets.entries()]
    .sort((a, b) => b[1].count - a[1].count || a[0].localeCompare(b[0]))
    .slice(0, Math.max(1, maxEntries - 2));

  const lines = [
    `<repo_map total_files="${files.length}">`,
  ];
  if (rootEntrypoints.length > 0) {
    lines.push(`root: ${rootEntrypoints.join(", ")}`);
  }
  for (const [dir, info] of sortedBuckets) {
    const sampleSuffix = info.samples.length > 0 ? ` (e.g. ${info.samples.join(", ")})` : "";
    lines.push(`${dir}/ [${info.count} files]${sampleSuffix}`);
  }
  if (buckets.size > sortedBuckets.length) {
    lines.push(`... +${buckets.size - sortedBuckets.length} more directories (use 'rg --files <dir>' if needed)`);
  }
  lines.push("</repo_map>");

  const rendered = lines.join("\n");
  sessionRepoMapCache.set(cacheKey, rendered);
  return rendered;
}

export function clearRepoMapCache() {
  sessionRepoMapCache.clear();
}

/**
 * Optional one-shot read-only cold scout (`pi --print --no-session`) for 5,000+ file repos.
 * Never blocks direct `rg`/`read` and forbids multi-turn ping-pong.
 *
 * @param {string} query
 * @param {{ cwd?: string, model?: string, timeoutSec?: number, signal?: AbortSignal }} [options]
 * @returns {Promise<string>}
 */
export async function runOneShotColdScout(query, options = {}) {
  const cwd = options.cwd ?? process.cwd();
  const model = options.model ?? "opencode-go/deepseek-v4.1-flash";
  const timeoutSec = options.timeoutSec ?? 60;

  const prompt = [
    "Read-only cold repository scout. Do NOT edit or write any files.",
    "Use `rg` / `find` to locate the top 5 most relevant `file:line` entrypoints for the query below.",
    "Reply in <= 25 lines with ONLY a `file:line - 1-line role` table.",
    `Query: ${query}`,
  ].join("\n");

  return new Promise((resolve) => {
    const child = spawn("pi", ["--print", "--no-session", "--model", model, prompt], {
      cwd,
      stdio: ["ignore", "pipe", "pipe"],
      env: { ...process.env },
    });

    const chunks = [];
    let settled = false;
    const finish = (msg) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(msg);
    };

    child.stdout.on("data", (b) => chunks.push(Buffer.from(b)));
    child.stderr.on("data", (b) => chunks.push(Buffer.from(b)));
    child.on("error", (err) => {
      finish(`[pi-lean scout unavailable: ${err.message}] Fall back to direct 'rg -n' in main session.`);
    });
    child.on("close", (code) => {
      const out = Buffer.concat(chunks).toString("utf8").trim();
      const capped = out.split("\n").slice(0, 30).join("\n");
      finish(code === 0 && capped ? capped : `[pi-lean scout exit=${code}] ${capped || "No output; use direct rg -n."}`);
    });

    const timer = setTimeout(() => {
      try {
        child.kill("SIGTERM");
      } catch {
        // Ignore.
      }
      finish(`[pi-lean scout timed out after ${timeoutSec}s] Use direct 'rg -n' in main session.`);
    }, timeoutSec * 1000);

    if (options.signal) {
      options.signal.addEventListener(
        "abort",
        () => {
          try {
            child.kill("SIGTERM");
          } catch {
            // Ignore.
          }
          finish("[pi-lean scout aborted]");
        },
        { once: true }
      );
    }
  });
}
