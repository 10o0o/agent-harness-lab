import fs from "node:fs";
import path from "node:path";
import { checkFatalSyntax } from "./fatal-lint.mjs";
import { assertWritableTarget, computeLineHash } from "./file-tools.mjs";
import { buildHashlineEditRescue } from "./read-intelligence.mjs";

/**
 * Parses OpenAI Codex native `apply_patch` text format into structured file operations.
 * Supports `*** Add File:`, `*** Update File:` (with optional `*** Move to:`), and `*** Delete File:`.
 *
 * @param {string} rawPatch
 */
export function parseApplyPatch(rawPatch) {
  if (typeof rawPatch !== "string" || !rawPatch.trim()) {
    throw new Error("Patch text must be a non-empty string starting with '*** Begin Patch'.");
  }
  const lines = rawPatch.replace(/\r\n/g, "\n").split("\n");
  let idx = 0;
  while (idx < lines.length && lines[idx].trim() === "") idx += 1;
  if (lines[idx]?.trim() !== "*** Begin Patch") {
    throw new Error("Invalid patch: must begin with '*** Begin Patch'.");
  }
  idx += 1;

  /** @type {Array<{ type: "add" | "delete" | "update", path: string, moveTo?: string, contentLines?: string[], hunks?: Array<{ header: string, lines: Array<{ tag: " " | "-" | "+", text: string }>, eof: boolean }> }>} */
  const ops = [];

  while (idx < lines.length) {
    const line = lines[idx];
    const trimmed = line.trim();
    if (trimmed === "*** End Patch") break;
    if (trimmed === "") {
      idx += 1;
      continue;
    }

    if (line.startsWith("*** Add File: ")) {
      const targetPath = line.slice("*** Add File: ".length).trim();
      idx += 1;
      const contentLines = [];
      while (idx < lines.length && !lines[idx].startsWith("*** ")) {
        const l = lines[idx];
        if (!l.startsWith("+")) {
          throw new Error(`Invalid '*** Add File: ${targetPath}' line (must start with '+'): ${l.slice(0, 60)}`);
        }
        contentLines.push(l.slice(1));
        idx += 1;
      }
      ops.push({ type: "add", path: targetPath, contentLines });
      continue;
    }

    if (line.startsWith("*** Delete File: ")) {
      const targetPath = line.slice("*** Delete File: ".length).trim();
      idx += 1;
      ops.push({ type: "delete", path: targetPath });
      continue;
    }

    if (line.startsWith("*** Update File: ")) {
      const targetPath = line.slice("*** Update File: ".length).trim();
      idx += 1;
      let moveTo;
      if (idx < lines.length && lines[idx].startsWith("*** Move to: ")) {
        moveTo = lines[idx].slice("*** Move to: ".length).trim();
        idx += 1;
      }
      const hunks = [];
      while (idx < lines.length && !lines[idx].startsWith("*** ")) {
        const cur = lines[idx];
        if (cur.startsWith("@@")) {
          const header = cur.replace(/^@@\s*(?:-\d+(?:,\d+)?\s+\+\d+(?:,\d+)?\s*@@)?\s*/, "").trim();
          idx += 1;
          const hunkLines = [];
          let eof = false;
          while (idx < lines.length && !lines[idx].startsWith("@@") && !lines[idx].startsWith("*** ")) {
            const hl = lines[idx];
            if (hl.startsWith("+") || hl.startsWith("-") || hl.startsWith(" ")) {
              hunkLines.push({ tag: /** @type {" " | "-" | "+"} */ (hl[0]), text: hl.slice(1) });
            } else if (hl === "") {
              hunkLines.push({ tag: " ", text: "" });
            } else {
              throw new Error(`Invalid hunk line in '${targetPath}': expected ' ', '+', or '-' prefix, got '${hl.slice(0, 40)}'`);
            }
            idx += 1;
          }
          if (idx < lines.length && lines[idx].trim() === "*** End of File") {
            eof = true;
            idx += 1;
          }
          if (hunkLines.length > 0) {
            hunks.push({ header, lines: hunkLines, eof });
          }
        } else if (cur.trim() === "") {
          idx += 1;
        } else {
          throw new Error(`Expected '@@' hunk header inside '*** Update File: ${targetPath}', got '${cur.slice(0, 60)}'`);
        }
      }
      ops.push({ type: "update", path: targetPath, moveTo, hunks });
      continue;
    }

    throw new Error(`Unexpected patch directive: '${line.slice(0, 80)}'`);
  }

  if (ops.length === 0) {
    throw new Error("Patch contained no file operations.");
  }
  return ops;
}

function findSequence(haystack, needle, startAt, looseTrimEnd = false) {
  if (needle.length === 0) return Math.min(startAt, haystack.length);
  const eq = looseTrimEnd
    ? (a, b) => a.trimEnd() === b.trimEnd()
    : (a, b) => a === b;
  const maxStart = haystack.length - needle.length;
  for (let i = Math.max(0, startAt); i <= maxStart; i += 1) {
    let ok = true;
    for (let j = 0; j < needle.length; j += 1) {
      if (!eq(haystack[i + j], needle[j])) {
        ok = false;
        break;
      }
    }
    if (ok) return i;
  }
  return -1;
}

