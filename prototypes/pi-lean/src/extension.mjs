import fs from "node:fs";
import path from "node:path";
import { APPLY_PATCH_OPENAI_LARK_GRAMMAR, executeApplyPatch } from "./apply-patch.mjs";
import { runLeanBash } from "./bash-runner.mjs";
import { CacheMeter } from "./cache-meter.mjs";
import { DEFAULT_CONFIG_PATH, loadConfig } from "./config.mjs";
import { executeLeanEdit, executeLeanReadContent, executeLeanWrite, resolveParamAlias } from "./file-tools.mjs";
import { PersistentBashSession } from "./persistent-bash.mjs";
import { getCachedColdRepoMap, runOneShotColdScout } from "./repo-map.mjs";

const DOC_ONLY_EXTS = new Set([".md", ".txt", ".rst", ".adoc"]);

const AUTO_SKILLS_BLOCK_RE =
  /(?:\n\nThe following skills provide specialized instructions for specific tasks\.[\s\S]*?)?\n*<available_skills>[\s\S]*?<\/available_skills>/g;

/**
 * Returns true for OpenAI Codex / GPT-6.x models RL-trained on multi-file `apply_patch`.
 * @param {{ provider?: string, id?: string } | undefined | null} model
 */
export function isCodexPatchModel(model) {
  if (!model || typeof model !== "object") return false;
  const provider = String(model.provider || "").toLowerCase();
  const id = String(model.id || "").toLowerCase();
  if (provider === "openai-codex") return true;
  if (provider === "openai" && (id.includes("gpt-6") || id.includes("codex"))) return true;
  return false;
}

function buildLeanGuidelines(useApplyPatch, isCodex, usePersistentBash = false) {
  const editLine = useApplyPatch
    ? "- Work directly in a single session to preserve prompt cache: batch parallel `read`/`grep` calls in one turn (or use a single concise `bash` pipeline for compound read-only inspection), and batch related edits into multi-file `apply_patch`."
    : "- Work directly in a single session to preserve prompt cache: batch parallel `read`/`grep` calls in one turn, and prefer `edit`/`write` over `bash` `sed`/`python` for file edits.";
  const scopeLine =
    "- Keep edits minimal and surgical: preserve existing public/package types, function signatures, and codebase call conventions unless the task explicitly asks to change them.";
  const postEditLine = useApplyPatch
    ? "- `apply_patch` atomically updates/creates/deletes multiple files in one call and immediately reports `[fatal-syntax]` errors if any — avoid redundant re-reads after patching."
    : "- `edit` and `write` already return surrounding updated lines (plus `[fatal-syntax]` errors if any) — do not waste a turn re-reading a file solely to confirm your edit saved.";
  const bashLine = usePersistentBash
    ? "- `bash` runs in a persistent shell session (preserving `cd`, exported env vars, and activated virtualenvs across calls); failing outputs use 1/3+2/3 slicing and passing `exit=0` test logs keep the final summary lines."
    : "- Long failing `bash` outputs are sliced to 1/3 head + 2/3 tail (and passing `exit=0` test logs to the final summary lines) with the full log path attached.";

  const verifyLine = isCodex
    ? "- During iteration run narrow targeted tests for speed, then BEFORE finishing run the full affected test file(s)/module suite (not just a single `-k` filter) via `bash` and confirm exit code 0 with zero sibling regressions."
    : "- Run targeted test files/cases first rather than full test suites repeatedly; before finishing any code change, run the relevant test/build command via `bash` and confirm exit code 0.";

  return [
    "<pi_lean_rules>",
    editLine,
    scopeLine,
    postEditLine,
    bashLine,
    verifyLine,
    "</pi_lean_rules>",
  ].join("\n");
}

/**
 * Removes Pi's automatic `<available_skills>` system-prompt block (+2,508 tok tax in Exp 1)
 * while keeping interactive `/skill:<name>` slash commands 100% functional in TUI.
 * @param {string} prompt
 * @returns {string}
 */
export function stripAutoInjectedSkills(prompt) {
  if (!prompt || !prompt.includes("<available_skills>")) return prompt;
  return prompt.replace(AUTO_SKILLS_BLOCK_RE, "");
}

