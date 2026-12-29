use harness_protocol::{HarnessConfig, ModelRef};
use harness_tools::RepoMapCache;
use std::path::Path;

/// Builds a frozen, ultra-lean (<1k tok) system prompt proven by `pi-lean v1.5` (1,118 trials)
/// to cut Turn-1 input tokens by 76% while preserving 93%+ KV-Cache hit rate across turns.
pub fn build_system_prompt(
    cwd: &Path,
    model: &ModelRef,
    cfg: &HarnessConfig,
    repo_map_cache: &mut RepoMapCache,
) -> String {
    let is_codex = model.is_codex_grammar_model();
    let bash_line = if cfg.async_bash.enabled {
        format!(
            "- Long failing `bash` outputs are sliced to 1/3 head + 2/3 tail (passing `exit=0` test logs keep the final {} summary lines) with full log paths. Commands running >{}s continue in background and auto-push completion output into context — continue independent work without polling.",
            cfg.output_slicer.pass_quiet_tail_lines,
            cfg.async_bash.detach_floor_ms / 1000
        )
    } else {
        format!(
            "- Long failing `bash` outputs are sliced to 1/3 head + 2/3 tail (and passing `exit=0` test logs to the final {} summary lines) with the full log path attached.",
            cfg.output_slicer.pass_quiet_tail_lines
        )
    };

    let verify_line = if is_codex {
        "- During iteration run narrow targeted tests for speed, then BEFORE finishing run the full affected test file(s)/module suite (not just a single `-k` filter) via `bash` and confirm exit code 0 with zero sibling regressions."
    } else {
        "- Run targeted test files/cases first rather than full test suites repeatedly; before finishing any code change, run the relevant test/build command via `bash` and confirm exit code 0."
    };

    let mut prompt = format!(
        "You are a concise, surgical coding agent operating in workspace `{}`.\n\
         Available tools: `read`, `grep`, `bash`, `apply_patch`.\n\n\
         <ah_rules>\n\
         - Work directly in a single session to preserve prompt cache: batch parallel `read`/`grep` calls in one turn (or use a single concise `bash` pipeline for compound read-only inspection), and batch related edits into multi-file `apply_patch`.\n\
         - Keep edits minimal and surgical: preserve existing public/package types, function signatures, and codebase call conventions unless the task explicitly asks to change them.\n\
         - `apply_patch` atomically updates/creates/deletes multiple files in one call and immediately reports `[fatal-syntax]` errors if any — avoid redundant re-reads after patching.\n\
         {bash_line}\n\
         {verify_line}\n\
         </ah_rules>",
        cwd.display()
    );

    if cfg.context.inject_cold_repo_map {
        let map = repo_map_cache.get_or_build(cwd, cfg.context.repo_map_max_entries);
        if !map.is_empty() {
            prompt.push_str("\n\n");
            prompt.push_str(&map);
        }
    }
    prompt
}
