/**
 * Live KV-Cache hit-rate tracker for Pi's footer status bar (`ctx.ui.setStatus`).
 *
 * In `@earendil-works/pi-ai`, `usage.input` represents *uncached* prompt tokens
 * (`promptTokens - cacheRead - cacheWrite`), so total prompt tokens for a call are:
 *   `totalPrompt = input + cacheRead + cacheWrite`
 * and true KV-Cache read hit rate is:
 *   `hitRatePct = (cacheRead / totalPrompt) * 100`
 */
export class CacheMeter {
  constructor() {
    this.reset();
  }

  reset() {
    this.turns = 0;
    this.uncachedInput = 0;
    this.cacheRead = 0;
    this.cacheWrite = 0;
    this.output = 0;
    this.lastTurnHitPct = null;
    this.lastTurnPromptTokens = 0;
  }

  /**
   * Records a single assistant message `usage` block.
   * @param {{ input?: number, output?: number, cacheRead?: number, cacheWrite?: number } | undefined | null} usage
   */
  recordUsage(usage) {
    if (!usage || typeof usage !== "object") return;
    const inp = Math.max(0, Number(usage.input ?? 0));
    const out = Math.max(0, Number(usage.output ?? 0));
    const cRead = Math.max(0, Number(usage.cacheRead ?? 0));
    const cWrite = Math.max(0, Number(usage.cacheWrite ?? 0));
    const turnPrompt = inp + cRead + cWrite;
    if (turnPrompt === 0 && out === 0) return;

    this.turns += 1;
    this.uncachedInput += inp;
    this.cacheRead += cRead;
    this.cacheWrite += cWrite;
    this.output += out;
    this.lastTurnPromptTokens = turnPrompt;
    this.lastTurnHitPct = turnPrompt > 0 ? (cRead / turnPrompt) * 100 : 0;
  }

  /**
   * Rebuilds cumulative stats from Pi's active session branch (`ctx.sessionManager.getBranch()`),
   * keeping `/new`, `/resume`, and `/tree` branch switches accurate.
   * @param {Array<any>} branchEntries
   */
  reconstructFromBranch(branchEntries) {
    this.reset();
    if (!Array.isArray(branchEntries)) return;
    for (const entry of branchEntries) {
      if (entry?.type === "message" && entry?.message?.role === "assistant") {
        this.recordUsage(entry.message.usage);
      }
    }
  }

  get totalPromptTokens() {
    return this.uncachedInput + this.cacheRead + this.cacheWrite;
  }

  get cumulativeHitPct() {
    const total = this.totalPromptTokens;
    return total > 0 ? (this.cacheRead / total) * 100 : null;
  }

  /**
   * Formats a compact footer badge string (with optional Pi `theme.fg` coloring).
   * @param {{ fg?: (color: string, text: string) => string } | undefined} [theme]
   * @returns {string}
   */
  formatBadge(theme) {
    const paint = (color, text) => (theme && typeof theme.fg === "function" ? theme.fg(color, text) : text);
    const cum = this.cumulativeHitPct;
    if (cum === null || this.turns === 0) {
      return paint("dim", "cache --");
    }

    const cumStr = `${cum.toFixed(1)}%`;
    const turnStr = this.lastTurnHitPct !== null ? `${this.lastTurnHitPct.toFixed(0)}%` : "--";
    const raw = this.turns === 1
      ? `cache ${cumStr} (t1)`
      : `cache ${cumStr} (last ${turnStr})`;

    if (this.turns === 1 && cum < 20) {
      return paint("dim", raw);
    }
    if (cum >= 80) {
      return paint("success", raw);
    }
    if (cum >= 50) {
      return paint("accent", raw);
    }
    return paint("warning", raw);
  }

  formatDetailedSummary() {
    const cum = this.cumulativeHitPct;
    if (cum === null) {
      return "cache: no assistant turns recorded yet";
    }
    return `cache: ${cum.toFixed(2)}% cumulative (${this.cacheRead.toLocaleString()} cached / ${this.totalPromptTokens.toLocaleString()} total prompt tok across ${this.turns} turns; last turn ${(this.lastTurnHitPct ?? 0).toFixed(1)}%)`;
  }
}
