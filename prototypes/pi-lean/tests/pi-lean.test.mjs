import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { checkDestructiveCommand, runLeanBash } from "../src/bash-runner.mjs";
import { CacheMeter } from "../src/cache-meter.mjs";
import { loadConfig, validateConfig } from "../src/config.mjs";
import registerPiLeanExtension, { stripAutoInjectedSkills } from "../src/extension.mjs";
import { checkFatalSyntax } from "../src/fatal-lint.mjs";
import { computeLineHash, executeLeanEdit, executeLeanRead, executeLeanWrite } from "../src/file-tools.mjs";
import { normalizeTerminalNoise, sliceCommandOutput } from "../src/output-slicer.mjs";
import { clearRepoMapCache } from "../src/repo-map.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const POST_RUN_GATE = path.resolve(__dirname, "../bin/post-run-gate.py");

function makeTempDir(prefix) {
  return fs.mkdtempSync(path.join(os.tmpdir(), `pi-lean-${prefix}-`));
}

function isPidAlive(pid) {
  try {
    process.kill(pid, 0);
    const stat = fs.readFileSync(`/proc/${pid}/stat`, "utf8");
    const state = stat.slice(stat.lastIndexOf(")") + 2).split(" ")[0];
    return state !== "Z";
  } catch {
    return false;
  }
}

test("strict config validator enforces v1 keys and rejects dropped stuck-detector keys", () => {
  const cfg = loadConfig();
  assert.equal(cfg.bashTimeoutSec, 300);
  assert.equal(cfg.enableFatalSyntaxCheck, true);
  assert.equal(cfg.stripAutoSkillsFromPrompt, true);
  assert.equal(cfg.enableOptionalScoutTool, false);

  assert.throws(
    () => validateConfig({ enableStuckDetector: true }),
    /Unknown config key\(s\) forbidden/
  );
  assert.throws(
    () => validateConfig({ headRatio: 1.5 }),
    /Invalid config 'headRatio'/
  );
});

test("stripAutoInjectedSkills removes +2.5k <available_skills> prompt tax cleanly", () => {
  const rawPrompt = [
    "You are Pi coding assistant.",
    "",
    "The following skills provide specialized instructions for specific tasks.",
    "Use the read tool to load a skill's file when the task matches its description.",
    "Resolve relative paths against the skill's directory (parent of SKILL.md). Use absolute paths in tool calls.",
    "",
    "<available_skills>",
    "  <skill><name>tutor</name><description>Study tutor</description><location>/x/SKILL.md</location></skill>",
    "</available_skills>",
    "",
    "Project context follows.",
  ].join("\n");

  const stripped = stripAutoInjectedSkills(rawPrompt);
  assert.doesNotMatch(stripped, /<available_skills>/);
  assert.doesNotMatch(stripped, /The following skills provide specialized instructions/);
  assert.match(stripped, /You are Pi coding assistant\./);
  assert.match(stripped, /Project context follows\./);
});

test("output slicer collapses \\r progress noise and keeps 1/3 head + 2/3 tail with log path", () => {
  const noisy = "Downloading 10%\rDownloading 55%\rDownloading 100%\r\nDone!\r\n";
  assert.equal(normalizeTerminalNoise(noisy), "Downloading 100%\nDone!\n");

  const logDir = makeTempDir("logs");
  try {
    const rawLines = Array.from({ length: 120 }, (_, idx) => `line-${idx + 1}: payload`);
    const res = sliceCommandOutput(rawLines.join("\n"), {
      maxLines: 30,
      maxBytes: 16384,
      headRatio: 1 / 3,
      logDir,
    });

    assert.equal(res.truncated, true);
    assert.ok(res.logPath && fs.existsSync(res.logPath));
    assert.match(res.text, /^line-1: payload/m);
    assert.match(res.text, /^line-10: payload/m);
    assert.doesNotMatch(res.text, /^line-50: payload/m);
    assert.match(res.text, /^line-101: payload/m);
    assert.match(res.text, /^line-120: payload/m);
    assert.match(res.text, /kept 1\/3 head \+ 2\/3 tail/);
    assert.match(res.text, /sed -n/);
  } finally {
    fs.rmSync(logDir, { recursive: true, force: true });
  }
});

