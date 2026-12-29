import { spawn } from "node:child_process";
import fs from "node:fs";
import { sliceCommandOutput } from "./output-slicer.mjs";

const DESTRUCTIVE_PATTERNS = [
  {
    regex: /\bgit\s+reset\s+--hard\b/,
    reason: "Blocked destructive 'git reset --hard'. Use targeted file checkout or stash if explicitly requested.",
  },
  {
    regex: /\bgit\s+clean\s+-[A-Za-z]*f/,
    reason: "Blocked destructive 'git clean -f'. Remove specific untracked files explicitly instead.",
  },
  {
    regex: /\bgit\s+push\s+(?:--force\b|-f\b)(?!-with-lease)/,
    reason: "Blocked 'git push --force'. Never force-push without explicit user confirmation.",
  },
  {
    regex: /(?:^|[;&|]\s*)rm\s+-[A-Za-z]*r[A-Za-z]*f[A-Za-z]*\s+(?:\/(?:\s|$)|~(?:\s|\/|$)|\$HOME(?:\s|\/|$))/,
    reason: "Blocked catastrophic 'rm -rf' targeting root or home directory.",
  },
];

/**
 * 0ms deterministic safety check against catastrophic git/filesystem commands.
 * @param {string} command
 * @returns {string | null}
 */
export function checkDestructiveCommand(command) {
  for (const rule of DESTRUCTIVE_PATTERNS) {
    if (rule.regex.test(command)) {
      return rule.reason;
    }
  }
  return null;
}

function readProcSnapshot() {
  /** @type {Map<number, { pid: number, ppid: number, pgid: number, fd0: string }>} */
  const procs = new Map();
  let entries = [];
  try {
    entries = fs.readdirSync("/proc");
  } catch {
    return procs;
  }
  for (const entry of entries) {
    if (!/^\d+$/.test(entry)) continue;
    const pid = Number(entry);
    try {
      const stat = fs.readFileSync(`/proc/${pid}/stat`, "utf8");
      const closeIdx = stat.lastIndexOf(")");
      if (closeIdx < 0) continue;
      const fields = stat.slice(closeIdx + 2).split(" ");
      const ppid = Number(fields[1]);
      const pgid = Number(fields[2]);
      let fd0 = "";
      try {
        fd0 = fs.readlinkSync(`/proc/${pid}/fd/0`);
      } catch {
        fd0 = "";
      }
      procs.set(pid, { pid, ppid, pgid, fd0 });
    } catch {
      // Process exited during scan.
    }
  }
  return procs;
}

/**
 * Kills only the foreground subtree of `bashPid`, leaving asynchronous background jobs
 * (`cmd &`, `nohup cmd &`, `setsid cmd &`) alive.
 *
 * POSIX guarantees non-interactive shells without job control redirect `fd/0` of asynchronous
 * commands (`&`) to `/dev/null`, while foreground children inherit `bash`'s live stdin pipe.
 *
 * @param {number} bashPid
 */
export async function terminateForegroundOnly(bashPid) {
  const procs = readProcSnapshot();
  const bashInfo = procs.get(bashPid);
  const bashFd0 = bashInfo?.fd0 ?? "";
  const bashPgid = bashInfo?.pgid ?? bashPid;

  /** @type {Map<number, number[]>} */
  const childrenMap = new Map();
  for (const info of procs.values()) {
    const list = childrenMap.get(info.ppid) ?? [];
    list.push(info.pid);
    childrenMap.set(info.ppid, list);
  }

  const protectedRoots = new Set();
  for (const childPid of childrenMap.get(bashPid) ?? []) {
    const info = procs.get(childPid);
    if (!info) continue;
    const isAsyncNullStdin = info.fd0 === "/dev/null" && bashFd0 !== "/dev/null";
    const isDetachedGroup = info.pgid !== bashPgid;
    if (isAsyncNullStdin || isDetachedGroup) {
      protectedRoots.add(childPid);
    }
  }

  /** @type {number[]} */
  const toKill = [];
  const queue = [bashPid];
  while (queue.length > 0) {
    const cur = queue.shift();
    if (cur === undefined || protectedRoots.has(cur)) continue;
    toKill.push(cur);
    for (const next of childrenMap.get(cur) ?? []) {
      if (!protectedRoots.has(next)) {
        queue.push(next);
      }
    }
  }

  // Terminate deepest foreground children first, then bash itself.
  for (const pid of [...toKill].reverse()) {
    try {
      process.kill(pid, "SIGTERM");
    } catch {
      // Already exited.
    }
  }

  await new Promise((resolve) => setTimeout(resolve, 250));

  for (const pid of [...toKill].reverse()) {
    try {
      process.kill(pid, "SIGKILL");
    } catch {
      // Already exited.
    }
  }
}

const TEST_VERIFY_CMD_RE =
  /\b(?:pytest|py\.test|unittest|cargo\s+(?:test|check|clippy)|go\s+(?:test|vet|build)|npm\s+test|pnpm\s+test|yarn\s+test|vitest|jest|node\s+--test|ruff\s+check|mypy|tsc\b|live-test-exec|tbench-exec)\b/;

/**
 * Returns true when `command` is a test/lint/typecheck runner eligible for Pass-Quiet exit=0 compression.
 * @param {string} command
 */
export function isTestOrVerifyCommand(command) {
  return typeof command === "string" && TEST_VERIFY_CMD_RE.test(command);
}

