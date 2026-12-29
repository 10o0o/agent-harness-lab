import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const PNG_SIG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
const INLINE_IMAGE_FALLBACK_MAX_BYTES = 5 * 1024 * 1024;

const JS_TS_EXTS = new Set([".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx"]);
const C_LIKE_EXTS = new Set([".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".java", ".cs", ".kt", ".swift"]);
const SH_EXTS = new Set([".sh", ".bash", ".zsh"]);
const MD_EXTS = new Set([".md", ".mdx", ".markdown"]);
const CONTROL_WORDS = new Set(["if", "for", "while", "switch", "catch", "return", "else", "do", "try"]);

function startsWithBytes(buf, bytes) {
  if (buf.length < bytes.length) return false;
  for (let i = 0; i < bytes.length; i += 1) {
    if (buf[i] !== bytes[i]) return false;
  }
  return true;
}

function startsWithAscii(buf, offset, text) {
  if (buf.length < offset + text.length) return false;
  for (let i = 0; i < text.length; i += 1) {
    if (buf[offset + i] !== text.charCodeAt(i)) return false;
  }
  return true;
}

function isAnimatedPng(buf) {
  let offset = PNG_SIG.length;
  while (offset + 8 <= buf.length) {
    const len =
      (buf[offset] * 0x1000000) +
      (buf[offset + 1] << 16) +
      (buf[offset + 2] << 8) +
      buf[offset + 3];
    if (startsWithAscii(buf, offset + 4, "acTL")) return true;
    if (startsWithAscii(buf, offset + 4, "IDAT")) return false;
    const next = offset + 8 + len + 4;
    if (next <= offset || next > buf.length) return false;
    offset = next;
  }
  return false;
}

/**
 * Zero-dependency magic-byte image MIME detector matching Pi's supported inline vision formats.
 * @param {Buffer} headerBuf
 * @returns {string | null}
 */
export function detectImageMimeType(headerBuf) {
  if (!Buffer.isBuffer(headerBuf) || headerBuf.length < 12) return null;
  if (startsWithBytes(headerBuf, [0xff, 0xd8, 0xff])) {
    return headerBuf[3] === 0xf7 ? null : "image/jpeg";
  }
  if (startsWithBytes(headerBuf, PNG_SIG)) {
    const isValidIhDr = headerBuf.length >= 16 && startsWithAscii(headerBuf, 12, "IHDR");
    return isValidIhDr && !isAnimatedPng(headerBuf) ? "image/png" : null;
  }
  if (startsWithAscii(headerBuf, 0, "GIF87a") || startsWithAscii(headerBuf, 0, "GIF89a")) {
    return "image/gif";
  }
  if (startsWithAscii(headerBuf, 0, "RIFF") && startsWithAscii(headerBuf, 8, "WEBP")) {
    return "image/webp";
  }
  if (startsWithAscii(headerBuf, 0, "BM") && headerBuf.length >= 26) {
    return "image/bmp";
  }
  return null;
}

/**
 * Detects non-text binary buffers (ELF, Mach-O, SQLite, archives, compiled `.so`/`.wasm`, etc.)
 * via NUL-byte sniffing on the first 4KB while ignoring UTF-16 BOM text files.
 * @param {Buffer} headerBuf
 * @returns {boolean}
 */
export function isLikelyBinaryBuffer(headerBuf) {
  if (!Buffer.isBuffer(headerBuf) || headerBuf.length === 0) return false;
  const hasUtf16Bom =
    (headerBuf.length >= 2 && headerBuf[0] === 0xff && headerBuf[1] === 0xfe) ||
    (headerBuf.length >= 2 && headerBuf[0] === 0xfe && headerBuf[1] === 0xff);
  if (hasUtf16Bom) return false;
  const checkLen = Math.min(headerBuf.length, 4096);
  for (let i = 0; i < checkLen; i += 1) {
    if (headerBuf[i] === 0x00) return true;
  }
  return false;
}

let cachedPiProcessImage = undefined;

async function tryLoadPiImageProcessor() {
  if (cachedPiProcessImage !== undefined) return cachedPiProcessImage;
  const candidates = [];
  if (typeof process.argv[1] === "string" && process.argv[1]) {
    try {
      const realEntry = fs.realpathSync(process.argv[1]);
      candidates.push(path.resolve(path.dirname(realEntry), "utils/image-process.js"));
      candidates.push(path.resolve(path.dirname(realEntry), "../dist/utils/image-process.js"));
    } catch {
      // Ignore unresolvable argv[1].
    }
  }
  candidates.push(
    path.join(
      os.homedir(),
      ".local/lib/node_modules/@earendil-works/pi-coding-agent/dist/utils/image-process.js"
    )
  );
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      try {
        const mod = await import(pathToFileURL(candidate).href);
        if (typeof mod.processImage === "function") {
          cachedPiProcessImage = mod.processImage;
          return cachedPiProcessImage;
        }
      } catch {
        // Fall through to zero-dep base64 fallback.
      }
    }
  }
  cachedPiProcessImage = null;
  return null;
}