test("bash runner blocks destructive commands in 0ms and keeps '&' background daemons alive across foreground timeout", async () => {
  assert.match(checkDestructiveCommand("git reset --hard HEAD~1") ?? "", /Blocked destructive/);
  const blocked = await runLeanBash("git clean -fdx");
  assert.equal(blocked.blocked, true);
  assert.equal(blocked.exitCode, 126);

  const tmp = makeTempDir("proc");
  const bgPidFile = path.join(tmp, "bg.pid");
  const fgPidFile = path.join(tmp, "fg.pid");
  let bgPid = 0;

  try {
    const t0 = Date.now();
    const fast = await runLeanBash("sleep 2 & echo daemon-started", { cwd: tmp, timeoutSec: 5 });
    assert.equal(fast.exitCode, 0);
    assert.match(fast.output, /daemon-started/);
    assert.ok(Date.now() - t0 < 1500, "background job without redirect must not block bash completion");

    const res = await runLeanBash(
      `sleep 15 & echo $! > "${bgPidFile}"; bash -c 'echo $$ > "${fgPidFile}"; exec sleep 15'`,
      { cwd: tmp, timeoutSec: 1 }
    );

    assert.equal(res.timedOut, true);
    assert.equal(res.exitCode, 124);
    bgPid = Number(fs.readFileSync(bgPidFile, "utf8").trim());
    const fgPid = Number(fs.readFileSync(fgPidFile, "utf8").trim());

    assert.ok(bgPid > 0 && fgPid > 0);
    assert.equal(isPidAlive(fgPid), false, "foreground hanging process must be terminated on timeout");
    assert.equal(isPidAlive(bgPid), true, "background '&' service must survive foreground timeout");
  } finally {
    if (bgPid > 0) {
      try {
        process.kill(bgPid, "SIGKILL");
      } catch {
        // Ignore cleanup errors.
      }
    }
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("file tools protect .env*/.git/node_modules, emit 0-byte-when-clean fatal syntax checks, and support Hashline", () => {
  const tmp = makeTempDir("files");
  try {
    // 1. Protected paths blocked; .env.example permitted.
    assert.throws(
      () => executeLeanWrite({ path: ".env", content: "SECRET=1" }, { cwd: tmp }),
      /Blocked write to protected secret file/
    );
    assert.throws(
      () => executeLeanWrite({ path: ".git/config", content: "x" }, { cwd: tmp }),
      /Blocked write to protected git metadata/
    );
    const envEx = executeLeanWrite({ path: ".env.example", content: "API_KEY=\n" }, { cwd: tmp });
    assert.match(envEx, /Wrote \.env\.example/);

    // 2. Clean Python write -> 0 bytes of [fatal-syntax] noise.
    const cleanWrite = executeLeanWrite(
      {
        file_path: "src/math.py",
        content: ["def add(a, b):", "    return a - b", "", "def mul(a, b):", "    return a * b"].join("\n"),
      },
      { cwd: tmp }
    );
    assert.doesNotMatch(cleanWrite, /\[fatal-syntax\]/);

    // 3. Broken Python edit (syntax error) -> appends [fatal-syntax] immediately.
    const brokenEdit = executeLeanEdit(
      {
        file_path: "src/math.py",
        old_string: "    return a - b",
        new_string: "    return (a + b",
      },
      { cwd: tmp }
    );
    assert.match(brokenEdit, /\[fatal-syntax\]/);

    // 4. Fix syntax via Hashline anchor -> [fatal-syntax] disappears again.
    const hashRead = executeLeanRead({ path: "src/math.py", hashline: true }, { cwd: tmp });
    const badHash = computeLineHash("    return (a + b");
    assert.match(hashRead, new RegExp(`2:${badHash}\\|`));

    const fixedEdit = executeLeanEdit(
      {
        path: "src/math.py",
        startAnchor: `2:${badHash}`,
        endAnchor: null,
        oldText: null,
        newText: "    return a + b",
        edits: null,
      },
      { cwd: tmp }
    );
    assert.doesNotMatch(fixedEdit, /\[fatal-syntax\]/);

    // 4b. Strict-mode `edits` batch array with null single-edit fields works seamlessly.
    const batchEdit = executeLeanEdit(
      {
        path: "src/math.py",
        oldText: null,
        newText: null,
        startAnchor: null,
        endAnchor: null,
        edits: [
          { oldText: "def add(a, b):", newText: "def add(a: int, b: int) -> int:" },
          { oldText: "def mul(a, b):", newText: "def mul(a: int, b: int) -> int:" },
        ],
      },
      { cwd: tmp }
    );
    assert.match(batchEdit, /def add\(a: int, b: int\) -> int:/);

    // 5. Bash & JS fatal syntax check coverage.
    const badJs = path.join(tmp, "bad.mjs");
    fs.writeFileSync(badJs, "export const x = (\n", "utf8");
    assert.match(checkFatalSyntax(badJs), /\[fatal-syntax\]/);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("extension strips auto-skills, freezes KV-Cache prompt, and updates cache + verify footer badges without extra turns", async () => {
  clearRepoMapCache();
  const tmp = makeTempDir("ext");
  try {
    fs.writeFileSync(path.join(tmp, "package.json"), "{}\n", "utf8");
    fs.mkdirSync(path.join(tmp, "src"), { recursive: true });
    fs.writeFileSync(path.join(tmp, "src/app.mjs"), "export const ok = 1;\n", "utf8");

    const tools = new Map();
    const hooks = new Map();
    const statuses = new Map();
    const mockPi = {
      registerTool(def) {
        tools.set(def.name, def);
      },
      registerCommand() {},
      on(event, handler) {
        hooks.set(event, handler);
      },
    };

    registerPiLeanExtension(mockPi);
    assert.deepEqual([...tools.keys()].sort(), ["bash", "edit", "read", "write"]);

    const mockCtx = {
      cwd: tmp,
      ui: {
        setStatus(key, val) {
          statuses.set(key, val);
        },
      },
      sessionManager: {
        getBranch() {
          return [];
        },
      },
    };

    await hooks.get("session_start")({}, mockCtx);
    assert.equal(statuses.get("pi-lean-cache"), "cache --");
    assert.equal(statuses.get("pi-lean-verify"), undefined);

    const promptWithSkills = "Base Prompt\n\n<available_skills>\n<skill><name>tutor</name></skill>\n</available_skills>";
    const turn1 = await hooks.get("before_agent_start")({ systemPrompt: promptWithSkills }, mockCtx);
    fs.writeFileSync(path.join(tmp, "src/new.mjs"), "export const y = 2;\n", "utf8");
    const turn2 = await hooks.get("before_agent_start")({ systemPrompt: promptWithSkills }, mockCtx);

    assert.equal(turn1.systemPrompt, turn2.systemPrompt);
    assert.doesNotMatch(turn1.systemPrompt, /<available_skills>/);
    assert.match(turn1.systemPrompt, /<pi_lean_rules>/);

    // Markdown write does NOT trigger verify: pending
    await tools.get("write").execute("id-md", { path: "NOTES.md", content: "# hi\n" }, undefined, undefined, mockCtx);
    assert.equal(statuses.get("pi-lean-verify"), undefined);

    // Code edit triggers verify: pending (1 edit) -> passing bash flips to verify: ok
    await tools.get("edit").execute(
      "id-ed",
      { path: "src/app.mjs", oldText: "export const ok = 1;", newText: "export const ok = 2;" },
      undefined,
      undefined,
      mockCtx
    );
    assert.equal(statuses.get("pi-lean-verify"), "verify: pending (1 edit)");

    await tools.get("bash").execute("id-sh", { command: "node --check src/app.mjs" }, undefined, undefined, mockCtx);
    assert.equal(statuses.get("pi-lean-verify"), "verify: ok");

    // CacheMeter live badge check (93.53%)
    const meter = new CacheMeter();
    meter.recordUsage({ input: 14520, output: 1100, cacheRead: 210048, cacheWrite: 0 });
    assert.equal(meter.formatBadge(), "cache 93.5% (t1)");
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("post-run-gate.py detects clean pass, syntax errors, and untracked build litter ($0, no static Gate 3)", () => {
  const repo = makeTempDir("gate");
  try {
    execFileSync("git", ["init", "-q"], { cwd: repo });
    execFileSync("git", ["config", "user.email", "test@example.com"], { cwd: repo });
    execFileSync("git", ["config", "user.name", "Test"], { cwd: repo });
    const pyFile = path.join(repo, "app.py");
    fs.writeFileSync(pyFile, "def run():\n    return 1\n", "utf8");
    execFileSync("git", ["add", "app.py"], { cwd: repo });
    execFileSync("git", ["commit", "-q", "-m", "init"], { cwd: repo });

    fs.writeFileSync(pyFile, "def run():\n    return 2\n", "utf8");
    const passOut = JSON.parse(execFileSync("python3", [POST_RUN_GATE, repo], { encoding: "utf8" }));
    assert.equal(passOut.verdict, "PASS");
    assert.equal("gate3Recommended" in passOut, false);

    fs.writeFileSync(path.join(repo, "leftover.o"), "litter", "utf8");
    let raw = "";
    try {
      raw = execFileSync("python3", [POST_RUN_GATE, repo, "--retried-once"], { encoding: "utf8" });
    } catch (err) {
      raw = err.stdout;
    }
    const escOut = JSON.parse(raw);
    assert.equal(escOut.verdict, "ESCALATE_SOLO");
  } finally {
    fs.rmSync(repo, { recursive: true, force: true });
  }
});