/**
 * Executes a shell command with Oppi foreground-only timeout, non-blocking daemon pipe drain,
 * Pass-Quiet exit=0 test log compression, and deterministic 1/3 head + 2/3 tail output slicing.
 *
 * @param {string} command
 * @param {{
 *   cwd?: string,
 *   timeoutSec?: number,
 *   signal?: AbortSignal,
 *   maxLines?: number,
 *   maxBytes?: number,
 *   headRatio?: number,
 *   logDir?: string,
 *   enablePassQuietTestSlice?: boolean
 * }} [options]
 */
export async function runLeanBash(command, options = {}) {
  const blockedReason = checkDestructiveCommand(command);
  if (blockedReason) {
    return {
      exitCode: 126,
      timedOut: false,
      aborted: false,
      blocked: true,
      output: `[pi-lean safety guard] ${blockedReason}`,
      truncated: false,
      logPath: null,
    };
  }

  const cwd = options.cwd ?? process.cwd();
  const timeoutSec = options.timeoutSec ?? 120;

  return new Promise((resolve) => {
    const child = spawn("bash", ["-c", command], {
      cwd,
      stdio: ["pipe", "pipe", "pipe"],
      env: { ...process.env },
    });
    // Close write end immediately so commands reading stdin receive instant EOF (preventing
    // 120-300s hangs) while fd/0 remains a pipe/socket (not /dev/null) so terminateForegroundOnly
    // still distinguishes foreground children from POSIX background ('&') daemons.
    child.stdin.on("error", () => {});
    child.stdin.end();

    /** @type {Buffer[]} */
    const chunks = [];
    let settled = false;
    let timedOut = false;
    let aborted = false;
    let drainTimer = null;

    const onData = (buf) => {
      chunks.push(Buffer.isBuffer(buf) ? buf : Buffer.from(String(buf)));
    };
    child.stdout.on("data", onData);
    child.stderr.on("data", onData);

    const SIGNAL_EXIT_CODES = {
      SIGINT: 130,
      SIGKILL: 137,
      SIGSEGV: 139,
      SIGTERM: 143,
    };

    const resolveExitCode = (code, sig) => {
      if (timedOut) return 124;
      if (aborted) return 130;
      if (typeof code === "number") return code;
      if (sig && Object.prototype.hasOwnProperty.call(SIGNAL_EXIT_CODES, sig)) {
        return SIGNAL_EXIT_CODES[sig];
      }
      return 1;
    };

    const finalize = (code, sig) => {
      if (settled) return;
      settled = true;
      const finalExitCode = resolveExitCode(code, sig);
      clearTimeout(timeoutTimer);
      if (drainTimer) clearTimeout(drainTimer);
      if (options.signal) {
        options.signal.removeEventListener("abort", onAbort);
      }
      try {
        child.stdin.destroy();
        child.stdout.destroy();
        child.stderr.destroy();
      } catch {
        // Ignore stream cleanup errors.
      }

      const rawText = Buffer.concat(chunks).toString("utf8");
      const passQuietTailLines =
        options.enablePassQuietTestSlice !== false &&
        finalExitCode === 0 &&
        !timedOut &&
        !aborted &&
        isTestOrVerifyCommand(command)
          ? 20
          : null;
      const sliced = sliceCommandOutput(rawText, {
        maxLines: options.maxLines,
        maxBytes: options.maxBytes,
        headRatio: options.headRatio,
        logDir: options.logDir,
        passQuietTailLines,
      });

      let prefix = "";
      if (timedOut) {
        prefix = `[pi-lean timeout] Foreground command exceeded ${timeoutSec}s and was terminated (background '&' services were preserved).\n`;
      } else if (aborted) {
        prefix = "[pi-lean aborted] Foreground command was cancelled by signal.\n";
      }

      resolve({
        exitCode: finalExitCode,
        timedOut,
        aborted,
        blocked: false,
        output: `${prefix}${sliced.text}`.trimEnd(),
        truncated: sliced.truncated,
        logPath: sliced.logPath,
      });
    };

    const timeoutTimer = setTimeout(async () => {
      if (settled || !child.pid) return;
      timedOut = true;
      await terminateForegroundOnly(child.pid);
      finalize(124, "SIGTERM");
    }, timeoutSec * 1000);
    timeoutTimer.unref?.();

    const onAbort = async () => {
      if (settled || !child.pid) return;
      aborted = true;
      await terminateForegroundOnly(child.pid);
      finalize(130, "SIGINT");
    };

    if (options.signal) {
      if (options.signal.aborted) {
        void onAbort();
        return;
      }
      options.signal.addEventListener("abort", onAbort, { once: true });
    }

    child.on("error", (err) => {
      chunks.push(Buffer.from(`Failed to spawn bash: ${err.message}\n`));
      finalize(1, null);
    });

    // Fast path: normal commands close stdio immediately -> resolve in 0ms on `close`.
    // Daemon fallback: if `bash` exits while a background `'&'` child still holds stdio open,
    // `drainTimer` resolves after 80ms instead of hanging for 300s waiting on pipe EOF.
    child.on("exit", (code, sig) => {
      if (settled || timedOut || aborted) return;
      drainTimer = setTimeout(() => finalize(code, sig), 80);
      drainTimer.unref?.();
    });

    child.on("close", (code, sig) => {
      if (settled || timedOut || aborted) return;
      finalize(code, sig);
    });
  });
}
