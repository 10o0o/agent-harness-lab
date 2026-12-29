import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

/**
 * Collapses noisy terminal carriage-return progress updates (`foo\rbar\n` -> `bar\n`)
 * while normalizing Windows `\r\n` cleanly to `\n`.
 * @param {string} raw
 * @returns {string}
 */
export function normalizeTerminalNoise(raw) {
  if (!raw) return "";
  const lfNormalized = raw.replace(/\r\n/g, "\n");
  if (!lfNormalized.includes("\r")) {
    return lfNormalized;
  }
  return lfNormalized
    .split("\n")
    .map((line) => {
      if (!line.includes("\r")) return line;
      const segments = line.split("\r");
      for (let i = segments.length - 1; i >= 0; i -= 1) {
        if (segments[i].length > 0) {
          return segments[i];
        }
      }
      return "";
    })
    .join("\n");
}

function trimLinesToByteBudget(lines, maxBytes, fromEnd = false) {
  const selected = [];
  let used = 0;
  const ordered = fromEnd ? [...lines].reverse() : lines;
  for (const line of ordered) {
    const lineBytes = Buffer.byteLength(line, "utf8") + 1;
    if (used + lineBytes > maxBytes) {
      if (selected.length === 0) {
        const buf = Buffer.from(line, "utf8");
        const slice = fromEnd
          ? buf.subarray(Math.max(0, buf.length - maxBytes)).toString("utf8")
          : buf.subarray(0, maxBytes).toString("utf8");
        selected.push(slice);
      }
      break;
    }
    selected.push(line);
    used += lineBytes;
  }
  return fromEnd ? selected.reverse() : selected;
}

/**
 * Oppi-style deterministic 1/3 Head + 2/3 Tail output slicer.
 * Replaces expensive LLM test-summary subagents ($0 cost, 0 extra turns, 0 KV-cache break).
 *
 * @param {string} rawOutput
 * @param {{
 *   maxLines?: number,
 *   maxBytes?: number,
 *   headRatio?: number,
 *   logDir?: string
 * }} [options]
 */
export function sliceCommandOutput(rawOutput, options = {}) {
  const maxLines = options.maxLines ?? 240;
  const maxBytes = options.maxBytes ?? 16384;
  const headRatio = options.headRatio ?? 0.3334;
  const logDir = options.logDir ?? path.join(os.tmpdir(), "pi-lean-logs");

  const cleaned = normalizeTerminalNoise(rawOutput);
  const totalBytes = Buffer.byteLength(cleaned, "utf8");
  const lines = cleaned.split("\n");
  const totalLines = lines.length;

  if (totalLines <= maxLines && totalBytes <= maxBytes) {
    return {
      text: cleaned,
      truncated: false,
      totalLines,
      totalBytes,
      logPath: null,
    };
  }

  fs.mkdirSync(logDir, { recursive: true });
  const id = `${Date.now()}-${crypto.randomBytes(4).toString("hex")}`;
  const logPath = path.join(logDir, `bash-${id}.log`);
  fs.writeFileSync(logPath, cleaned, "utf8");

  const headLineBudget = Math.max(1, Math.floor(maxLines * headRatio));
  const tailLineBudget = Math.max(1, maxLines - headLineBudget);
  const headByteBudget = Math.max(256, Math.floor(maxBytes * headRatio));
  const tailByteBudget = Math.max(256, maxBytes - headByteBudget);

  let headLines;
  let tailLines;
  if (totalLines > maxLines) {
    headLines = trimLinesToByteBudget(lines.slice(0, headLineBudget), headByteBudget, false);
    tailLines = trimLinesToByteBudget(lines.slice(totalLines - tailLineBudget), tailByteBudget, true);
  } else {
    const mid = Math.max(1, Math.floor(totalLines * headRatio));
    headLines = trimLinesToByteBudget(lines.slice(0, mid), headByteBudget, false);
    tailLines = trimLinesToByteBudget(lines.slice(mid), tailByteBudget, true);
  }

  const omittedLines = Math.max(0, totalLines - (headLines.length + tailLines.length));
  const banner = [
    `[... pi-lean truncated output: omitted ${omittedLines} of ${totalLines} lines (${totalBytes} bytes total; kept 1/3 head + 2/3 tail).`,
    `Full log saved at: ${logPath}`,
    `Inspect targeted ranges with: sed -n 'START,ENDp' ${logPath}  or  rg -n 'PATTERN' ${logPath} ...]`,
  ].join(" ");

  return {
    text: `${headLines.join("\n")}\n${banner}\n${tailLines.join("\n")}`,
    truncated: true,
    totalLines,
    totalBytes,
    logPath,
  };
}
