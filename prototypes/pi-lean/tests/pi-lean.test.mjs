import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { executeApplyPatch } from "../src/apply-patch.mjs";
import { checkDestructiveCommand, isTestOrVerifyCommand, runLeanBash } from "../src/bash-runner.mjs";
import { CacheMeter } from "../src/cache-meter.mjs";
import { loadConfig, validateConfig } from "../src/config.mjs";
import registerPiLeanExtension, { isCodexPatchModel, stripAutoInjectedSkills } from "../src/extension.mjs";
import { checkFatalSyntax } from "../src/fatal-lint.mjs";
import {
  computeLineHash,
  executeLeanEdit,
  executeLeanRead,
  executeLeanReadContent,
  executeLeanWrite,
} from "../src/file-tools.mjs";
import { normalizeTerminalNoise, sliceCommandOutput } from "../src/output-slicer.mjs";
import { PersistentBashSession } from "../src/persistent-bash.mjs";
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
  assert.equal(cfg.bashTimeoutSec, 120);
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

test("lean read/edit v1.2: blocks .env* reads, caps minified/binary/image payloads, emits large-file symbol outline, and rescues failed edits with Hashline", async () => {
  const tmp = makeTempDir("read-v12");
  try {
    // 1. Secret read protection (.env & .env.local blocked; .env.example allowed).
    fs.writeFileSync(path.join(tmp, ".env"), "OPENAI_API_KEY=sk-live-secret\n", "utf8");
    fs.writeFileSync(path.join(tmp, ".env.production"), "DB_PASS=topsecret\n", "utf8");
    fs.writeFileSync(path.join(tmp, ".env.example"), "OPENAI_API_KEY=\n", "utf8");

    assert.throws(
      () => executeLeanRead({ path: ".env" }, { cwd: tmp }),
      /Blocked read of protected secret file/
    );
    assert.throws(
      () => executeLeanRead({ path: ".env.production" }, { cwd: tmp }),
      /Blocked read of protected secret file/
    );
    assert.match(executeLeanRead({ path: ".env.example" }, { cwd: tmp }), /OPENAI_API_KEY=/);

    // 2. Single-line minified bomb (>50KB on line 1) & multi-line byte cap & binary NUL guard.
    const giantLine = `window.__DATA__=${"x".repeat(80_000)};`;
    fs.writeFileSync(path.join(tmp, "bundle.min.js"), giantLine, "utf8");
    const minOut = executeLeanRead({ path: "bundle.min.js" }, { cwd: tmp });
    assert.ok(Buffer.byteLength(minOut, "utf8") < 4096, "minified 1-line bomb must never dump 80KB into context");
    assert.match(minOut, /exceeds .* byte cap/i);

    // Multi-line 50KB byte cap stops cleanly before 300 lines when lines are wide (~1KB each).
    const wideMulti = Array.from({ length: 120 }, (_, idx) => `const row_${idx + 1} = "${"a".repeat(1000)}";`).join("\n");
    fs.writeFileSync(path.join(tmp, "wide.ts"), wideMulti, "utf8");
    const wideOut = executeLeanRead({ path: "wide.ts" }, { cwd: tmp });
    assert.match(wideOut, /byte cap reached/);
    assert.ok(Buffer.byteLength(wideOut, "utf8") < 60_000);

    const binBuf = Buffer.from([0x7f, 0x45, 0x4c, 0x46, 0x00, 0x01, 0x02, 0x00, 0xff]);
    fs.writeFileSync(path.join(tmp, "libnative.so"), binBuf);
    const binOut = executeLeanRead({ path: "libnative.so" }, { cwd: tmp });
    assert.match(binOut, /Binary file .* omitted/i);

    // Valid 1x1 transparent PNG -> executeLeanReadContent returns structured image block.
    const png1x1 = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
      "base64"
    );
    fs.writeFileSync(path.join(tmp, "ui.png"), png1x1);
    const imgRes = await executeLeanReadContent({ path: "ui.png" }, { cwd: tmp });
    assert.equal(imgRes.content.length, 2);
    assert.equal(imgRes.content[0].type, "text");
    assert.match(imgRes.content[0].text, /ui\.png/);
    assert.equal(imgRes.content[1].type, "image");
    assert.equal(imgRes.content[1].mimeType, "image/png");
    assert.ok(imgRes.content[1].data.length > 20);

    // 3. Large file (>300 lines) gets a structural symbol outline of truncated remainder; small file gets 0 outline tax.
    const smallPy = ["def alpha():", "    return 1", "", "def beta():", "    return 2"].join("\n");
    fs.writeFileSync(path.join(tmp, "small.py"), smallPy, "utf8");
    const smallRead = executeLeanRead({ path: "small.py" }, { cwd: tmp });
    assert.doesNotMatch(smallRead, /Outline of lines/);

    const largeLines = [];
    for (let i = 1; i <= 420; i += 1) {
      if (i === 10) largeLines.push("def early_helper(x):");
      else if (i === 342) largeLines.push("async def refresh_access_token(client, refresh_tok):");
      else if (i === 388) largeLines.push("class OAuthSessionStore:");
      else if (i === 395) largeLines.push("    def revoke_session(self, sid: str) -> bool:");
      else largeLines.push(`    # filler line ${i}`);
    }
    fs.writeFileSync(path.join(tmp, "big_auth.py"), largeLines.join("\n"), "utf8");
    const bigRead = executeLeanRead({ path: "big_auth.py" }, { cwd: tmp });
    assert.match(bigRead, /Outline of remaining lines 301-420:/);
    assert.match(bigRead, /L342: async def refresh_access_token/);
    assert.match(bigRead, /L388: class OAuthSessionStore/);
    assert.match(bigRead, /L395:   def revoke_session/);

    // Rust & TypeScript large-file structural outline support.
    const bigRs = Array.from({ length: 350 }, (_, idx) => {
      const ln = idx + 1;
      if (ln === 315) return "pub struct HarnessKernel {";
      if (ln === 330) return "pub async fn run_turn(prompt: &str) -> Result<(), Error> {";
      return `// line ${ln}`;
    }).join("\n");
    fs.writeFileSync(path.join(tmp, "kernel.rs"), bigRs, "utf8");
    const rsRead = executeLeanRead({ path: "kernel.rs" }, { cwd: tmp });
    assert.match(rsRead, /L315: pub struct HarnessKernel/);
    assert.match(rsRead, /L330: pub async fn run_turn/);

    const bigSh = Array.from({ length: 340 }, (_, idx) => {
      const ln = idx + 1;
      if (ln === 312) return "stage0_local_commit() {";
      if (ln === 328) return "function fallback_cloud_runner {";
      return `# sh line ${ln}`;
    }).join("\n");
    fs.writeFileSync(path.join(tmp, "ralph.sh"), bigSh, "utf8");
    const shRead = executeLeanRead({ path: "ralph.sh" }, { cwd: tmp });
    assert.match(shRead, /L312: stage0_local_commit\(\)/);
    assert.match(shRead, /L328: function fallback_cloud_runner/);

    // 4. Zero-tax Hashline rescue on failed `oldText` edit (wrong indentation -> returns Hashline anchors -> 1-shot anchor fix!).
    const authPy = [
      "def verify_token(raw: str) -> bool:",
      "    cleaned = raw.strip()",
      "    if not cleaned:",
      "        return False",
      "    return len(cleaned) > 10",
    ].join("\n");
    fs.writeFileSync(path.join(tmp, "verify.py"), authPy, "utf8");

    let errText = "";
    try {
      executeLeanEdit(
        {
          path: "verify.py",
          // Wrong 2-space indentation instead of 4-space indentation
          oldText: "  cleaned = raw.strip()\n  if not cleaned:\n    return False",
          newText: "    cleaned = raw.strip()\n    if len(cleaned) < 4:\n        return False",
        },
        { cwd: tmp }
      );
    } catch (err) {
      errText = String(err.message || err);
    }
    const line2Hash = computeLineHash("    cleaned = raw.strip()");
    const line4Hash = computeLineHash("        return False");
    assert.match(errText, /Closest region with Hashline anchors/);
    assert.match(errText, new RegExp(`2:${line2Hash}\\|    cleaned = raw\\.strip\\(\\)`));
    assert.match(errText, new RegExp(`4:${line4Hash}\\|        return False`));

    // Immediately recover in 1 turn using the rescued Hashline anchors without calling `read`!
    const rescued = executeLeanEdit(
      {
        path: "verify.py",
        startAnchor: `2:${line2Hash}`,
        endAnchor: `4:${line4Hash}`,
        newText: "    cleaned = raw.strip()\n    if len(cleaned) < 4:\n        return False",
      },
      { cwd: tmp }
    );
    assert.match(rescued, /if len\(cleaned\) < 4:/);
    assert.doesNotMatch(rescued, /\[fatal-syntax\]/);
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
    assert.deepEqual([...tools.keys()].sort(), ["apply_patch", "bash", "edit", "read", "write"]);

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

test("pi-lean v1.3: Pass-Quiet test slice, tab Read format, Codex apply_patch swap, and duplicate Read guard", async () => {
  const tmp = makeTempDir("v13");
  try {
    // 1. Pass-Quiet exit=0 test log compression vs exit=1 full preservation vs non-test exit=0 preservation.
    assert.equal(isTestOrVerifyCommand("pytest -q tests/"), true);
    assert.equal(isTestOrVerifyCommand("git status -s"), false);

    const passLog = Array.from({ length: 60 }, (_, i) => `test_case_${i + 1} PASSED`).concat(["60 passed in 0.42s"]).join("\n");
    const passRes = await runLeanBash(`python3 -c 'print(${JSON.stringify(passLog)})' && true # pytest`, {
      cwd: tmp,
      enablePassQuietTestSlice: true,
    });
    assert.equal(passRes.exitCode, 0);
    assert.equal(passRes.truncated, true);
    assert.match(passRes.output, /pass-quiet: exit=0 test output compressed/);
    assert.match(passRes.output, /60 passed in 0\.42s/);
    assert.doesNotMatch(passRes.output, /test_case_1 PASSED/);

    const failRes = await runLeanBash(`python3 -c 'print(${JSON.stringify(passLog)})'; exit 1 # pytest`, {
      cwd: tmp,
      enablePassQuietTestSlice: true,
    });
    assert.equal(failRes.exitCode, 1);
    assert.equal(failRes.truncated, false);
    assert.match(failRes.output, /test_case_1 PASSED/);

    // 2. Compact tab Read format (`1\tcode`) instead of padded `   1 | code`.
    fs.writeFileSync(path.join(tmp, "sample.py"), "def hi():\n    return 1\n", "utf8");
    const tabRead = executeLeanRead({ path: "sample.py" }, { cwd: tmp });
    assert.match(tabRead, /^1\tdef hi\(\):$/m);
    assert.match(tabRead, /^2\t    return 1$/m);

    // 3. Codex multi-file `apply_patch`: atomic Add + Update + Move + Delete + .env* block + fatal-lint.
    const multiPatch = [
      "*** Begin Patch",
      "*** Add File: src/new_mod.py",
      "+def greet(name: str) -> str:",
      "+    return f'hello {name}'",
      "*** Update File: sample.py",
      "@@ def hi():",
      " def hi():",
      "-    return 1",
      "+    return 2",
      "*** End Patch",
    ].join("\n");
    const applied = executeApplyPatch(multiPatch, { cwd: tmp });
    assert.match(applied.text, /A src\/new_mod\.py/);
    assert.match(applied.text, /M sample\.py/);
    assert.doesNotMatch(applied.text, /\[fatal-syntax\]/);
    assert.equal(fs.readFileSync(path.join(tmp, "sample.py"), "utf8"), "def hi():\n    return 2\n");

    // Atomic rollback check: second file fails to match -> first file stays untouched!
    assert.throws(
      () =>
        executeApplyPatch(
          [
            "*** Begin Patch",
            "*** Update File: sample.py",
            "@@",
            "-    return 2",
            "+    return 999",
            "*** Update File: src/new_mod.py",
            "@@",
            "-    return 'NONEXISTENT'",
            "+    return 'broken'",
            "*** End Patch",
          ].join("\n"),
          { cwd: tmp }
        ),
      /Patch hunk #1 failed to match/
    );
    assert.equal(fs.readFileSync(path.join(tmp, "sample.py"), "utf8"), "def hi():\n    return 2\n");

    // Protected .env block inside apply_patch.
    assert.throws(
      () => executeApplyPatch("*** Begin Patch\n*** Add File: .env\n+SECRET=1\n*** End Patch", { cwd: tmp }),
      /Blocked write to protected secret file/
    );

    // 4. Dynamic `setActiveTools` swap on Codex vs Flash + zero-schema Duplicate Read Guard (2nd stub -> 3rd insist -> edit reset).
    assert.equal(isCodexPatchModel({ provider: "openai-codex", id: "gpt-6.2-sol" }), true);
    assert.equal(isCodexPatchModel({ provider: "opencode-go", id: "deepseek-v4.1-flash" }), false);

    const tools = new Map();
    const hooks = new Map();
    let activeTools = ["read", "bash", "edit", "write", "grep"];
    const mockPi = {
      registerTool(def) {
        tools.set(def.name, def);
      },
      registerCommand() {},
      on(ev, fn) {
        hooks.set(ev, fn);
      },
      getActiveTools() {
        return [...activeTools];
      },
      setActiveTools(next) {
        activeTools = [...next];
      },
    };
    registerPiLeanExtension(mockPi, { overrides: { enableDuplicateReadGuard: true } });
    assert.equal(tools.get("apply_patch").defaultActive, true);

    const codexCtx = { cwd: tmp, model: { provider: "openai-codex", id: "gpt-6.2-sol" } };
    await hooks.get("session_start")({}, codexCtx);
    assert.deepEqual([...activeTools].sort(), ["apply_patch", "bash", "grep", "read"]);

    const codexPrompt = await hooks.get("before_agent_start")({ systemPrompt: "Base" }, codexCtx);
    assert.match(codexPrompt.systemPrompt, /apply_patch/);
    assert.match(codexPrompt.systemPrompt, /full affected test file\(s\)\/module suite/);

    // Unified 4-tool apply_patch stays active for Flash too, while using Flash's fast targeted test rule!
    const flashModel = { provider: "opencode-go", id: "deepseek-v4.1-flash" };
    await hooks.get("model_select")({ model: flashModel }, codexCtx);
    assert.deepEqual([...activeTools].sort(), ["apply_patch", "bash", "grep", "read"]);
    const flashPrompt = await hooks.get("before_agent_start")({ systemPrompt: "Base" }, { cwd: tmp, model: flashModel });
    assert.match(flashPrompt.systemPrompt, /apply_patch/);
    assert.match(flashPrompt.systemPrompt, /Run targeted test files\/cases first/);

    // Tiny local model opting into enableHashlineRead=true falls back to edit+write 5-tool mode.
    let localTools = ["read", "bash", "grep", "apply_patch"];
    const localHooks = new Map();
    registerPiLeanExtension(
      {
        registerTool() {},
        registerCommand() {},
        on(ev, fn) { localHooks.set(ev, fn); },
        getActiveTools: () => [...localTools],
        setActiveTools: (n) => { localTools = [...n]; },
      },
      { overrides: { enableHashlineRead: true } }
    );
    await localHooks.get("before_agent_start")({ systemPrompt: "Base" }, { cwd: tmp, model: flashModel });
    assert.deepEqual([...localTools].sort(), ["bash", "edit", "grep", "read", "write"]);

    // Duplicate Read Guard: 1st full -> 2nd 1-line stub -> 3rd insist full -> apply_patch invalidates cache.
    const r1 = await tools.get("read").execute("r1", { path: "sample.py" }, undefined, undefined, codexCtx);
    assert.match(r1.content[0].text, /1\tdef hi\(\):/);
    const r2 = await tools.get("read").execute("r2", { path: "sample.py" }, undefined, undefined, codexCtx);
    assert.match(r2.content[0].text, /unchanged since earlier read in this session/);
    const r3 = await tools.get("read").execute("r3", { path: "sample.py" }, undefined, undefined, codexCtx);
    assert.match(r3.content[0].text, /1\tdef hi\(\):/);

    await tools.get("apply_patch").execute(
      "p1",
      { patch: "*** Begin Patch\n*** Update File: sample.py\n@@\n-    return 2\n+    return 3\n*** End Patch" },
      undefined,
      undefined,
      codexCtx
    );
    const r4 = await tools.get("read").execute("r4", { path: "sample.py" }, undefined, undefined, codexCtx);
    assert.match(r4.content[0].text, /2\t    return 3/);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("PersistentBashSession preserves cd and exported env vars across calls, blocks destructive commands, and recovers from timeout", async () => {
  const tmp = makeTempDir("pbash");
  const sub = path.join(tmp, "subdir");
  fs.mkdirSync(sub, { recursive: true });
  const shell = new PersistentBashSession({ cwd: tmp });
  try {
    const blocked = await shell.run("git reset --hard HEAD~1");
    assert.equal(blocked.blocked, true);
    assert.equal(blocked.exitCode, 126);

    const r1 = await shell.run("cd subdir && export PI_TEST_TOKEN=alpha_42 && pwd");
    assert.equal(r1.exitCode, 0);
    assert.match(r1.output, /subdir/);

    const r2 = await shell.run('printf "%s|%s" "$(pwd)" "$PI_TEST_TOKEN"');
    assert.equal(r2.exitCode, 0);
    assert.match(r2.output, /subdir\|alpha_42/);

    const rErr = await shell.run("false");
    assert.equal(rErr.exitCode, 1);

    const rTo = await shell.run("sleep 5", { timeoutSec: 1 });
    assert.equal(rTo.timedOut, true);
    assert.equal(rTo.exitCode, 124);

    // After timeout reset, shell respawns cleanly for subsequent calls.
    const rAfter = await shell.run("echo recovered");
    assert.equal(rAfter.exitCode, 0);
    assert.match(rAfter.output, /recovered/);
  } finally {
    shell.close();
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

test("runLeanBash closes stdin immediately (no 120s hang on stdin readers) while preserving '&' daemons", async () => {
  const t0 = Date.now();
  const res = await runLeanBash("cat && echo EOF_OK", { timeoutSec: 5 });
  const elapsedMs = Date.now() - t0;
  assert.equal(res.exitCode, 0);
  assert.equal(res.timedOut, false);
  assert.match(res.output, /EOF_OK/);
  assert.ok(elapsedMs < 2000, `stdin reader should finish immediately, took ${elapsedMs}ms`);
});

test("executeApplyPatch supports implicit hunks without @@ and 4-pass fuzzy whitespace/unicode matching", () => {
  const tmp = makeTempDir("fuzzy-patch");
  try {
    const file = path.join(tmp, "sample.py");
    fs.writeFileSync(file, 'def greet():\n    return “hello — world”  \n', "utf8");
    const patch = [
      "*** Begin Patch",
      "*** Update File: sample.py",
      " def greet():",
      '-  return "hello - world"',
      '+    return "fixed"',
      "*** End Patch",
    ].join("\n");
    const res = executeApplyPatch(patch, { cwd: tmp, enableFatalSyntaxCheck: true });
    assert.match(res.text, /Applied patch successfully/);
    assert.equal(fs.readFileSync(file, "utf8"), 'def greet():\n    return "fixed"\n');
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("extension registers apply_patch with OpenAI Lark grammar constrainedSampling compatible with Pi", () => {
  const tools = new Map();
  const mockPi = {
    registerTool: (def) => tools.set(def.name, def),
    registerCommand: () => {},
    on: () => {},
    getActiveTools: () => ["read", "bash", "grep", "apply_patch"],
    setActiveTools: () => {},
  };
  registerPiLeanExtension(mockPi);
  const ap = tools.get("apply_patch");
  assert.ok(ap, "apply_patch must be registered");
  assert.equal(ap.constrainedSampling?.type, "grammar");
  assert.match(ap.constrainedSampling?.variants?.openai_lark || "", /\*\*\* Begin Patch/);
  assert.deepEqual(ap.parameters?.required, ["patch"]);
});
