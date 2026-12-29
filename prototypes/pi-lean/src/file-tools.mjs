import fs from "node:fs";
import path from "node:path";
import { checkFatalSyntax } from "./fatal-lint.mjs";

const ALLOWED_ENV_TEMPLATES = new Set([".env.example", ".env.sample", ".env.template"]);

/**
 * 0ms write/edit protection for `.env*`, `.git/`, and `node_modules/` paths
 * (active even when running `pi` outside `bwrap`).
 * @param {string} rawPath
 * @param {string} fullPath
 */
export function assertWritableTarget(rawPath, fullPath) {
  const normalized = fullPath.replace(/\\/g, "/");
  const base = path.basename(normalized);
  if ((base === ".env" || base.startsWith(".env.")) && !ALLOWED_ENV_TEMPLATES.has(base)) {
    throw new Error(`Blocked write to protected secret file '${rawPath}'. Ask the user to edit .env* directly.`);
  }
  if (normalized.includes("/.git/") || normalized.endsWith("/.git")) {
    throw new Error(`Blocked write to protected git metadata path '${rawPath}'.`);
  }
  if (normalized.includes("/node_modules/")) {
    throw new Error(`Blocked write inside 'node_modules/' ('${rawPath}').`);
  }
}

/**
 * Fast deterministic 16-bit FNV-1a line anchor hash (`4 hex chars`, e.g. `42:a3f1|...`)
 * for optional Hashline read/edit verification without external native dependencies.
 * @param {string} line
 * @returns {string}
 */