/**
 * Loads an image as Pi's native multimodal `[text, image]` content blocks, delegating to Pi's
 * built-in `processImage` resizer when available and falling back to zero-dep base64 encoding.
 *
 * @param {string} fullPath
 * @param {string} rawPath
 * @param {string} mimeType
 * @param {number} fileSize
 */
export async function loadImageContentBlocks(fullPath, rawPath, mimeType, fileSize) {
  const bytes = await fs.promises.readFile(fullPath);
  const processImage = await tryLoadPiImageProcessor();
  if (processImage) {
    const processed = await processImage(bytes, mimeType, { autoResizeImages: true });
    if (!processed.ok) {
      return [{ type: "text", text: `Read image file ${rawPath} [${mimeType}]\n${processed.message}` }];
    }
    const hintSuffix = Array.isArray(processed.hints) && processed.hints.length > 0
      ? `\n${processed.hints.join("\n")}`
      : "";
    return [
      { type: "text", text: `Read image file ${rawPath} [${processed.mimeType}]${hintSuffix}` },
      { type: "image", data: processed.data, mimeType: processed.mimeType },
    ];
  }

  if (fileSize > INLINE_IMAGE_FALLBACK_MAX_BYTES || mimeType === "image/bmp") {
    return [
      {
        type: "text",
        text: `[Image file ${rawPath} (${mimeType}, ${fileSize} bytes) omitted: exceeds inline size limit without Pi image resizer.]`,
      },
    ];
  }
  return [
    { type: "text", text: `Read image file ${rawPath} [${mimeType}, ${fileSize} bytes]` },
    { type: "image", data: bytes.toString("base64"), mimeType },
  ];
}

