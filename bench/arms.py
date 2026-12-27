#!/usr/bin/env python3
"""4-Arm isolated $HOME preparation and bubblewrap cleanroom sandbox builder.

Experimental Arms:
1. `vanilla-frontier`: Stock OpenCode `build` + pinned frontier model (safety guard only).
2. `vanilla-flash`: Stock OpenCode `build` + pinned cheap Flash model (safety guard only).
3. `heavy-harness`: Pre-diet `dotfiles` (`2445b54`, 21 gate modules + Python guard) `orchestrator`.
4. `thin-harness`: Final `dotfiles` (`HEAD` / `39ee7f3`, 6 Thin Gate modules + Node ESM guard) `orchestrator`.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
from dataclasses import dataclass
from pathlib import Path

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

HEAVY_COMMIT_DEFAULT = "2445b54"


@dataclass(frozen=True)
class ArmSpec:
    name: str
    agent: str
    model: str
    description: str


def build_arm_specs(
    frontier_model: str = "claude-agent/sonnet#medium",
    flash_model: str = "opencode-go/deepseek-v4.1-flash#high",
    heavy_commit: str = HEAVY_COMMIT_DEFAULT,
) -> dict[str, ArmSpec]:
    return {
        "vanilla-frontier": ArmSpec(
            name="vanilla-frontier",
            agent="build",
            model=frontier_model,
            description=f"순정 OpenCode build 단일 프론티어({frontier_model}, 보안 가드·정책만 유지)",
        ),
        "vanilla-flash": ArmSpec(
            name="vanilla-flash",
            agent="build",
            model=flash_model,
            description=f"순정 OpenCode build 단일 저가 모델({flash_model}, 보안 가드·정책만 유지)",
        ),
        "heavy-harness": ArmSpec(
            name="heavy-harness",
            agent="orchestrator",
            model=frontier_model,
            description=f"대수술 전 중량 하네스(dotfiles@{heavy_commit}, 21개 게이트·Python 자식 가드·승인 원장)",
        ),
        "thin-harness": ArmSpec(
            name="thin-harness",
            agent="orchestrator",
            model=frontier_model,
            description="대수술 후 완성형 Thin Harness(6모듈 Thin Gate·0ms Node ESM 가드·병렬 Worktree·edit-lint/stuck-detector)",
        ),
    }


def _extract_commit_tree(dotfiles_repo: Path, commit: str, dest: Path) -> None:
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


def _write_agy_shim(home: Path) -> None:
    local_bin = home / ".local/bin"
    local_bin.mkdir(parents=True, exist_ok=True)
    shim = local_bin / "agy"
    shim.write_text(
        "#!/usr/bin/env bash\necho 'benchmark cleanroom: agy unavailable' >&2\nexit 127\n",
        encoding="utf-8",
    )
    shim.chmod(0o755)


def _pin_router_and_trim_quota_plugin(home: Path) -> None:
    """Disable time-of-day peak provider swap and quota polling during controlled benchmarks."""
    router_cfg_path = home / ".config/opencode/local-plugins/opencode-peak-router/config.json"
    if router_cfg_path.is_file():
        cfg = json.loads(router_cfg_path.read_text(encoding="utf-8"))
        cfg["enabled"] = False
        router_cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    oc_path = home / ".config/opencode/opencode.json"
    if oc_path.is_file():
        oc = json.loads(oc_path.read_text(encoding="utf-8"))
        plugins = [
            p
            for p in oc.get("plugins", [])
            if "@slkiser/opencode-quota" not in json.dumps(p)
        ]
        oc["plugins"] = plugins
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
    providers.pop("vercel", None)
    vanilla_cfg = {
        "$schema": full_cfg.get("$schema", "https://opencode.ai/config.json"),
        "providers": providers,
        "policies": full_cfg.get("policies", []),
        "plugins": guard_plugins,
    }

    # Remove everything in home except .config/opencode/local-plugins/opencode-safety-guard
    # and .local/share/agent-guard (used by the Node ESM guard engine).
    for top in list(home.iterdir()):
        if top.name in {".config", ".local"}:
            continue
        if top.is_dir() and not top.is_symlink():
            shutil.rmtree(top)
        else:
            top.unlink()

    for cfg_child in list((home / ".config").iterdir()):
        if cfg_child.name != "opencode":
            if cfg_child.is_dir() and not cfg_child.is_symlink():
                shutil.rmtree(cfg_child)
            else:
                cfg_child.unlink()

    for oc_child in list(config_dir.iterdir()):
        if oc_child.name in {"local-plugins", "guard"}:
            continue
        if oc_child.is_dir() and not oc_child.is_symlink():
            shutil.rmtree(oc_child)
        else:
            oc_child.unlink()

    lp_dir = config_dir / "local-plugins"
    for lp_child in list(lp_dir.iterdir()):
        if lp_child.name != "opencode-safety-guard":
            if lp_child.is_dir() and not lp_child.is_symlink():
                shutil.rmtree(lp_child)
            else:
                lp_child.unlink()

    local_dir = home / ".local"
    if local_dir.exists():
        for l_child in list(local_dir.iterdir()):
            if l_child.name != "share":
                if l_child.is_dir() and not l_child.is_symlink():
                    shutil.rmtree(l_child)
                else:
                    l_child.unlink()
        share_dir = local_dir / "share"
        if share_dir.exists():
            for s_child in list(share_dir.iterdir()):
                if s_child.name != "agent-guard":
                    if s_child.is_dir() and not s_child.is_symlink():
                        shutil.rmtree(s_child)
                    else:
                        s_child.unlink()

    (config_dir / "opencode.json").write_text(
        json.dumps(vanilla_cfg, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def prepare_arm_home(
    arm_name: str,
    target_home: Path,
    dotfiles_repo: Path,
    staging_cache_dir: Path,
    heavy_commit: str = HEAVY_COMMIT_DEFAULT,
) -> None:
    if target_home.exists():
        shutil.rmtree(target_home)
    target_home.mkdir(parents=True)

    if arm_name == "heavy-harness":
        heavy_checkout = staging_cache_dir / f"dotfiles-{heavy_commit}"
        _extract_commit_tree(dotfiles_repo, heavy_commit, heavy_checkout)
        _reconcile_dotfiles(heavy_checkout, target_home)
        _pin_router_and_trim_quota_plugin(target_home)
        _write_agy_shim(target_home)
        return

    _reconcile_dotfiles(dotfiles_repo, target_home)
    if arm_name == "thin-harness":
        _pin_router_and_trim_quota_plugin(target_home)
        _write_agy_shim(target_home)
        return

    if arm_name in {"vanilla-frontier", "vanilla-flash"}:
        _strip_to_vanilla(target_home)
        _write_agy_shim(target_home)
        return

    raise ValueError(f"Unknown arm: {arm_name}")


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
    run_root: Path,
    trial_home: Path,
    arm: ArmSpec,
    full_prompt: str,
) -> tuple[list[str], dict[str, str]]:
    """Build bubblewrap cleanroom command hiding host workspace/configs while allowing provider auth."""
    (trial_home / ".claude").mkdir(parents=True, exist_ok=True)
    (trial_home / ".local/share").mkdir(parents=True, exist_ok=True)
    (trial_home / ".local/state").mkdir(parents=True, exist_ok=True)
    (trial_home / ".cache").mkdir(parents=True, exist_ok=True)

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

    # Ephemeral read-only mount of Claude SDK credentials into trial_home (never copied to disk)
    if CLAUDE_CREDS.is_file():
        mount_creds = trial_home / ".claude/.credentials.json"
        mount_creds.touch()
        args += ["--ro-bind", str(CLAUDE_CREDS), str(mount_creds)]
    if CLAUDE_JSON.is_file():
        mount_cjson = trial_home / ".claude.json"
        mount_cjson.touch()
        args += ["--ro-bind", str(CLAUDE_JSON), str(mount_cjson)]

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

    cmd = args + [
        str(OPENCODE_BIN),
        "--standalone",
        "run",
        "--format",
        "json",
        "--model",
        arm.model,
        "--agent",
        arm.agent,
        "--auto",
        "--archived",
        full_prompt,
    ]
    return cmd, env
