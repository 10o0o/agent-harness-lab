import crypto from "node:crypto";
import { spawn } from "node:child_process";
import { checkDestructiveCommand, isTestOrVerifyCommand, terminateForegroundOnly } from "./bash-runner.mjs";
import { sliceCommandOutput } from "./output-slicer.mjs";

/**
 * Zero-dependency persistent `bash` session preserving working directory (`cd`),
 * exported environment variables, virtualenvs, and shell state across tool calls.
 * Uses per-command cryptographic sentinel framing for 0ms deterministic completion detection
 * and `unref()` idle sockets so headless `pi --mode json` exits immediately.
 */
export class PersistentBashSession {
  /**
   * @param {{ cwd?: string }} [options]
   */
  constructor(options = {}) {
    this.initialCwd = options.cwd ?? process.cwd();
    /** @type {import("node:child_process").ChildProcessWithoutNullStreams | null} */
    this.child = null;
    /** @type {Promise<void>} */
    this.queue = Promise.resolve();
    this._onExitBound = () => this.close();
    process.once("exit", this._onExitBound);
  }

  _ensureSpawned() {
    if (this.child && this.child.exitCode === null && !this.child.killed) {
      return this.child;
    }
    const child = spawn("bash", ["--norc", "--noprofile"], {
      cwd: this.initialCwd,
      stdio: ["pipe", "pipe", "pipe"],
      env: { ...process.env, PS1: "", PS2: "" },
    });
    child.unref?.();
    child.stdin.unref?.();
    child.stdout.unref?.();
    child.stderr.unref?.();
    this.child = child;
    return child;
  }

  close() {
    process.removeListener("exit", this._onExitBound);
    const child = this.child;
    this.child = null;
    if (!child) return;
    try {
      child.stdin.end();
    } catch {
      // Ignore.
    }
    try {
      child.kill("SIGKILL");
    } catch {
      // Ignore.
    }
  }

  /**
   * Executes one command sequentially inside the persistent shell session.
   *
   * @param {string} command
   * @param {{
   *   timeoutSec?: number,
   *   signal?: AbortSignal,
   *   maxLines?: number,
   *   maxBytes?: number,
   *   headRatio?: number,
   *   logDir?: string,
   *   enablePassQuietTestSlice?: boolean
   * }} [options]
   */
  run(command, options = {}) {
    const blockedReason = checkDestructiveCommand(command);
    if (blockedReason) {
      return Promise.resolve({
        exitCode: 126,
        timedOut: false,
        aborted: false,
        blocked: true,
        output: `[pi-lean safety guard] ${blockedReason}`,
        truncated: false,
        logPath: null,
      });
    }

    const next = this.queue.then(() => this._executeSingle(command, options));
    this.queue = next.then(
      () => undefined,
      () => undefined
    );
    return next;
  }

  _executeSingle(command, options) {
    const timeoutSec = options.timeoutSec ?? 300;
    const child = this._ensureSpawned();
    const token = crypto.randomBytes(8).toString("hex");
    const sentinelPrefix = `__PI_LEAN_DONE_${token}__:`;
    const sentinelRe = new RegExp(`(?:^|\\n)${sentinelPrefix}(\\d+)\\r?\\n?`);

    return new Promise((resolve) => {
      let stdoutBuf = "";
      let stderrBuf = "";
      let settled = false;
      let timedOut = false;
      let aborted = false;

      const setActiveRef = (active) => {
        const fn = active ? "ref" : "unref";
        child[fn]?.();
        child.stdin?.[fn]?.();
        child.stdout?.[fn]?.();
        child.stderr?.[fn]?.();
      };

      const cleanupListeners = () => {
        clearTimeout(timer);
        child.stdout.off("data", onStdout);
        child.stderr.off("data", onStderr);
        child.off("exit", onChildExit);
        if (options.signal) {
          options.signal.removeEventListener("abort", onAbort);
        }
        setActiveRef(false);
      };

      const finish = (exitCode, rawText) => {
        if (settled) return;
        settled = true;
        cleanupListeners();

        const passQuietTailLines =
          options.enablePassQuietTestSlice !== false &&
          exitCode === 0 &&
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
          prefix = `[pi-lean timeout] Persistent shell command exceeded ${timeoutSec}s and the shell was reset.\n`;
        } else if (aborted) {
          prefix = "[pi-lean aborted] Persistent shell command was cancelled by signal.\n";
        }
        resolve({
          exitCode,
          timedOut,
          aborted,
          blocked: false,
          output: `${prefix}${sliced.text}`.trimEnd(),
          truncated: sliced.truncated,
          logPath: sliced.logPath,
        });
      };

      const onStdout = (chunk) => {
        stdoutBuf += chunk.toString("utf8");
        const m = stdoutBuf.match(sentinelRe);
        if (m && m.index !== undefined) {
          const exitCode = Number(m[1]);
          const cleanOut = stdoutBuf.slice(0, m.index);
          const combined = stderrBuf ? `${cleanOut}${cleanOut && !cleanOut.endsWith("\n") ? "\n" : ""}${stderrBuf}` : cleanOut;
          finish(exitCode, combined);
        }
      };

      const onStderr = (chunk) => {
        stderrBuf += chunk.toString("utf8");
      };

      const onChildExit = (code) => {
        this.child = null;
        const combined = stderrBuf ? `${stdoutBuf}\n${stderrBuf}` : stdoutBuf;
        finish(typeof code === "number" ? code : 1, combined);
      };

      const terminateAndReset = async (isTimeout) => {
        if (settled) return;
        if (isTimeout) timedOut = true;
        else aborted = true;
        // Detach exit handler first so SIGKILL does not race finish(124/130) with exitCode=1.
        child.off("exit", onChildExit);
        const pid = child.pid;
        this.child = null;
        if (pid) {
          await terminateForegroundOnly(pid);
        }
        try {
          child.kill("SIGKILL");
        } catch {
          // Ignore.
        }
        const combined = stderrBuf ? `${stdoutBuf}\n${stderrBuf}` : stdoutBuf;
        finish(isTimeout ? 124 : 130, combined);
      };

      const onAbort = () => {
        void terminateAndReset(false);
      };

      const timer = setTimeout(() => {
        void terminateAndReset(true);
      }, timeoutSec * 1000);
      timer.unref?.();

      if (options.signal) {
        if (options.signal.aborted) {
          void terminateAndReset(false);
          return;
        }
        options.signal.addEventListener("abort", onAbort, { once: true });
      }

      setActiveRef(true);
      child.stdout.on("data", onStdout);
      child.stderr.on("data", onStderr);
      child.on("exit", onChildExit);

      // Run user command directly in the current shell scope (preserving cd/exports),
      // then immediately capture $? and emit the sentinel line.
      const payload = `${command}\n__pi_lean_ec=$?\nprintf '\\n${sentinelPrefix}%d\\n' "$__pi_lean_ec"\n`;
      try {
        child.stdin.write(payload);
      } catch (err) {
        this.child = null;
        finish(1, `Failed to write to persistent shell: ${err instanceof Error ? err.message : String(err)}`);
      }
    });
  }
}