function applyHunksToLines(originalLines, hunks, rawPath) {
  let working = [...originalLines];
  let cursor = 0;

  for (let hIdx = 0; hIdx < hunks.length; hIdx += 1) {
    const hunk = hunks[hIdx];
    const expected = hunk.lines.filter((l) => l.tag === " " || l.tag === "-").map((l) => l.text);
    const replacement = hunk.lines.filter((l) => l.tag === " " || l.tag === "+").map((l) => l.text);

    let searchStart = cursor;
    if (hunk.header) {
      const hintIdx = working.findIndex((l, i) => i >= cursor && l.includes(hunk.header));
      if (hintIdx !== -1) searchStart = hintIdx;
    }

    let matchPos = -1;
    if (hunk.eof && expected.length > 0 && working.length >= expected.length) {
      const tailStart = working.length - expected.length;
      if (findSequence(working, expected, tailStart, false) === tailStart) {
        matchPos = tailStart;
      }
    }
    if (matchPos === -1) {
      matchPos = findSequence(working, expected, searchStart, false);
    }
    if (matchPos === -1 && searchStart > 0) {
      matchPos = findSequence(working, expected, 0, false);
    }
    if (matchPos === -1) {
      matchPos = findSequence(working, expected, searchStart, true);
    }
    if (matchPos === -1 && searchStart > 0) {
      matchPos = findSequence(working, expected, 0, true);
    }

    if (matchPos === -1) {
      const rescue = buildHashlineEditRescue(working, expected.join("\n"), computeLineHash);
      const hint = rescue
        ? `\nClosest region with Hashline anchors:\n${rescue}`
        : " Read the target lines first to verify exact context.";
      throw new Error(`Patch hunk #${hIdx + 1} failed to match in '${rawPath}'.${hint}`);
    }

    working.splice(matchPos, expected.length, ...replacement);
    cursor = matchPos + replacement.length;
  }

  return working;
}

function resolveTarget(rawPath, cwd) {
  if (!rawPath || typeof rawPath !== "string") {
    throw new Error("Patch file path must be a non-empty string.");
  }
  return path.isAbsolute(rawPath) ? path.normalize(rawPath) : path.resolve(cwd, rawPath);
}

/**
 * Atomically validates and applies a multi-file Codex `apply_patch` payload with `.env*`/`.git/`/`node_modules/`
 * protection and 0-byte-when-clean fatal syntax checks.
 *
 * @param {string} rawPatch
 * @param {{ cwd?: string, enableFatalSyntaxCheck?: boolean }} [options]
 */
export function executeApplyPatch(rawPatch, options = {}) {
  const cwd = options.cwd ?? process.cwd();
  const ops = parseApplyPatch(rawPatch);

  /** @type {Array<{ opType: string, rawPath: string, fullPath: string, moveToRaw?: string, moveToFull?: string, content?: string, lineCount?: number }>} */
  const staged = [];

  // Phase 1: Validate every file operation in memory before mutating disk (atomic across files).
  for (const op of ops) {
    const fullPath = resolveTarget(op.path, cwd);
    assertWritableTarget(op.path, fullPath);

    if (op.type === "add") {
      const text = (op.contentLines ?? []).join("\n") + "\n";
      staged.push({
        opType: "A",
        rawPath: op.path,
        fullPath,
        content: text,
        lineCount: (op.contentLines ?? []).length,
      });
    } else if (op.type === "delete") {
      if (!fs.existsSync(fullPath)) {
        throw new Error(`Cannot delete missing file: '${op.path}'`);
      }
      staged.push({ opType: "D", rawPath: op.path, fullPath });
    } else if (op.type === "update") {
      if (!fs.existsSync(fullPath)) {
        throw new Error(`Cannot update missing file: '${op.path}'`);
      }
      let moveToFull;
      if (op.moveTo) {
        moveToFull = resolveTarget(op.moveTo, cwd);
        assertWritableTarget(op.moveTo, moveToFull);
      }
      const rawOrig = fs.readFileSync(fullPath, "utf8");
      const hadCrLf = rawOrig.includes("\r\n");
      const normalized = rawOrig.replace(/\r\n/g, "\n");
      const origLines = normalized.split("\n");
      const nextLines = applyHunksToLines(origLines, op.hunks ?? [], op.path);
      const nextText = nextLines.join("\n");
      staged.push({
        opType: moveToFull ? "R" : "M",
        rawPath: op.path,
        fullPath,
        moveToRaw: op.moveTo,
        moveToFull,
        content: hadCrLf ? nextText.replace(/\n/g, "\r\n") : nextText,
        lineCount: nextLines.length,
      });
    }
  }

  // Phase 2: Commit validated changes and run 0-byte-when-clean fatal syntax checks.
  const summaryLines = ["Applied patch successfully:"];
  const touchedPaths = [];
  for (const item of staged) {
    if (item.opType === "D") {
      fs.unlinkSync(item.fullPath);
      summaryLines.push(`D ${item.rawPath}`);
      touchedPaths.push(item.rawPath);
      continue;
    }

    const writePath = item.moveToFull ?? item.fullPath;
    fs.mkdirSync(path.dirname(writePath), { recursive: true });
    fs.writeFileSync(writePath, item.content ?? "", "utf8");
    if (item.moveToFull && item.moveToFull !== item.fullPath && fs.existsSync(item.fullPath)) {
      fs.unlinkSync(item.fullPath);
    }

    const displayPath = item.moveToRaw ? `${item.rawPath} -> ${item.moveToRaw}` : item.rawPath;
    touchedPaths.push(item.moveToRaw ?? item.rawPath);
    summaryLines.push(`${item.opType} ${displayPath} (${item.lineCount} lines)`);

    if (options.enableFatalSyntaxCheck !== false) {
      const diag = checkFatalSyntax(writePath);
      if (diag) {
        summaryLines.push(diag);
      }
    }
  }

  return { text: summaryLines.join("\n"), touchedPaths };
}
