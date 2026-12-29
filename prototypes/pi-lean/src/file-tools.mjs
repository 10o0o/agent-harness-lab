import fs from "node:fs";
import path from "node:path";
import { checkFatalSyntax } from "./fatal-lint.mjs";
import {
  buildHashlineEditRescue,
  detectImageMimeType,
  extractRemainingSymbolOutline,
  isLikelyBinaryBuffer,
  loadImageContentBlocks,
} from "./read-intelligence.mjs";

const ALLOWED_ENV_TEMPLATES = new Set([".env.example", ".env.sample", ".env.template"]);
const DEFAULT_READ_MAX_BYTES = 50 * 1024;
const MAX_IN_MEMORY_TEXT_BYTES = 4 * 1024 * 1024;
const HEADER_SNIFF_BYTES = 4100;

function isProtectedSecretEnvFile(fullPath) {
  const normalized = fullPath.replace(/\\/g, "/");
  const base = path.basename(normalized);
  return (base === ".env" || base.startsWith(".env.")) && !ALLOWED_ENV_TEMPLATES.has(base);
}

/**
 * 0ms read protection for `.env*` secret files (active even when running `pi` outside `bwrap`).
 * @param {string} rawPath
 * @param {string} fullPath
 */
export function assertReadableTarget(rawPath, fullPath) {
  if (isProtectedSecretEnvFile(fullPath)) {
    throw new Error(
      `Blocked read of protected secret file '${rawPath}'. Inspect .env.example or ask the user to manage secrets directly.`
    );
  }
}

/**
 * 0ms write/edit protection for `.env*`, `.git/`, and `node_modules/` paths
 * (active even when running `pi` outside `bwrap`).
 * @param {string} rawPath
 * @param {string} fullPath
 */