function matchStructuralSymbol(line, ext) {
  if (!line || line.length > 240) return null;
  const trimmed = line.trim();
  if (!trimmed || trimmed.startsWith("//") || trimmed.startsWith("#!") || trimmed.startsWith("/*") || trimmed.startsWith("*")) {
    return null;
  }

  if (MD_EXTS.has(ext)) {
    return /^#{1,3}\s+\S/.test(trimmed) ? trimmed : null;
  }

  if (SH_EXTS.has(ext)) {
    if (/^(?:function\s+)?[A-Za-z_][\w-]*\s*\(\)\s*\{?/.test(trimmed) || /^function\s+[A-Za-z_][\w-]*\s*\{?/.test(trimmed)) {
      return trimmed.replace(/\s*\{$/, "");
    }
    return null;
  }

  const leadingSpaces = line.match(/^[ \t]*/)?.[0] ?? "";
  const indentCols = leadingSpaces.replace(/\t/g, "    ").length;
  if (indentCols > 6) return null;

  if (ext === ".py") {
    if (/^(?:async\s+)?def\s+[A-Za-z_]\w*\s*\(/.test(trimmed) || /^class\s+[A-Za-z_]\w*/.test(trimmed)) {
      return `${indentCols > 0 ? "  " : ""}${trimmed}`;
    }
    return null;
  }

  if (JS_TS_EXTS.has(ext)) {
    if (
      /^(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+[A-Za-z_$][\w$]*\s*[(<]/.test(trimmed) ||
      /^(?:export\s+(?:default\s+)?)?(?:abstract\s+)?class\s+[A-Za-z_$][\w$]*/.test(trimmed) ||
      /^(?:export\s+)?(?:interface|type|enum)\s+[A-Za-z_$][\w$]*/.test(trimmed) ||
      /^(?:export\s+)const\s+[A-Za-z_$][\w$]*\s*=/.test(trimmed)
    ) {
      return `${indentCols > 0 ? "  " : ""}${trimmed.replace(/\s*\{$/, "")}`;
    }
    if (indentCols >= 2 && indentCols <= 4) {
      const m = trimmed.match(/^(?:static\s+)?(?:async\s+)?([A-Za-z_$][\w$]*)\s*\([^;]*\{\s*$/);
      if (m && !CONTROL_WORDS.has(m[1])) {
        return `  ${trimmed.replace(/\s*\{$/, "")}`;
      }
    }
    return null;
  }

  if (ext === ".rs") {
    if (/^(?:pub(?:\([^)]*\))?\s+)?(?:async\s+|unsafe\s+|const\s+)*(?:fn|struct|enum|trait|impl|mod|type)\s+/.test(trimmed)) {
      return `${indentCols > 0 ? "  " : ""}${trimmed.replace(/\s*\{$/, "")}`;
    }
    return null;
  }

  if (ext === ".go") {
    if (/^(?:func|type)\s+/.test(trimmed)) {
      return trimmed.replace(/\s*\{$/, "");
    }
    return null;
  }

  if (C_LIKE_EXTS.has(ext)) {
    if (/^(?:public\s+|private\s+|protected\s+|internal\s+|static\s+|final\s+|abstract\s+)*(?:class|struct|interface|enum)\s+[A-Za-z_]\w*/.test(trimmed)) {
      return `${indentCols > 0 ? "  " : ""}${trimmed.replace(/\s*\{$/, "")}`;
    }
    const fnMatch = trimmed.match(/^(?:[\w<>:[\],*&]+\s+)+([A-Za-z_]\w*)\s*\([^;]*\{\s*$/);
    if (fnMatch && !CONTROL_WORDS.has(fnMatch[1])) {
      return `${indentCols > 0 ? "  " : ""}${trimmed.replace(/\s*\{$/, "")}`;
    }
  }

  return null;
}

/**
 * Extracts a compact, zero-dependency structural outline (`L342: def ...`) for the unshown
 * remainder of a truncated large file so the model can jump directly to target line offsets.
 * Returns `[]` on small/untruncated files (`+0` tokens).
 *
 * @param {string[]} lines
 * @param {number} fromIdx - 0-indexed first unshown line
 * @param {string} ext - Lowercase file extension (e.g. `.py`, `.ts`)
 * @param {number} [maxSymbols]
 * @returns {string[]}
 */
export function extractRemainingSymbolOutline(lines, fromIdx, ext, maxSymbols = 20) {
  const scanEnd = Math.min(lines.length, fromIdx + 12_000);
  const found = [];
  for (let i = fromIdx; i < scanEnd; i += 1) {
    const sig = matchStructuralSymbol(lines[i], ext);
    if (sig) {
      const clipped = sig.length > 88 ? `${sig.slice(0, 85)}...` : sig;
      found.push(`  L${i + 1}: ${clipped}`);
    }
  }
  if (found.length <= maxSymbols) return found;
  const headCount = Math.max(2, maxSymbols - 2);
  const omitted = found.length - maxSymbols;
  return [
    ...found.slice(0, headCount),
    `  ... (+${omitted} more symbols) ...`,
    ...found.slice(-2),
  ];
}

/**
 * Zero-tax fallback rescue when `edit` fails exact `oldText` matching: locates the closest
 * whitespace-normalized region and formats it with `<line>:<4-hex-hash>|` Hashline anchors
 * so the model can retry in 1 turn without an extra `read` round-trip.
 *
 * @param {string[]} fileLines
 * @param {string} targetText
 * @param {(line: string) => string} hashFn
 * @returns {string}
 */
export function buildHashlineEditRescue(fileLines, targetText, hashFn) {
  if (!Array.isArray(fileLines) || fileLines.length === 0 || fileLines.length > 15_000) return "";
  const targetTrimmed = targetText
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l.length > 0);
  if (targetTrimmed.length === 0) return "";

  const fileTrimmed = fileLines.map((l) => l.trim());
  const windowLen = Math.max(1, targetText.split("\n").length);
  let bestIdx = -1;
  let bestScore = 0;

  if (targetTrimmed.length === 1) {
    const needle = targetTrimmed[0];
    if (needle.length < 6) return "";
    for (let i = 0; i < fileTrimmed.length; i += 1) {
      if (fileTrimmed[i] === needle) {
        bestIdx = i;
        bestScore = 1;
        break;
      }
      if (bestScore < 0.7 && fileTrimmed[i].length >= 6 && (fileTrimmed[i].includes(needle) || needle.includes(fileTrimmed[i]))) {
        bestIdx = i;
        bestScore = 0.7;
      }
    }
  } else {
    const maxStart = Math.max(0, fileTrimmed.length - 1);
    const span = Math.min(fileTrimmed.length, windowLen + 4);
    for (let i = 0; i <= maxStart; i += 1) {
      if (fileTrimmed[i] !== targetTrimmed[0] && !fileTrimmed[i].includes(targetTrimmed[0])) {
        continue;
      }
      const sliceSet = new Set(fileTrimmed.slice(i, Math.min(fileTrimmed.length, i + span)));
      let hits = 0;
      for (const tLine of targetTrimmed) {
        if (sliceSet.has(tLine)) hits += 1;
      }
      const score = hits / targetTrimmed.length;
      if (score > bestScore) {
        bestScore = score;
        bestIdx = i;
        if (score === 1) break;
      }
    }
  }

  if (bestIdx === -1 || bestScore < 0.5) return "";

  const startIdx = Math.max(0, bestIdx - 1);
  const endIdx = Math.min(fileLines.length, bestIdx + windowLen + 2);
  const out = [];
  for (let i = startIdx; i < endIdx; i += 1) {
    out.push(`${i + 1}:${hashFn(fileLines[i])}|${fileLines[i]}`);
  }
  return out.join("\n");
}
