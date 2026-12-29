import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
export const DEFAULT_CONFIG_PATH = path.resolve(__dirname, "../configs/pi-lean.json");

const ALLOWED_KEYS = new Set([
  "bashTimeoutSec",
  "outputMaxLines",
  "outputMaxBytes",
  "headRatio",
  "editContextLines",
  "enableHashlineRead",
  "enableFatalSyntaxCheck",
  "enableUnifiedApplyPatch",
  "enableCodexApplyPatch",
  "enablePassQuietTestSlice",
  "enableDuplicateReadGuard",
  "enablePersistentBash",
  "stripAutoSkillsFromPrompt",
  "injectColdRepoMap",
  "repoMapMaxEntries",
  "enableOptionalScoutTool",
  "scoutModel",
  "scoutTimeoutSec",
]);

export const DEFAULT_CONFIG = Object.freeze({
  bashTimeoutSec: 300,
  outputMaxLines: 240,
  outputMaxBytes: 16384,
  headRatio: 0.3334,
  editContextLines: 3,
  enableHashlineRead: false,
  enableFatalSyntaxCheck: true,
  enableUnifiedApplyPatch: true,
  enableCodexApplyPatch: true,
  enablePassQuietTestSlice: true,
  enableDuplicateReadGuard: true,
  enablePersistentBash: false,
  stripAutoSkillsFromPrompt: true,
  injectColdRepoMap: true,
  repoMapMaxEntries: 40,
  enableOptionalScoutTool: false,
  scoutModel: "opencode-go/deepseek-v4.1-flash",
  scoutTimeoutSec: 60,
});

function assertPositiveInt(name, value, min = 1, max = 1_000_000) {
  if (!Number.isInteger(value) || value < min || value > max) {
    throw new Error(`Invalid config '${name}': expected integer in [${min}, ${max}], got ${JSON.stringify(value)}`);
  }
}

function assertBoolean(name, value) {
  if (typeof value !== "boolean") {
    throw new Error(`Invalid config '${name}': expected boolean, got ${JSON.stringify(value)}`);
  }
}

/**
 * Strict config schema validator (forbids unknown keys, matching Zod .strict() / Pydantic extra="forbid").
 * @param {Record<string, unknown>} raw
 */
export function validateConfig(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error("Invalid pi-lean config: root must be a JSON object");
  }
  const unknownKeys = Object.keys(raw).filter((k) => !ALLOWED_KEYS.has(k));
  if (unknownKeys.length > 0) {
    throw new Error(`Unknown config key(s) forbidden in pi-lean.json: ${unknownKeys.join(", ")}`);
  }

  const merged = { ...DEFAULT_CONFIG, ...raw };
  assertPositiveInt("bashTimeoutSec", merged.bashTimeoutSec, 1, 7200);
  assertPositiveInt("outputMaxLines", merged.outputMaxLines, 12, 10000);
  assertPositiveInt("outputMaxBytes", merged.outputMaxBytes, 512, 1_048_576);
  if (typeof merged.headRatio !== "number" || Number.isNaN(merged.headRatio) || merged.headRatio <= 0.05 || merged.headRatio >= 0.95) {
    throw new Error(`Invalid config 'headRatio': expected number in (0.05, 0.95), got ${JSON.stringify(merged.headRatio)}`);
  }
  assertPositiveInt("editContextLines", merged.editContextLines, 0, 30);
  assertBoolean("enableHashlineRead", merged.enableHashlineRead);
  assertBoolean("enableFatalSyntaxCheck", merged.enableFatalSyntaxCheck);
  assertBoolean("enableUnifiedApplyPatch", merged.enableUnifiedApplyPatch);
  assertBoolean("enableCodexApplyPatch", merged.enableCodexApplyPatch);
  assertBoolean("enablePassQuietTestSlice", merged.enablePassQuietTestSlice);
  assertBoolean("enableDuplicateReadGuard", merged.enableDuplicateReadGuard);
  assertBoolean("enablePersistentBash", merged.enablePersistentBash);
  assertBoolean("stripAutoSkillsFromPrompt", merged.stripAutoSkillsFromPrompt);
  assertBoolean("injectColdRepoMap", merged.injectColdRepoMap);
  assertPositiveInt("repoMapMaxEntries", merged.repoMapMaxEntries, 5, 300);
  assertBoolean("enableOptionalScoutTool", merged.enableOptionalScoutTool);
  if (typeof merged.scoutModel !== "string" || merged.scoutModel.trim().length === 0) {
    throw new Error("Invalid config 'scoutModel': expected non-empty string");
  }
  assertPositiveInt("scoutTimeoutSec", merged.scoutTimeoutSec, 5, 600);

  return Object.freeze(merged);
}

/**
 * Loads validated config from JSON file with optional in-memory override object.
 * @param {string} [configPath]
 * @param {Record<string, unknown>} [overrides]
 */
export function loadConfig(configPath = DEFAULT_CONFIG_PATH, overrides = {}) {
  const fileRaw = fs.existsSync(configPath)
    ? JSON.parse(fs.readFileSync(configPath, "utf8"))
    : {};
  validateConfig(fileRaw);
  validateConfig(overrides);
  return validateConfig({ ...fileRaw, ...overrides });
}