export function assertWritableTarget(rawPath, fullPath) {
  const normalized = fullPath.replace(/\\/g, "/");
  if (isProtectedSecretEnvFile(fullPath)) {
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

function sniffFileHeader(fullPath, fileSize) {
  const toRead = Math.min(HEADER_SNIFF_BYTES, Math.max(0, fileSize));
  if (toRead === 0) return Buffer.alloc(0);
  const fd = fs.openSync(fullPath, "r");
  try {
    const buf = Buffer.alloc(toRead);
    const bytesRead = fs.readSync(fd, buf, 0, toRead, 0);
    return buf.subarray(0, bytesRead);
  } finally {
    fs.closeSync(fd);
  }
}

function prepareLeanReadInspection(params, options = {}) {
  const cwd = options.cwd ?? process.cwd();
  const rawPath = String(resolveParamAlias(params, ["path", "file_path", "filepath", "filePath"], "path"));
  const fullPath = resolveWorkspacePath(rawPath, cwd);
  assertReadableTarget(rawPath, fullPath);

  if (!fs.existsSync(fullPath)) {
    throw new Error(`File not found: ${rawPath}`);
  }
  const stat = fs.statSync(fullPath);
  if (stat.isDirectory()) {
    const entries = fs.readdirSync(fullPath, { withFileTypes: true })
      .slice(0, 200)
      .map((d) => (d.isDirectory() ? `${d.name}/` : d.name));
    return {
      kind: "text",
      text: `Directory ${rawPath} (${entries.length} entries shown):\n${entries.join("\n")}`,
    };
  }

  const headerBuf = sniffFileHeader(fullPath, stat.size);
  const imageMime = detectImageMimeType(headerBuf);
  if (imageMime) {
    return { kind: "image", fullPath, rawPath, mimeType: imageMime, fileSize: stat.size };
  }
  if (isLikelyBinaryBuffer(headerBuf)) {
    return {
      kind: "text",
      text: `[Binary file ${rawPath} (${stat.size} bytes) omitted from text read. Inspect metadata via bash if needed.]`,
    };
  }

  const maxBytes = Math.max(1024, Number(options.maxBytes ?? DEFAULT_READ_MAX_BYTES));
  const offsetRaw = resolveParamAlias(params, ["offset", "start_line", "startLine"], "offset", false);
  const limitRaw = resolveParamAlias(params, ["limit", "max_lines", "maxLines"], "limit", false);
  const startLine = Math.max(1, Number(offsetRaw ?? 1));
  const limit = Math.max(1, Math.min(2000, Number(limitRaw ?? options.defaultLimit ?? 300)));
  const startIdx = startLine - 1;

  // OOM guard for multi-megabyte log/data files (>4MB): read bounded prefix around target window.
  if (stat.size > MAX_IN_MEMORY_TEXT_BYTES && startLine === 1) {
    const fd = fs.openSync(fullPath, "r");
    let headSample = "";
    try {
      const capBuf = Buffer.alloc(Math.min(stat.size, maxBytes * 2));
      const readLen = fs.readSync(fd, capBuf, 0, capBuf.length, 0);
      headSample = capBuf.subarray(0, readLen).toString("utf8").replace(/\r\n/g, "\n");
    } finally {
      fs.closeSync(fd);
    }
    const sampleLines = headSample.split("\n");
    if (Buffer.byteLength(sampleLines[0] ?? "", "utf8") > maxBytes) {
      const preview = (sampleLines[0] ?? "").slice(0, 220);
      return {
        kind: "text",
        text: `[${rawPath}: line 1 alone exceeds ${maxBytes} byte cap in ${stat.size}-byte file. Preview: ${preview}... Use bash (head -c / jq / rg) to inspect slices.]`,
      };
    }
    const safeCap = Math.max(1, Math.min(limit, sampleLines.length - 1));
    let endIdx = 0;
    let used = 0;
    while (endIdx < safeCap) {
      const lb = Buffer.byteLength(sampleLines[endIdx], "utf8") + 12;
      if (endIdx > 0 && used + lb > maxBytes) break;
      used += lb;
      endIdx += 1;
    }
    const useHash = Boolean(params?.hashline ?? options.enableHashlineRead);
    const body = formatNumberedSnippet(sampleLines, 0, endIdx, useHash);
    return {
      kind: "text",
      text: `[${rawPath}: showing lines 1-${endIdx} of large ${stat.size}-byte file]\n${body}\n[... large file truncated at ${maxBytes} byte cap; use grep or read with offset=${endIdx + 1} ...]`,
    };
  }

  const content = fs.readFileSync(fullPath, "utf8").replace(/\r\n/g, "\n");
  const lines = content.split("\n");
  if (startIdx >= lines.length) {
    throw new Error(`Offset ${startLine} is beyond end of file ${rawPath} (${lines.length} lines total)`);
  }

  const firstLineBytes = Buffer.byteLength(lines[startIdx], "utf8");
  if (firstLineBytes > maxBytes) {
    const preview = lines[startIdx].slice(0, 220);
    return {
      kind: "text",
      text: `[${rawPath}: line ${startLine} alone is ${firstLineBytes} bytes (exceeds ${maxBytes} byte cap; likely minified or single-line data). Preview: ${preview}... Use bash (e.g. head -c 4096 or python/jq) to inspect slices.]`,
    };
  }

  const targetEnd = Math.min(lines.length, startIdx + limit);
  let endIdx = startIdx;
  let usedBytes = 0;
  while (endIdx < targetEnd) {
    const lineBytes = Buffer.byteLength(lines[endIdx], "utf8") + 12;
    if (endIdx > startIdx && usedBytes + lineBytes > maxBytes) {
      break;
    }
    usedBytes += lineBytes;
    endIdx += 1;
  }
  const hitByteCap = endIdx < targetEnd;
  const useHash = Boolean(params?.hashline ?? options.enableHashlineRead);

  const header = `[${rawPath}: showing lines ${startLine}-${endIdx} of ${lines.length}]`;
  const body = formatNumberedSnippet(lines, startIdx, endIdx, useHash);
  let footer = "";
  if (endIdx < lines.length) {
    const capNote = hitByteCap ? ` (${maxBytes} byte cap reached)` : "";
    footer = `\n[... ${lines.length - endIdx} more lines${capNote}; call read with offset=${endIdx + 1} to continue ...]`;
    const outline = extractRemainingSymbolOutline(lines, endIdx, path.extname(fullPath).toLowerCase());
    if (outline.length > 0) {
      footer += `\n[Outline of remaining lines ${endIdx + 1}-${lines.length}:\n${outline.join("\n")}]`;
    }
  }
  return { kind: "text", text: `${header}\n${body}${footer}` };
}

/**
 * Lean `read` implementation with secret guard, 50KB byte cap, binary defense,
 * large-file truncated symbol outline, and optional Hashline anchors.
 *
 * @param {Record<string, unknown>} params
 * @param {{ cwd?: string, enableHashlineRead?: boolean, defaultLimit?: number, maxBytes?: number }} [options]
 */
export function executeLeanRead(params, options = {}) {
  const res = prepareLeanReadInspection(params, options);
  if (res.kind === "image") {
    return `[Image file ${res.rawPath} (${res.mimeType}, ${res.fileSize} bytes) — use multimodal read tool in Pi session]`;
  }
  return res.text;
}

/**
 * Async Pi tool content wrapper for `read` supporting native multimodal image blocks (`[text, image]`)
 * alongside all text/byte-cap/symbol-outline guardrails.
 *
 * @param {Record<string, unknown>} params
 * @param {{ cwd?: string, enableHashlineRead?: boolean, defaultLimit?: number, maxBytes?: number }} [options]
 */
export async function executeLeanReadContent(params, options = {}) {
  const res = prepareLeanReadInspection(params, options);
  if (res.kind === "image") {
    const content = await loadImageContentBlocks(res.fullPath, res.rawPath, res.mimeType, res.fileSize);
    return { content };
  }
  return { content: [{ type: "text", text: res.text }] };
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

function formatMissingOldTextError(label, rawPath, workingContent, target) {
  const rescue = buildHashlineEditRescue(workingContent.split("\n"), target, computeLineHash);
  if (rescue) {
    return (
      `Exact match for ${label} not found in ${rawPath} (whitespace or stale-line drift).\n` +
      `Closest region with Hashline anchors (retry edit using startAnchor/endAnchor or exact oldText below):\n${rescue}`
    );
  }
  return `Exact match for ${label} not found in ${rawPath}. Read the target line range to inspect exact whitespace.`;
}

/**
 * Lean `edit` implementation supporting exact-text replacement (with argument aliases and automatic
 * on-failure Hashline anchor rescue) plus native Hashline anchors, returning immediate surrounding
 * context + optional 0-byte-when-clean fatal syntax diagnostics.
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
        throw new Error(formatMissingOldTextError(`edits[${idx}].oldText`, rawPath, working, target));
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
      throw new Error(formatMissingOldTextError("'oldText'", rawPath, original, target));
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