function isVerifiableCodePath(rawPath) {
  if (typeof rawPath !== "string" || !rawPath.trim()) return false;
  return !DOC_ONLY_EXTS.has(path.extname(rawPath).toLowerCase());
}

function extractExecutionContext(arg3, arg4, arg5) {
  const signal = arg3 && typeof arg3.addEventListener === "function" ? arg3 : undefined;
  const ctxCandidate = arg5 && typeof arg5 === "object" ? arg5 : arg3 && typeof arg3 === "object" && !signal ? arg3 : arg4;
  const cwd = (ctxCandidate && typeof ctxCandidate.cwd === "string" && ctxCandidate.cwd) || process.cwd();
  return { signal, cwd, ctx: ctxCandidate };
}

/**
 * Registers the `pi-lean` v1.3 ultra-lightweight harness extension onto a Pi `ExtensionAPI` instance.
 *
 * @param {any} pi - Pi ExtensionAPI (`registerTool`, `registerCommand`, `on`, `setActiveTools`)
 * @param {{ configPath?: string, overrides?: Record<string, unknown> }} [initOptions]
 */
export function registerPiLeanExtension(pi, initOptions = {}) {
  if (pi && pi.__piLeanRegistered) {
    return pi.__piLeanRegistered;
  }
  const envOverrides = {};
  if (process.env.PI_LEAN_DEDUP_READ === "1" || process.env.PI_LEAN_DEDUP_READ === "true") {
    envOverrides.enableDuplicateReadGuard = true;
  } else if (process.env.PI_LEAN_DEDUP_READ === "0" || process.env.PI_LEAN_DEDUP_READ === "false") {
    envOverrides.enableDuplicateReadGuard = false;
  }
  if (process.env.PI_LEAN_CODEX_APPLY_PATCH === "0" || process.env.PI_LEAN_CODEX_APPLY_PATCH === "false") {
    envOverrides.enableCodexApplyPatch = false;
  }
  if (process.env.PI_LEAN_UNIFIED_APPLY_PATCH === "0" || process.env.PI_LEAN_UNIFIED_APPLY_PATCH === "false") {
    envOverrides.enableUnifiedApplyPatch = false;
  } else if (process.env.PI_LEAN_UNIFIED_APPLY_PATCH === "1" || process.env.PI_LEAN_UNIFIED_APPLY_PATCH === "true") {
    envOverrides.enableUnifiedApplyPatch = true;
  }
  if (process.env.PI_LEAN_PERSISTENT_BASH === "1" || process.env.PI_LEAN_PERSISTENT_BASH === "true") {
    envOverrides.enablePersistentBash = true;
  } else if (process.env.PI_LEAN_PERSISTENT_BASH === "0" || process.env.PI_LEAN_PERSISTENT_BASH === "false") {
    envOverrides.enablePersistentBash = false;
  }
  const cfg = loadConfig(
    initOptions.configPath ?? process.env.PI_LEAN_CONFIG ?? DEFAULT_CONFIG_PATH,
    { ...envOverrides, ...(initOptions.overrides ?? {}) }
  );
  const cacheMeter = new CacheMeter();
  /** @type {PersistentBashSession | null} */
  let persistentShell = null;
  let persistentShellCwd = "";

  const closePersistentShell = () => {
    if (persistentShell) {
      persistentShell.close();
      persistentShell = null;
      persistentShellCwd = "";
    }
  };

  const verifyState = {
    unverifiedEdits: 0,
    lastBashExitCode: /** @type {number | null} */ (null),
    hadCodeEditInSession: false,
  };

  /** @type {Map<string, { fullPath: string, mtimeMs: number, size: number, seenCount: number }>} */
  const readDedupCache = new Map();

  const invalidateReadCacheForPath = (rawPath, cwd) => {
    if (!rawPath || readDedupCache.size === 0) return;
    const resolved = path.isAbsolute(rawPath) ? path.normalize(rawPath) : path.resolve(cwd, rawPath);
    for (const [key, entry] of readDedupCache.entries()) {
      if (entry.fullPath === resolved) {
        readDedupCache.delete(key);
      }
    }
  };

  const forceApplyPatchAll =
    process.env.PI_LEAN_FORCE_APPLY_PATCH === "1" || process.env.PI_LEAN_FORCE_APPLY_PATCH === "true";

  const shouldUseApplyPatch = (model) => {
    if (forceApplyPatchAll) return true;
    // Tiny local models opting into always-on Hashline read keep `edit` + `write` fallback.
    if (cfg.enableHashlineRead) return false;
    if (cfg.enableUnifiedApplyPatch) return true;
    return Boolean(cfg.enableCodexApplyPatch && isCodexPatchModel(model));
  };

  const syncActiveToolsForModel = (model) => {
    const usePatch = shouldUseApplyPatch(model);
    if (typeof pi.getActiveTools !== "function" || typeof pi.setActiveTools !== "function") {
      return usePatch;
    }
    const current = pi.getActiveTools();
    if (!Array.isArray(current)) return usePatch;
    if (usePatch) {
      const next = current.filter((name) => name !== "edit" && name !== "write");
      if (!next.includes("apply_patch")) next.push("apply_patch");
      pi.setActiveTools(next);
    } else {
      const next = current.filter((name) => name !== "apply_patch");
      if (!next.includes("edit")) next.push("edit");
      if (!next.includes("write")) next.push("write");
      pi.setActiveTools(next);
    }
    return usePatch;
  };

  const refreshFooter = (ctx) => {
    if (!ctx?.ui || typeof ctx.ui.setStatus !== "function") return;
    const theme = ctx.ui.theme;
    const paint = (color, text) => (theme && typeof theme.fg === "function" ? theme.fg(color, text) : text);

    ctx.ui.setStatus("pi-lean-cache", cacheMeter.formatBadge(theme));

    if (!verifyState.hadCodeEditInSession) {
      ctx.ui.setStatus("pi-lean-verify", undefined);
    } else if (verifyState.unverifiedEdits > 0) {
      ctx.ui.setStatus("pi-lean-verify", paint("warning", `verify: pending (${verifyState.unverifiedEdits} edit)`));
    } else if (verifyState.lastBashExitCode !== null && verifyState.lastBashExitCode !== 0) {
      ctx.ui.setStatus("pi-lean-verify", paint("warning", `verify: exit=${verifyState.lastBashExitCode}`));
    } else {
      ctx.ui.setStatus("pi-lean-verify", paint("success", "verify: ok"));
    }
  };

  const syncFromSessionBranch = (ctx) => {
    verifyState.unverifiedEdits = 0;
    verifyState.lastBashExitCode = null;
    verifyState.hadCodeEditInSession = false;
    readDedupCache.clear();
    closePersistentShell();
    syncActiveToolsForModel(ctx?.model);
    const branch = typeof ctx?.sessionManager?.getBranch === "function"
      ? ctx.sessionManager.getBranch()
      : [];
    cacheMeter.reconstructFromBranch(branch);
    refreshFooter(ctx);
  };

  pi.on("session_start", async (_event, ctx) => syncFromSessionBranch(ctx));
  pi.on("session_tree", async (_event, ctx) => syncFromSessionBranch(ctx));
  pi.on("session_shutdown", async () => closePersistentShell());
  pi.on("session_compact", async () => {
    readDedupCache.clear();
  });
  pi.on("model_select", async (event) => {
    syncActiveToolsForModel(event?.model);
  });
  pi.on("message_end", async (event, ctx) => {
    if (event?.message?.role === "assistant" && event?.message?.usage) {
      cacheMeter.recordUsage(event.message.usage);
      refreshFooter(ctx);
    }
  });

  // Preserve 93%+ KV-Cache hit rate: strip +2.5k auto-skill tax & freeze cold repo map per cwd.
  pi.on("before_agent_start", async (event, ctx) => {
    const cwd = ctx?.cwd ?? process.cwd();
    const useApplyPatch = syncActiveToolsForModel(ctx?.model);
    const isCodex = isCodexPatchModel(ctx?.model);
    const rawBase = typeof event?.systemPrompt === "string" ? event.systemPrompt : "";
    const basePrompt = cfg.stripAutoSkillsFromPrompt ? stripAutoInjectedSkills(rawBase) : rawBase;
    const repoMap = cfg.injectColdRepoMap
      ? getCachedColdRepoMap(cwd, { maxEntries: cfg.repoMapMaxEntries })
      : "";
    const guidelines = buildLeanGuidelines(useApplyPatch, isCodex, cfg.enablePersistentBash);
    const appendix = repoMap ? `${guidelines}\n\n${repoMap}` : guidelines;
    return {
      systemPrompt: basePrompt.includes("<pi_lean_rules>") ? basePrompt : `${basePrompt}\n\n${appendix}`.trim(),
    };
  });

  pi.registerTool({
    name: "bash",
    label: "Lean Bash",
    promptSnippet: "Execute shell commands (120s foreground timeout; '&' daemons survive; pass-quiet test slice / 1/3+2/3 error slice)",
    description:
      "Execute a bash command with 120s foreground-only timeout (background '&' daemons survive; pass `timeout` to extend for long builds), pass-quiet exit=0 test compression, and 1/3 head + 2/3 tail error slicing.",
    parameters: {
      type: "object",
      properties: {
        command: { type: "string", description: "Shell command to execute" },
        timeout: { type: "number", description: "Optional foreground timeout in seconds (default 120)" },
      },
      required: ["command"],
      additionalProperties: false,
    },
    async execute(_toolCallId, params, arg3, arg4, arg5) {
      const { signal, cwd, ctx } = extractExecutionContext(arg3, arg4, arg5);
      const command = String(resolveParamAlias(params, ["command", "cmd"], "command"));
      const timeoutSec = params?.timeout ? Math.max(1, Math.min(3600, Number(params.timeout))) : cfg.bashTimeoutSec;

      const bashOpts = {
        cwd,
        timeoutSec,
        signal,
        maxLines: cfg.outputMaxLines,
        maxBytes: cfg.outputMaxBytes,
        headRatio: cfg.headRatio,
        enablePassQuietTestSlice: cfg.enablePassQuietTestSlice,
      };
      let res;
      if (cfg.enablePersistentBash) {
        if (!persistentShell || persistentShellCwd !== cwd) {
          closePersistentShell();
          persistentShell = new PersistentBashSession({ cwd });
          persistentShellCwd = cwd;
        }
        res = await persistentShell.run(command, bashOpts);
      } else {
        res = await runLeanBash(command, bashOpts);
      }

      if (!res.blocked) {
        verifyState.lastBashExitCode = res.exitCode;
        if (res.exitCode === 0) {
          verifyState.unverifiedEdits = 0;
        }
        refreshFooter(ctx);
      }

      const header = `[exit=${res.exitCode}${res.timedOut ? " timeout" : ""}]`;
      const body = res.output ? `${header}\n${res.output}` : header;
      return {
        content: [{ type: "text", text: body }],
        details: {
          exitCode: res.exitCode,
          timedOut: res.timedOut,
          truncated: res.truncated,
          logPath: res.logPath,
        },
      };
    },
  });

  pi.registerTool({
    name: "read",
    label: "Lean Read",
    promptSnippet: "Read file lines with offset/limit windowing (optional Hashline anchors)",
    description: "Read file lines with bounded offset/limit (supports optional Hashline anchors).",
    parameters: {
      type: "object",
      properties: {
        path: { type: "string", description: "Relative or absolute file path" },
        offset: { type: "number", description: "1-indexed start line (default 1)" },
        limit: { type: "number", description: "Max lines to read (default 300)" },
        hashline: { type: "boolean", description: "Emit <line>:<4-hex-hash>| anchors for Hashline edits" },
      },
      required: ["path"],
      additionalProperties: false,
    },
    async execute(_toolCallId, params, arg3, arg4, arg5) {
      const { cwd } = extractExecutionContext(arg3, arg4, arg5);
      if (cfg.enableDuplicateReadGuard) {
        const rawPath = String(resolveParamAlias(params, ["path", "file_path", "filepath", "filePath"], "path"));
        const fullPath = path.isAbsolute(rawPath) ? path.normalize(rawPath) : path.resolve(cwd, rawPath);
        if (fs.existsSync(fullPath)) {
          const stat = fs.statSync(fullPath);
          if (stat.isFile()) {
            const offsetKey = Number(resolveParamAlias(params, ["offset", "start_line", "startLine"], "offset", false) ?? 1);
            const limitKey = Number(resolveParamAlias(params, ["limit", "max_lines", "maxLines"], "limit", false) ?? 300);
            const hashKey = Boolean(params?.hashline ?? cfg.enableHashlineRead);
            const cacheKey = `${fullPath}::${offsetKey}::${limitKey}::${hashKey ? 1 : 0}`;
            const prev = readDedupCache.get(cacheKey);
            if (prev && prev.mtimeMs === stat.mtimeMs && prev.size === stat.size) {
              if (prev.seenCount === 1) {
                prev.seenCount = 2;
                return {
                  content: [
                    {
                      type: "text",
                      text: `[${rawPath} (offset=${offsetKey}, limit=${limitKey}) unchanged since earlier read in this session (${stat.size} bytes already in context). Call read with the exact same range one more time if you truly need the full text again.]`,
                    },
                  ],
                };
              }
              // 3rd call (model insists): serve full content and reset counter to 1.
              prev.seenCount = 1;
            } else {
              readDedupCache.set(cacheKey, {
                fullPath,
                mtimeMs: stat.mtimeMs,
                size: stat.size,
                seenCount: 1,
              });
            }
          }
        }
      }
      return executeLeanReadContent(params, { cwd, enableHashlineRead: cfg.enableHashlineRead });
    },
  });

  pi.registerTool({
    name: "write",
    label: "Lean Write",
    promptSnippet: "Create or overwrite a file and receive an immediate preview snippet",
    description: "Create or overwrite a file and return an immediate preview snippet (+ fatal syntax errors if any).",
    parameters: {
      type: "object",
      properties: {
        path: { type: "string", description: "Relative or absolute file path" },
        content: { type: "string", description: "Complete file contents to write" },
      },
      required: ["path", "content"],
      additionalProperties: false,
    },
    async execute(_toolCallId, params, arg3, arg4, arg5) {
      const { cwd, ctx } = extractExecutionContext(arg3, arg4, arg5);
      const rawPath = String(resolveParamAlias(params, ["path", "file_path", "filepath", "filePath"], "path"));
      const text = executeLeanWrite(params, {
        cwd,
        enableFatalSyntaxCheck: cfg.enableFatalSyntaxCheck,
      });
      invalidateReadCacheForPath(rawPath, cwd);
      if (isVerifiableCodePath(rawPath)) {
        verifyState.hadCodeEditInSession = true;
        verifyState.unverifiedEdits += 1;
        refreshFooter(ctx);
      }
      return { content: [{ type: "text", text }] };
    },
  });

  pi.registerTool({
    name: "edit",
    label: "Lean Edit",
    promptSnippet: "Surgically replace unique text (or Hashline anchors) and receive updated surrounding lines",
    description:
      "Replace unique oldText with newText (or replace by Hashline startAnchor/endAnchor) and immediately return updated surrounding lines (+ fatal syntax errors if any).",
    parameters: {
      type: "object",
      properties: {
        path: { type: "string", description: "Relative or absolute file path" },
        oldText: { type: "string", description: "Exact existing text to replace (omit when using edits or startAnchor)" },
        newText: { type: "string", description: "Replacement text" },
        edits: {
          type: "array",
          description: "Optional batch of {oldText, newText} replacements in this file",
          items: {
            type: "object",
            properties: {
              oldText: { type: "string", description: "Exact existing text to replace" },
              newText: { type: "string", description: "Replacement text" },
            },
            required: ["oldText", "newText"],
            additionalProperties: false,
          },
        },
        startAnchor: { type: "string", description: "Optional Hashline start anchor '<line>:<hash>'" },
        endAnchor: { type: "string", description: "Optional Hashline end anchor '<line>:<hash>'" },
      },
      required: ["path"],
      additionalProperties: false,
    },
    async execute(_toolCallId, params, arg3, arg4, arg5) {
      const { cwd, ctx } = extractExecutionContext(arg3, arg4, arg5);
      const rawPath = String(resolveParamAlias(params, ["path", "file_path", "filepath", "filePath"], "path"));
      const text = executeLeanEdit(params, {
        cwd,
        contextLines: cfg.editContextLines,
        enableHashlineRead: cfg.enableHashlineRead,
        enableFatalSyntaxCheck: cfg.enableFatalSyntaxCheck,
      });
      invalidateReadCacheForPath(rawPath, cwd);
      if (isVerifiableCodePath(rawPath)) {
        verifyState.hadCodeEditInSession = true;
        verifyState.unverifiedEdits += 1;
        refreshFooter(ctx);
      }
      return { content: [{ type: "text", text }] };
    },
  });

  pi.registerTool({
    name: "apply_patch",
    label: "Unified Apply Patch",
    defaultActive: cfg.enableUnifiedApplyPatch && !cfg.enableHashlineRead,
    promptSnippet: "Atomically create, update, move, or delete one or more files using *** Begin Patch format",
    description:
      "Apply a multi-file patch in Codex format (`*** Begin Patch`, `*** Add File:`, `*** Update File:` with `@@` hunks, `*** Move to:`, `*** Delete File:`, `*** End Patch`). Atomically validates before writing and reports `[fatal-syntax]` errors if any.",
    constrainedSampling: {
      type: "grammar",
      variants: {
        openai_lark: APPLY_PATCH_OPENAI_LARK_GRAMMAR,
      },
    },
    parameters: {
      type: "object",
      properties: {
        patch: {
          type: "string",
          description: "Full patch text starting with '*** Begin Patch' and ending with '*** End Patch'",
        },
      },
      required: ["patch"],
      additionalProperties: false,
    },
    async execute(_toolCallId, params, arg3, arg4, arg5) {
      const { cwd, ctx } = extractExecutionContext(arg3, arg4, arg5);
      const patchText = String(resolveParamAlias(params, ["patch", "input", "patchText"], "patch"));
      const { text, touchedPaths } = executeApplyPatch(patchText, {
        cwd,
        enableFatalSyntaxCheck: cfg.enableFatalSyntaxCheck,
      });
      let editedCode = false;
      for (const p of touchedPaths) {
        invalidateReadCacheForPath(p, cwd);
        if (isVerifiableCodePath(p)) editedCode = true;
      }
      if (editedCode) {
        verifyState.hadCodeEditInSession = true;
        verifyState.unverifiedEdits += 1;
        refreshFooter(ctx);
      }
      return { content: [{ type: "text", text }] };
    },
  });

  if (cfg.enableOptionalScoutTool) {
    pi.registerTool({
      name: "scout",
      label: "Cold Repo Scout",
      description:
        "Optional one-shot read-only cold scout for 5,000+ file unfamiliar repositories. Returns top 5 file:line entrypoints (<=25 lines). Use at most once at task start.",
      parameters: {
        type: "object",
        properties: {
          query: { type: "string", description: "Concise symbol/subsystem question to locate initial entrypoints" },
        },
        required: ["query"],
        additionalProperties: false,
      },
      async execute(_toolCallId, params, arg3, arg4, arg5) {
        const { signal, cwd } = extractExecutionContext(arg3, arg4, arg5);
        const query = String(resolveParamAlias(params, ["query", "prompt"], "query"));
        const text = await runOneShotColdScout(query, {
          cwd,
          model: cfg.scoutModel,
          timeoutSec: cfg.scoutTimeoutSec,
          signal,
        });
        return { content: [{ type: "text", text }] };
      },
    });
  }

  if (typeof pi.registerCommand === "function") {
    pi.registerCommand("lean-status", {
      description: "Show active pi-lean configuration, KV-Cache hit rate, and verification status",
      handler: async (_args, ctx) => {
        const vStatus = !verifyState.hadCodeEditInSession
          ? "no code edits"
          : verifyState.unverifiedEdits > 0
            ? `pending (${verifyState.unverifiedEdits} unverified)`
            : `last bash exit=${verifyState.lastBashExitCode ?? 0}`;
        const summary = `pi-lean: ${cacheMeter.formatDetailedSummary()} | verify=${vStatus} | codexPatch=${cfg.enableCodexApplyPatch}, passQuiet=${cfg.enablePassQuietTestSlice}, dedupRead=${cfg.enableDuplicateReadGuard}`;
        if (ctx?.ui?.notify) {
          ctx.ui.notify(summary, "info");
        }
      },
    });
  }

  const handle = { config: cfg, cacheMeter, verifyState, readDedupCache };
  if (pi && typeof pi === "object") {
    pi.__piLeanRegistered = handle;
  }
  return handle;
}

export default registerPiLeanExtension;
