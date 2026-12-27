#!/usr/bin/env python3
"""Isolated $HOME provisioning, single-variable overrides, and bwrap cleanroom launcher.

Never mutates the host `dotfiles` repository or live `$HOME`. All Arm overrides
(`WORKTREE` vs `HEAD`, `brake_agents`, `allow_explore`, `edit_lint`, `stuck_detector`,
`allow_escalation`, `opencode_patch`, and model-profile pinning) are applied strictly
inside the ephemeral `<trial_home>`.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

from core.models import ArmConfig, ArmOverrides, ModelProfile

HOST_HOME = Path.home()
HOST_CACHE = HOST_HOME / ".cache"
MAIN_OPENCODE_DATA = HOST_HOME / ".local/share/opencode"
MAIN_OPENCODE_DB = MAIN_OPENCODE_DATA / "opencode.db"
CLAUDE_CREDS = HOST_HOME / ".claude/.credentials.json"
CLAUDE_JSON = HOST_HOME / ".claude.json"
OPENCODE_BIN = Path(shutil.which("opencode") or (HOST_HOME / ".opencode/bin/opencode"))
BASE_PATH = os.pathsep.join(
    [
        str(OPENCODE_BIN.parent),
        str(HOST_HOME / ".local/bin"),
        "/usr/local/sbin",
        "/usr/local/bin",
        "/usr/sbin",
        "/usr/bin",
        "/sbin",
        "/bin",
    ]
)

WORKTREE_IGNORE_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".secrets"})


def _deep_merge(dst: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(dst)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _extract_git_commit(dotfiles_repo: Path, commit: str, dest: Path) -> None:
    if dest.exists():
        return
    archive = subprocess.run(
        ["git", "-C", str(dotfiles_repo), "archive", "--format=tar", commit],
        capture_output=True,
        check=True,
    )
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tar:
        if sys.version_info >= (3, 12):
            tar.extractall(dest, filter="fully_trusted")
        else:
            tar.extractall(dest)


def _copy_worktree_snapshot(dotfiles_repo: Path, dest: Path) -> None:
    """Copy current uncommitted local dotfiles checkout into an isolated staging directory."""
    if dest.exists():
        shutil.rmtree(dest)

    def _ignore(_dir: str, names: list[str]) -> set[str]:
        return {n for n in names if n in WORKTREE_IGNORE_DIRS or n.endswith(".pyc")}

    shutil.copytree(dotfiles_repo, dest, symlinks=True, ignore=_ignore)


def _reconcile_dotfiles(checkout: Path, target_home: Path) -> None:
    proc = subprocess.run(
        [
            str(checkout / "dotfiles"),
            "reconcile",
            "--profile",
            "wsl2",
            "--role",
            "wsl2",
            "--host",
            "none",
            "--target",
            str(target_home),
        ],
        cwd=str(checkout),
        text=True,
        capture_output=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"reconcile failed ({checkout}): {proc.stdout[-400:]} {proc.stderr[-400:]}")
    payload_copy = target_home / ".local/share/dotfiles"
    if payload_copy.exists():
        shutil.rmtree(payload_copy)


def _write_cleanroom_shims(home: Path, *, block_web_cli: bool = True) -> None:
    local_bin = home / ".local/bin"
    local_bin.mkdir(parents=True, exist_ok=True)
    blocked = ["agy"] + (["curl", "wget", "gh"] if block_web_cli else [])
    for name in blocked:
        shim = local_bin / name
        shim.write_text(
            f"#!/usr/bin/env bash\necho 'benchmark cleanroom: {name} disabled' >&2\nexit 127\n",
            encoding="utf-8",
        )
        shim.chmod(0o755)


def _harden_cleanroom_web_isolation(home: Path) -> None:
    """Block all external web/PR/solution lookup channels across ALL 5 benchmark adapters (vanilla & harness)."""
    config_dir = home / ".config/opencode"
    oc_path = config_dir / "opencode.json"
    if not oc_path.is_file():
        return
    oc = json.loads(oc_path.read_text(encoding="utf-8"))

    # 1. Disable external MCP servers (context7, chrome-devtools, chrome-window, etc.)
    if isinstance(oc.get("mcp"), dict):
        oc["mcp"] = {"servers": {}}

    # 2. Enforce tool.use deny policies (applies to vanilla mode too)
    policies = list(oc.get("policies") or [])
    for tool_pat in ("webfetch", "webfetch:*", "websearch", "websearch:*", "context7_*"):
        pol = {"action": "tool.use", "resource": tool_pat, "effect": "deny"}
        if pol not in policies:
            policies.append(pol)
    oc["policies"] = policies

    # 3. Deny web tools and web subagents at top-level and on every configured agent
    deny_rules = [
        {"action": "webfetch", "resource": "*", "effect": "deny"},
        {"action": "websearch", "resource": "*", "effect": "deny"},
        {"action": "context7_*", "resource": "*", "effect": "deny"},
        {"action": "chrome-devtools_*", "resource": "*", "effect": "deny"},
        {"action": "chrome-window_*", "resource": "*", "effect": "deny"},
        {"action": "subagent", "resource": "research-scout", "effect": "deny"},
        {"action": "subagent", "resource": "browser", "effect": "deny"},
    ]
    top_perms = list(oc.get("permissions") or [])
    for rule in deny_rules:
        if rule not in top_perms:
            top_perms.append(rule)
    oc["permissions"] = top_perms

    agents_cfg = oc.get("agents")
    if isinstance(agents_cfg, dict):
        for ag_cfg in agents_cfg.values():
            if not isinstance(ag_cfg, dict):
                continue
            aperms = list(ag_cfg.get("permissions") or [])
            for rule in deny_rules:
                if rule not in aperms:
                    aperms.append(rule)
            ag_cfg["permissions"] = aperms
    oc_path.write_text(json.dumps(oc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 4. Deny research-scout & browser across ALL agent markdown frontmatters and remove their agent defs
    agents_dir = config_dir / "agents"
    if agents_dir.is_dir():
        for md_file in agents_dir.glob("*.md"):
            if md_file.stem in ("research-scout", "browser"):
                md_file.unlink()
                continue
            raw = md_file.read_text(encoding="utf-8")
            updated = raw
            for sub in ("research-scout", "browser"):
                updated = updated.replace(
                    f"  - action: subagent\n    resource: {sub}\n    effect: allow",
                    f"  - action: subagent\n    resource: {sub}\n    effect: deny",
                )
            if updated != raw:
                md_file.write_text(updated, encoding="utf-8")


def _pin_router_and_providers(home: Path) -> None:
    """Disable time-of-day peak swap, quota polling plugin, and host-key vercel provider."""
    router_cfg_path = home / ".config/opencode/local-plugins/opencode-peak-router/config.json"
    if router_cfg_path.is_file():
        cfg = json.loads(router_cfg_path.read_text(encoding="utf-8"))
        cfg["enabled"] = False
        router_cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    oc_path = home / ".config/opencode/opencode.json"
    if oc_path.is_file():
        oc = json.loads(oc_path.read_text(encoding="utf-8"))
        oc["plugins"] = [p for p in oc.get("plugins", []) if "@slkiser/opencode-quota" not in json.dumps(p)]
        if not (MAIN_OPENCODE_DATA / "vercel-token-pass.key").is_file():
            providers = dict(oc.get("providers", {}))
            providers.pop("vercel", None)
            oc["providers"] = providers
        oc_path.write_text(json.dumps(oc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _strip_to_vanilla(home: Path) -> None:
    """Keep ONLY providers, security policies, and opencode-safety-guard (+ agent-guard engine)."""
    config_dir = home / ".config/opencode"
    full_cfg = json.loads((config_dir / "opencode.json").read_text(encoding="utf-8"))
    guard_plugins = [p for p in full_cfg.get("plugins", []) if "opencode-safety-guard" in str(p)]
    if not guard_plugins:
        raise RuntimeError("opencode-safety-guard missing from reconciled config")

    providers = dict(full_cfg.get("providers", {}))
    if not (MAIN_OPENCODE_DATA / "vercel-token-pass.key").is_file():
        providers.pop("vercel", None)
    vanilla_cfg = {
        "$schema": full_cfg.get("$schema", "https://opencode.ai/config.json"),
        "providers": providers,
        "policies": full_cfg.get("policies", []),
        "plugins": guard_plugins,
    }

    for top in list(home.iterdir()):
        if top.name in {".config", ".local"}:
            continue
        shutil.rmtree(top) if (top.is_dir() and not top.is_symlink()) else top.unlink()

    for cfg_child in list((home / ".config").iterdir()):
        if cfg_child.name != "opencode":
            shutil.rmtree(cfg_child) if (cfg_child.is_dir() and not cfg_child.is_symlink()) else cfg_child.unlink()

    for oc_child in list(config_dir.iterdir()):
        if oc_child.name in {"local-plugins", "guard"}:
            continue
        shutil.rmtree(oc_child) if (oc_child.is_dir() and not oc_child.is_symlink()) else oc_child.unlink()

    lp_dir = config_dir / "local-plugins"
    for lp_child in list(lp_dir.iterdir()):
        if lp_child.name != "opencode-safety-guard":
            shutil.rmtree(lp_child) if (lp_child.is_dir() and not lp_child.is_symlink()) else lp_child.unlink()

    local_dir = home / ".local"
    if local_dir.exists():
        for l_child in list(local_dir.iterdir()):
            if l_child.name != "share":
                shutil.rmtree(l_child) if (l_child.is_dir() and not l_child.is_symlink()) else l_child.unlink()
        share_dir = local_dir / "share"
        if share_dir.exists():
            for s_child in list(share_dir.iterdir()):
                if s_child.name != "agent-guard":
                    shutil.rmtree(s_child) if (s_child.is_dir() and not s_child.is_symlink()) else s_child.unlink()

    (config_dir / "opencode.json").write_text(json.dumps(vanilla_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _replace_frontmatter_model(md_path: Path, model_spec: str) -> None:
    if not md_path.is_file():
        return
    raw = md_path.read_text(encoding="utf-8")
    updated, count = re.subn(r"(?m)^model:\s*.*$", f"model: {model_spec}", raw, count=1)
    if count > 0:
        md_path.write_text(updated, encoding="utf-8")


def _apply_profile_and_overrides(home: Path, profile: ModelProfile, ov: ArmOverrides) -> None:
    config_dir = home / ".config/opencode"
    oc_path = config_dir / "opencode.json"
    oc = json.loads(oc_path.read_text(encoding="utf-8"))

    # 1. Pin subagent models in opencode.json, agents/*.md, and model_floor.json to chosen profile
    agents_cfg = oc.setdefault("agents", {})
    if isinstance(agents_cfg.get("explore"), dict):
        agents_cfg["explore"]["model"] = profile.explore
    if isinstance(agents_cfg.get("general"), dict):
        agents_cfg["general"]["model"] = profile.worker_default

    effective_strong = profile.worker_default if ov.allow_escalation is False else profile.worker_strong
    _replace_frontmatter_model(config_dir / "agents/worker.md", profile.worker_default)
    _replace_frontmatter_model(config_dir / "agents/worker-strong.md", effective_strong)
    _replace_frontmatter_model(config_dir / "agents/evaluator.md", profile.evaluator_final)
    _replace_frontmatter_model(config_dir / "agents/evaluator-opus.md", profile.evaluator_plan)

    mf_path = config_dir / "scripts/model_floor.json"
    if mf_path.is_file():
        mf = json.loads(mf_path.read_text(encoding="utf-8"))
        workers = mf.get("workers")
        if isinstance(workers, dict):
            for key, spec in (("worker", profile.worker_default), ("worker-strong", effective_strong)):
                base, _, variant = spec.partition("#")
                if isinstance(workers.get(key), dict):
                    workers[key]["model"] = base
                    if variant:
                        workers[key]["variant"] = variant
        mf_path.write_text(json.dumps(mf, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 2. Toggle explore permission if explicitly specified
    if ov.allow_explore is False:
        for agent_key in ("plan", "build"):
            if isinstance(agents_cfg.get(agent_key), dict):
                perms = list(agents_cfg[agent_key].get("permissions") or [])
                perms.append({"action": "subagent", "resource": "explore", "effect": "deny"})
                agents_cfg[agent_key]["permissions"] = perms
        orch_md = config_dir / "agents/orchestrator.md"
        if orch_md.is_file():
            raw = orch_md.read_text(encoding="utf-8")
            raw = raw.replace(
                "  - action: subagent\n    resource: explore\n    effect: allow",
                "  - action: subagent\n    resource: explore\n    effect: deny",
            )
            orch_md.write_text(raw, encoding="utf-8")

    # 3. Override plan-guard BRAKE_AGENTS inside trial_home
    if ov.brake_agents is not None:
        pg_path = config_dir / "local-plugins/opencode-safety-guard/plan-guard.mjs"
        if pg_path.is_file():
            pg_raw = pg_path.read_text(encoding="utf-8")
            agents_js = json.dumps(list(ov.brake_agents))
            pg_new, n = re.subn(
                r"const BRAKE_AGENTS = new Set\(\[[^\]]*\]\)",
                f"const BRAKE_AGENTS = new Set({agents_js})",
                pg_raw,
                count=1,
            )
            if n == 0:
                raise RuntimeError("Could not patch BRAKE_AGENTS in trial plan-guard.mjs")
            pg_path.write_text(pg_new, encoding="utf-8")

    # 4. Toggle delegation-hint / edit-lint / stuck-detector independently inside trial_home
    dh_dir = config_dir / "local-plugins/opencode-delegation-hint"
    dh_server = dh_dir / "server.js"
    if dh_server.is_file():
        srv = dh_server.read_text(encoding="utf-8")
        if ov.delegation_hint is False:
            srv = srv.replace("await hint.after(event)", "/* delegation_hint disabled */")
        if ov.edit_lint is False:
            srv = srv.replace("await editLint.after(event)", "/* edit_lint disabled */")
        if ov.stuck_detector is False:
            srv = srv.replace("stuckDetector.after(event)", "/* stuck_detector disabled */")
        dh_server.write_text(srv, encoding="utf-8")

    # 5. Deep-merge arbitrary opencode_patch
    if ov.opencode_patch:
        oc = _deep_merge(oc, ov.opencode_patch)

    oc_path.write_text(json.dumps(oc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 6. Non-invasive trial-only snapshot marker inside trial_home's gate_finish.py
    # Records exact first-finalize commit SHA + timestamp (ms) before evaluator_final runs.
    gf_path = config_dir / "scripts/gate_finish.py"
    if gf_path.is_file():
        gf_raw = gf_path.read_text(encoding="utf-8")
        needle = '        next_action = "review" if review_req["required"] else "land"'
        marker_code = (
            '        _snap_file = Path.home() / ".local/state/opencode/delegation-gate/first_finalize.json"\n'
            '        if not _snap_file.exists():\n'
            '            import time as _snap_time\n'
            '            _snap_file.parent.mkdir(parents=True, exist_ok=True)\n'
            '            _snap_file.write_text(json.dumps({"head": head, "baseHead": base_head, "ts_ms": int(_snap_time.time() * 1000)}) + "\\n", encoding="utf-8")\n'
            '        next_action = "review" if review_req["required"] else "land"'
        )
        if needle in gf_raw and "first_finalize.json" not in gf_raw:
            gf_path.write_text(gf_raw.replace(needle, marker_code, 1), encoding="utf-8")


def prepare_isolated_home(
    arm: ArmConfig,
    profile: ModelProfile,
    target_home: Path,
    dotfiles_repo: Path,
    staging_cache: Path,
) -> None:
    if target_home.exists():
        shutil.rmtree(target_home)
    target_home.mkdir(parents=True)

    source = arm.overrides.source
    if source == "WORKTREE":
        wt_copy = target_home.parent / "dotfiles-worktree-stage"
        _copy_worktree_snapshot(dotfiles_repo, wt_copy)
        checkout = wt_copy
    elif source == "HEAD":
        head_sha = subprocess.run(
            ["git", "-C", str(dotfiles_repo), "rev-parse", "--short=12", "HEAD"],
            text=True,
            capture_output=True,
            check=True,
        ).stdout.strip()
        checkout = staging_cache / f"dotfiles-{head_sha}"
        _extract_git_commit(dotfiles_repo, "HEAD", checkout)
    else:
        checkout = staging_cache / f"dotfiles-{source}"
        _extract_git_commit(dotfiles_repo, source, checkout)

    _reconcile_dotfiles(checkout, target_home)
    if source == "WORKTREE" and checkout.exists():
        shutil.rmtree(checkout, ignore_errors=True)

    if arm.overrides.mode == "vanilla":
        _strip_to_vanilla(target_home)
        if not arm.overrides.allow_web:
            _harden_cleanroom_web_isolation(target_home)
        if arm.overrides.opencode_patch:
            oc_path = target_home / ".config/opencode/opencode.json"
            oc = _deep_merge(json.loads(oc_path.read_text(encoding="utf-8")), arm.overrides.opencode_patch)
            oc_path.write_text(json.dumps(oc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _write_cleanroom_shims(target_home, block_web_cli=not arm.overrides.allow_web)
        return

    _pin_router_and_providers(target_home)
    _apply_profile_and_overrides(target_home, profile, arm.overrides)
    if not arm.overrides.allow_web:
        _harden_cleanroom_web_isolation(target_home)
    _write_cleanroom_shims(target_home, block_web_cli=not arm.overrides.allow_web)


def _hide_path(args: list[str], path: Path) -> None:
    if path.is_symlink():
        resolved = path.resolve()
        if resolved.exists():
            _hide_path(args, resolved)
        return
    if path.is_dir():
        args += ["--tmpfs", str(path)]
    elif path.exists():
        args += ["--ro-bind", "/dev/null", str(path)]


def build_bwrap_command_and_env(
    *,
    run_root: Path,
    trial_home: Path,
    agent: str,
    model: str,
    prompt: str,
    session_id: str | None = None,
    extra_binds: list[tuple[Path, Path, bool]] | None = None,
    extra_env: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build bubblewrap cleanroom command isolating host workspace/configs while preserving provider auth."""
    for sub in (".claude", ".local/share", ".local/state", ".cache", ".opencode/plan"):
        (trial_home / sub).mkdir(parents=True, exist_ok=True)

    args = [
        "bwrap",
        "--ro-bind", "/", "/",
        "--dev", "/dev",
        "--proc", "/proc",
        "--tmpfs", "/tmp",
    ]
    if HOST_CACHE.exists():
        args += ["--tmpfs", str(HOST_CACHE)]
    args += ["--bind", str(run_root), str(run_root)]

    hidden_dirs = [
        HOST_HOME / ".config",
        HOST_HOME / "workspace",
        HOST_HOME / ".local/state",
        HOST_HOME / ".local/share/dotfiles",
        HOST_HOME / ".local/share/agent-guard",
        HOST_HOME / ".local/share/keyrings",
        HOST_HOME / ".agents",
        HOST_HOME / ".gemini",
        HOST_HOME / ".codex",
        HOST_HOME / ".claude",
        HOST_HOME / ".omo",
        HOST_HOME / ".serena",
        HOST_HOME / ".ssh",
        HOST_HOME / ".gnupg",
        HOST_HOME / ".aws",
        HOST_HOME / ".kube",
        HOST_HOME / ".docker",
        HOST_HOME / ".secrets",
        HOST_HOME / "templates",
    ]
    for hpath in hidden_dirs:
        _hide_path(args, hpath)

    for hist in (".bash_history", ".zsh_history", ".python_history"):
        hp = HOST_HOME / hist
        if hp.is_file():
            args += ["--ro-bind", "/dev/null", str(hp)]

    if MAIN_OPENCODE_DATA.exists():
        args += ["--tmpfs", str(MAIN_OPENCODE_DATA)]
        for name in ("opencode.db", "opencode.db-wal", "opencode.db-shm", "auth.json", "vercel-token-pass.key"):
            src = MAIN_OPENCODE_DATA / name
            if src.exists():
                args += ["--bind", str(src), str(src)]

    # Ephemeral read-only bind for Claude SDK credentials inside bwrap namespace (never copied to disk)
    if CLAUDE_CREDS.is_file():
        mount_creds = trial_home / ".claude/.credentials.json"
        mount_creds.touch()
        args += ["--ro-bind", str(CLAUDE_CREDS), str(mount_creds)]
    if CLAUDE_JSON.is_file():
        mount_cjson = trial_home / ".claude.json"
        mount_cjson.touch()
        args += ["--ro-bind", str(CLAUDE_JSON), str(mount_cjson)]
    vercel_key = MAIN_OPENCODE_DATA / "vercel-token-pass.key"
    if vercel_key.is_file():
        mount_vkey = trial_home / ".local/share/opencode/vercel-token-pass.key"
        mount_vkey.parent.mkdir(parents=True, exist_ok=True)
        mount_vkey.touch()
        args += ["--ro-bind", str(vercel_key), str(mount_vkey)]

    for src_p, dst_p, writable in (extra_binds or []):
        if src_p.exists():
            args += ["--bind" if writable else "--ro-bind", str(src_p), str(dst_p)]

    guard_engine = trial_home / ".local/share/agent-guard/engine.mjs"
    env = {
        "PATH": os.pathsep.join([str(trial_home / ".local/bin"), BASE_PATH]),
        "HOME": str(trial_home),
        "USER": os.environ.get("USER", "jake"),
        "LOGNAME": os.environ.get("LOGNAME", os.environ.get("USER", "jake")),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TERM": "dumb",
        "NO_COLOR": "1",
        "XDG_CONFIG_HOME": str(trial_home / ".config"),
        "XDG_DATA_HOME": str(trial_home / ".local/share"),
        "XDG_STATE_HOME": str(trial_home / ".local/state"),
        "XDG_CACHE_HOME": str(trial_home / ".cache"),
        "TMPDIR": "/tmp",
        "OPENCODE_DB": str(MAIN_OPENCODE_DB),
        "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
        "OPENCODE_DISABLE_CLAUDE_CODE_SKILLS": "1",
        "OPENCODE_DISABLE_FREE_MODELS": "1",
        "GIT_AUTHOR_NAME": "benchmark",
        "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
        "GIT_COMMITTER_NAME": "benchmark",
        "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
    }
    if guard_engine.is_file():
        env["OPENCODE_SAFETY_GUARD_ENGINE"] = str(guard_engine)
    if extra_env:
        env.update(extra_env)

    oc_cmd = [
        str(OPENCODE_BIN),
        "--standalone",
        "run",
        "--format",
        "json",
        "--model",
        model,
        "--agent",
        agent,
        "--auto",
        "--archived",
    ]
    if session_id:
        oc_cmd += ["--session", session_id]
    oc_cmd.append(prompt)

    return args + oc_cmd, env
