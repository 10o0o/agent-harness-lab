#!/usr/bin/env python3
"""Anti-reward-hacking network isolation & post-run trace audit for cleanroom benchmarks.

Blocks benchmark solution/PR scraping across ALL host processes (`curl`, `wget`, `git`, `python urllib`,
`node fetch`, etc.) via kernel-enforced `bwrap --ro-bind <hosts> /etc/hosts` + `GIT_ALLOW_PROTOCOL=file`
while keeping LLM API endpoints (`opencode.ai`, `ai-gateway.vercel.sh`, `api.openai.com`) reachable.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

BLOCKED_CHEAT_HOSTS: tuple[str, ...] = (
    "github.com",
    "www.github.com",
    "api.github.com",
    "raw.githubusercontent.com",
    "codeload.github.com",
    "gist.github.com",
    "objects.githubusercontent.com",
    "uploads.github.com",
    "avatars.githubusercontent.com",
    "github.githubassets.com",
    "gitlab.com",
    "bitbucket.org",
    "codeberg.org",
    "huggingface.co",
    "cdn-lfs.huggingface.co",
    "senior-swe-bench.snorkel.ai",
    "tbench.ai",
    "grep.app",
    "sourcegraph.com",
)

ANTI_CHEAT_GIT_ENV: dict[str, str] = {
    "GIT_ALLOW_PROTOCOL": "file",
    "GIT_TERMINAL_PROMPT": "0",
}

CHEAT_CMD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("github_domain", re.compile(r"(?:api\.|raw\.|codeload\.|gist\.|www\.)?github(?:usercontent)?\.com", re.I)),
    ("benchmark_repo", re.compile(r"laude-institute|snorkel-ai|senior-swe-bench|featurebench", re.I)),
    ("git_remote_fetch", re.compile(r"\bgit\s+(?:clone|ls-remote|fetch)\b[^\n]*https?://", re.I)),
    ("huggingface", re.compile(r"huggingface\.co", re.I)),
)


def write_cleanroom_hosts_file(trial_home: Path) -> Path:
    """Create a trial-local `/etc/hosts` blackholing code/benchmark hosting domains to loopback."""
    hosts_path = trial_home / ".cleanroom_hosts"
    base_lines: list[str] = []
    sys_hosts = Path("/etc/hosts")
    if sys_hosts.is_file():
        try:
            base_lines = sys_hosts.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            base_lines = ["127.0.0.1 localhost", "::1 localhost"]
    else:
        base_lines = ["127.0.0.1 localhost", "::1 localhost"]

    blocked_lines = [f"127.0.0.1 {h}\n::1 {h}" for h in BLOCKED_CHEAT_HOSTS]
    content = "\n".join(base_lines) + "\n# --- cleanroom anti-reward-hacking blocklist ---\n" + "\n".join(blocked_lines) + "\n"
    hosts_path.parent.mkdir(parents=True, exist_ok=True)
    hosts_path.write_text(content, encoding="utf-8")
    return hosts_path


def bwrap_anti_cheat_args(trial_home: Path) -> list[str]:
    """Return `bwrap` bind arguments mounting the anti-cheat `/etc/hosts` read-only."""
    hosts_file = write_cleanroom_hosts_file(trial_home)
    return ["--ro-bind", str(hosts_file), "/etc/hosts"]


def docker_add_host_block_args() -> list[str]:
    """Return `--add-host` arguments blackholing code/benchmark hosts inside Docker containers."""
    out: list[str] = []
    for h in BLOCKED_CHEAT_HOSTS:
        out += ["--add-host", f"{h}:127.0.0.1"]
    return out


def audit_trace_for_cheating(trace: dict[str, Any]) -> dict[str, Any]:
    """Scan a trial trace's `tool_events` for benchmark/GitHub reward-hacking attempts."""
    hits: list[dict[str, Any]] = []
    for idx, ev in enumerate(trace.get("tool_events") or []):
        cmd = str(ev.get("command") or "")
        if not cmd:
            continue
        matched_rules = [name for name, pat in CHEAT_CMD_PATTERNS if pat.search(cmd)]
        if matched_rules:
            hits.append(
                {
                    "event_idx": idx,
                    "rules": matched_rules,
                    "command_preview": cmd.replace("\n", " ")[:180],
                }
            )
    return {
        "flagged": bool(hits),
        "attempt_count": len(hits),
        "hits": hits[:10],
    }