export function computeLineHash(line) {
  let h = 0x811c9dc5;
  for (let i = 0; i < line.length; i += 1) {
    h ^= line.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  const folded = ((h >>> 16) ^ (h & 0xffff)) & 0xffff;
  return folded.toString(16).padStart(4, "0");
}

/**
 * Resolves common argument aliases emitted across different model families.
 *
 * @param {Record<string, unknown>} params
 * @param {string[]} aliases
 * @param {string} canonicalName
 * @param {boolean} [required]
 */
export function resolveParamAlias(params, aliases, canonicalName, required = true) {
  for (const key of aliases) {
    if (params && Object.prototype.hasOwnProperty.call(params, key) && params[key] !== undefined && params[key] !== null) {
      return params[key];
    }
  }
  if (required) {
    const received = params && typeof params === "object" ? Object.keys(params).join(", ") || "(none)" : "(invalid)";
    throw new Error(`Missing required parameter '${canonicalName}' (accepted aliases: ${aliases.join(", ")}; received keys: ${received})`);
  }
  return undefined;
}

function resolveWorkspacePath(rawPath, cwd) {
  if (typeof rawPath !== "string" || rawPath.trim().length === 0) {
    throw new Error("File path must be a non-empty string");
  }
  return path.isAbsolute(rawPath) ? path.normalize(rawPath) : path.resolve(cwd, rawPath);
}

function formatNumberedSnippet(lines, startIdx, endIdx, withHash = false) {
  const safeStart = Math.max(0, startIdx);
  const safeEnd = Math.min(lines.length, endIdx);
  const out = [];
  for (let i = safeStart; i < safeEnd; i += 1) {
    const lineNo = i + 1;
    if (withHash) {
      out.push(`${lineNo}:${computeLineHash(lines[i])}|${lines[i]}`);
    } else {
      out.push(`${String(lineNo).padStart(4, " ")} | ${lines[i]}`);
    }
  }
  return out.join("\n");
}

/**
 * Lean `read` implementation with offset/limit windowing and optional Hashline anchors.
 *
 * @param {Record<string, unknown>} params
 * @param {{ cwd?: string, enableHashlineRead?: boolean, defaultLimit?: number }} [options]
 */
export function executeLeanRead(params, options = {}) {
  const cwd = options.cwd ?? process.cwd();
  const rawPath = resolveParamAlias(params, ["path", "file_path", "filepath", "filePath"], "path");
  const fullPath = resolveWorkspacePath(String(rawPath), cwd);

  if (!fs.existsSync(fullPath)) {
    throw new Error(`File not found: ${rawPath}`);
  }
  const stat = fs.statSync(fullPath);
  if (stat.isDirectory()) {
    const entries = fs.readdirSync(fullPath, { withFileTypes: true })
      .slice(0, 200)
      .map((d) => (d.isDirectory() ? `${d.name}/` : d.name));
    return `Directory ${rawPath} (${entries.length} entries shown):\n${entries.join("\n")}`;
  }

  const content = fs.readFileSync(fullPath, "utf8").replace(/\r\n/g, "\n");
  const lines = content.split("\n");
  const offsetRaw = resolveParamAlias(params, ["offset", "start_line", "startLine"], "offset", false);
  const limitRaw = resolveParamAlias(params, ["limit", "max_lines", "maxLines"], "limit", false);

  const startLine = Math.max(1, Number(offsetRaw ?? 1));
  const limit = Math.max(1, Math.min(2000, Number(limitRaw ?? options.defaultLimit ?? 300)));
  const startIdx = startLine - 1;
  const endIdx = Math.min(lines.length, startIdx + limit);
  const useHash = Boolean(params?.hashline ?? options.enableHashlineRead);

  const header = `[${rawPath}: showing lines ${Math.min(startLine, lines.length)}-${endIdx} of ${lines.length}]`;
  const body = formatNumberedSnippet(lines, startIdx, endIdx, useHash);
  const footer = endIdx < lines.length
    ? `\n[... ${lines.length - endIdx} more lines; call read with offset=${endIdx + 1} to continue ...]`
    : "";
  return `${header}\n${body}${footer}`;
}

/**
 * Lean `write` implementation returning an immediate preview snippet + optional 0-byte-when-clean fatal syntax check.
 *
 * @param {Record<string, unknown>} params
 * @param {{ cwd?: string, previewLines?: number, enableFatalSyntaxCheck?: boolean }} [options]
 */
export function executeLeanWrite(params, options = {}) {
  const cwd = options.cwd ?? process.cwd();
  const rawPath = String(resolveParamAlias(params, ["path", "file_path", "filepath", "filePath"], "path"));
  const content = resolveParamAlias(params, ["content", "text", "newText", "new_string"], "content");
  const fullPath = resolveWorkspacePath(rawPath, cwd);
  assertWritableTarget(rawPath, fullPath);

  const normalized = String(content);
  fs.mkdirSync(path.dirname(fullPath), { recursive: true });
  fs.writeFileSync(fullPath, normalized, "utf8");

  const lines = normalized.replace(/\r\n/g, "\n").split("\n");
  const previewCap = options.previewLines ?? 12;
  const preview = formatNumberedSnippet(lines, 0, Math.min(lines.length, previewCap), false);
  const extra = lines.length > previewCap ? `\n  ... (${lines.length - previewCap} more lines)` : "";
  const fatalDiag = options.enableFatalSyntaxCheck !== false ? checkFatalSyntax(fullPath) : "";
  const diagSuffix = fatalDiag ? `\n${fatalDiag}` : "";
  return `Wrote ${rawPath} (${lines.length} lines, ${Buffer.byteLength(normalized, "utf8")} bytes).\nPreview:\n${preview}${extra}${diagSuffix}`;
}

/**
 * Lean `edit` implementation supporting exact-text replacement (with argument aliases) and Hashline anchors,
 * returning immediate surrounding context + optional 0-byte-when-clean fatal syntax diagnostics.
 *
 * @param {Record<string, unknown>} params
 * @param {{ cwd?: string, contextLines?: number, enableHashlineRead?: boolean, enableFatalSyntaxCheck?: boolean }} [options]
 */
export function executeLeanEdit(params, options = {}) {
  const cwd = options.cwd ?? process.cwd();
  const contextLines = options.contextLines ?? 3;
  const rawPath = String(resolveParamAlias(params, ["path", "file_path", "filepath", "filePath"], "path"));
  const fullPath = resolveWorkspacePath(rawPath, cwd);
  assertWritableTarget(rawPath, fullPath);

  if (!fs.existsSync(fullPath)) {
    throw new Error(`Cannot edit missing file: ${rawPath}`);
  }

  const rawOriginal = fs.readFileSync(fullPath, "utf8");
  const hadCrLf = rawOriginal.includes("\r\n");
  const original = rawOriginal.replace(/\r\n/g, "\n");

  const startAnchor = resolveParamAlias(params, ["startAnchor", "start_anchor"], "startAnchor", false);
  const endAnchor = resolveParamAlias(params, ["endAnchor", "end_anchor"], "endAnchor", false);
  const editsBatch = Array.isArray(params?.edits) && params.edits.length > 0 ? params.edits : null;

  let updated;
  let editStartLine = 1;
  let addedLineCount = 1;

  if (editsBatch) {
    let working = original;
    let firstLine = null;
    let totalSpan = 0;
    for (let idx = 0; idx < editsBatch.length; idx += 1) {
      const item = editsBatch[idx];
      const oldVal = resolveParamAlias(item, ["oldText", "old_string", "target", "search"], `edits[${idx}].oldText`);
      const newVal = resolveParamAlias(item, ["newText", "new_string", "replacement", "content"], `edits[${idx}].newText`);
      const target = String(oldVal).replace(/\r\n/g, "\n");
      const repl = String(newVal).replace(/\r\n/g, "\n");
      if (target.length === 0) {
        throw new Error(`edits[${idx}].oldText cannot be empty`);
      }
      const matchIdx = working.indexOf(target);
      if (matchIdx === -1) {
        throw new Error(`Exact match for edits[${idx}].oldText not found in ${rawPath}. Read target lines first.`);
      }
      if (working.indexOf(target, matchIdx + target.length) !== -1) {
        throw new Error(`edits[${idx}].oldText matched multiple locations in ${rawPath}. Include more context lines.`);
      }
      const lineAt = working.slice(0, matchIdx).split("\n").length;
      if (firstLine === null) firstLine = lineAt;
      totalSpan += Math.max(1, repl.split("\n").length);
      working = working.slice(0, matchIdx) + repl + working.slice(matchIdx + target.length);
    }
    updated = working;
    editStartLine = firstLine ?? 1;
    addedLineCount = Math.min(20, Math.max(1, totalSpan));
  } else if (startAnchor !== undefined) {
    const newTextVal = resolveParamAlias(params, ["newText", "new_string", "replacement", "content"], "newText");
    const replacement = String(newTextVal).replace(/\r\n/g, "\n");
    const parseAnchor = (raw, label) => {
      const m = String(raw).trim().match(/^(\d+):([0-9a-fA-F]{4})$/);
      if (!m) {
        throw new Error(`Invalid ${label} '${raw}': expected '<line>:<4-hex-hash>' (e.g. '42:a3f1')`);
      }
      return { lineNo: Number(m[1]), hash: m[2].toLowerCase() };
    };

    const lines = original.split("\n");
    const start = parseAnchor(startAnchor, "startAnchor");
    const end = endAnchor !== undefined ? parseAnchor(endAnchor, "endAnchor") : start;

    if (start.lineNo < 1 || start.lineNo > lines.length || end.lineNo < start.lineNo || end.lineNo > lines.length) {
      throw new Error(`Anchor line range ${start.lineNo}..${end.lineNo} out of bounds for ${rawPath} (${lines.length} lines)`);
    }

    const actualStartHash = computeLineHash(lines[start.lineNo - 1]);
    if (actualStartHash !== start.hash) {
      throw new Error(
        `Hashline mismatch at line ${start.lineNo} of ${rawPath}: expected ${start.hash}, found ${actualStartHash} (file changed; re-read target lines)`
      );
    }
    const actualEndHash = computeLineHash(lines[end.lineNo - 1]);
    if (actualEndHash !== end.hash) {
      throw new Error(
        `Hashline mismatch at line ${end.lineNo} of ${rawPath}: expected ${end.hash}, found ${actualEndHash} (file changed; re-read target lines)`
      );
    }

    const replacementLines = replacement.length === 0 ? [] : replacement.split("\n");
    lines.splice(start.lineNo - 1, end.lineNo - start.lineNo + 1, ...replacementLines);
    updated = lines.join("\n");
    editStartLine = start.lineNo;
    addedLineCount = Math.max(1, replacementLines.length);
  } else {
    const newTextVal = resolveParamAlias(params, ["newText", "new_string", "replacement", "content"], "newText");
    const replacement = String(newTextVal).replace(/\r\n/g, "\n");
    const oldTextVal = resolveParamAlias(params, ["oldText", "old_string", "target", "search"], "oldText");
    const target = String(oldTextVal).replace(/\r\n/g, "\n");
    if (target.length === 0) {
      throw new Error("Parameter 'oldText' cannot be empty; use write to create/overwrite files");
    }

    const firstIdx = original.indexOf(target);
    if (firstIdx === -1) {
      throw new Error(`Exact match for 'oldText' not found in ${rawPath}. Read the target line range to inspect exact whitespace.`);
    }
    const secondIdx = original.indexOf(target, firstIdx + target.length);
    if (secondIdx !== -1) {
      throw new Error(`'oldText' matched multiple locations in ${rawPath}. Include 2-3 surrounding context lines to make it unique.`);
    }

    editStartLine = original.slice(0, firstIdx).split("\n").length;
    addedLineCount = Math.max(1, replacement.split("\n").length);
    updated = original.slice(0, firstIdx) + replacement + original.slice(firstIdx + target.length);
  }

  fs.writeFileSync(fullPath, hadCrLf ? updated.replace(/\n/g, "\r\n") : updated, "utf8");

  const updatedLines = updated.split("\n");
  const snippetStart = Math.max(0, editStartLine - 1 - contextLines);
  const snippetEnd = Math.min(updatedLines.length, editStartLine - 1 + addedLineCount + contextLines);
  const snippet = formatNumberedSnippet(updatedLines, snippetStart, snippetEnd, Boolean(options.enableHashlineRead));
  const fatalDiag = options.enableFatalSyntaxCheck !== false ? checkFatalSyntax(fullPath) : "";
  const diagSuffix = fatalDiag ? `\n${fatalDiag}` : "";

  return `Edited ${rawPath} around line ${editStartLine} (total ${updatedLines.length} lines).\nUpdated context:\n${snippet}${diagSuffix}`;
}
