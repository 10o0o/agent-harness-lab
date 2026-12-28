#!/usr/bin/env python3
"""Shared dataset adapter protocol, deterministic sampling, Docker helpers, and Unix socket command bridge."""

from __future__ import annotations

import json
import os
import random
import socket
import socketserver
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Literal, Protocol, TypeVar

from core.models import JudgeVerdict, SnapshotArtifact, TaskInstance, WorkspaceHandle

BENCH_CACHE_ROOT = Path.home() / ".cache" / "agent-harness-bench"
DATASETS_CACHE = BENCH_CACHE_ROOT / "datasets"
GIT_MIRRORS_CACHE = BENCH_CACHE_ROOT / "git-mirrors"
DEFAULT_SEED = 20261227

T = TypeVar("T")


class DatasetAdapter(Protocol):
    name: str
    description: str
    requires_docker: bool

    def load_tasks(
        self,
        preset: Literal["quick", "core", "full"] = "quick",
        limit: int | None = None,
        task_ids: list[str] | None = None,
    ) -> list[TaskInstance]: ...

    def prepare_workspace(
        self,
        task: TaskInstance,
        run_root: Path,
        trial_home: Path,
    ) -> WorkspaceHandle: ...

    def score_patch_or_workspace(
        self,
        task: TaskInstance,
        snapshot: SnapshotArtifact,
        scratch_parent: Path,
    ) -> JudgeVerdict: ...

    def doctor_check(self, check_docker: bool = False) -> dict[str, Any]: ...


def docker_info() -> tuple[bool, str]:
    """Return `(available, version_or_error)` for the host Docker daemon."""
    try:
        proc = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            text=True,
            capture_output=True,
            timeout=45,
            check=False,
        )
    except FileNotFoundError:
        return False, "docker binary not found"
    except subprocess.TimeoutExpired:
        return False, "docker info timed out"
    if proc.returncode == 0 and proc.stdout.strip():
        return True, proc.stdout.strip()
    return False, (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()[:200]


def init_git_repo(repo_dir: Path, message: str = "base snapshot") -> str:
    """Initialize a clean single-commit git repo with deterministic benchmark identity and return HEAD SHA."""
    git_env = dict(os.environ)
    git_env.update(
        {
            "GIT_AUTHOR_NAME": "benchmark",
            "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
            "GIT_COMMITTER_NAME": "benchmark",
            "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
        }
    )
    for cmd in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "config", "user.name", "benchmark"],
        ["git", "config", "user.email", "benchmark@example.invalid"],
        ["git", "add", "-A"],
        ["git", "commit", "-q", "--allow-empty", "-m", message],
    ):
        proc = subprocess.run(cmd, cwd=str(repo_dir), env=git_env, text=True, capture_output=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"{' '.join(cmd)} failed in {repo_dir}: {proc.stderr[:300]}")
    sha = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()
    return sha


def stratified_sample(
    buckets: dict[str, list[T]],
    total: int,
    *,
    seed: int = DEFAULT_SEED,
) -> list[T]:
    """Deterministically pick `total` items round-robin across sorted strata buckets."""
    rng = random.Random(seed)
    ordered_keys = sorted(k for k, v in buckets.items() if v)
    shuffled: dict[str, list[T]] = {}
    for k in ordered_keys:
        items = list(buckets[k])
        rng.shuffle(items)
        shuffled[k] = items

    picked: list[T] = []
    while len(picked) < total:
        progressed = False
        for k in ordered_keys:
            if shuffled[k]:
                picked.append(shuffled[k].pop(0))
                progressed = True
                if len(picked) >= total:
                    break
        if not progressed:
            break
    return picked


class SocketCommandBridge:
    """Host-side per-trial Unix domain socket proxy for scoped Docker execution without exposing docker.sock.

    The sandboxed agent inside `bwrap` only sees `<run_root>/<name>.sock` and a tiny shim in
    `<trial_home>/.local/bin/<tool_name>`. The host handler pins the exact Docker container or
    fixed test command, preventing container escape or daemon access.
    """

    def __init__(self, sock_path: Path, handler: Callable[[list[str]], tuple[int, str, str]]) -> None:
        self._extra_bind: tuple[Path, Path, bool] | None = None
        if len(str(sock_path).encode("utf-8")) >= 100:
            import secrets
            short = Path(f"/tmp/ab-{secrets.token_hex(6)}.sock")
            self.sock_path = short
            self._extra_bind = (short, short, True)
        else:
            self.sock_path = sock_path
        self._handler = handler
        if self.sock_path.exists():
            self.sock_path.unlink()
        self.sock_path.parent.mkdir(parents=True, exist_ok=True)

        parent = self

        class _ReqHandler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                raw = self.rfile.readline(1024 * 1024)
                if not raw:
                    return
                try:
                    req = json.loads(raw.decode("utf-8"))
                    argv = [str(x) for x in (req.get("argv") or [])]
                    rc, out, err = parent._handler(argv)
                    resp = {"rc": int(rc), "stdout": out, "stderr": err}
                except Exception as exc:
                    resp = {"rc": 1, "stdout": "", "stderr": f"bridge error: {exc}\n"}
                payload = (json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8")
                try:
                    self.wfile.write(payload)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

        class _Server(socketserver.ThreadingUnixStreamServer):
            allow_reuse_address = True
            daemon_threads = True

        self._server = _Server(str(self.sock_path), _ReqHandler)
        os.chmod(self.sock_path, 0o600)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def extra_binds(self) -> list[tuple[Path, Path, bool]]:
        return [self._extra_bind] if self._extra_bind else []

    def close(self) -> None:
        try:
            self._server.shutdown()
            self._server.server_close()
        except Exception:
            pass
        try:
            if self.sock_path.exists():
                self.sock_path.unlink()
        except OSError:
            pass


def write_bridge_shim(bin_path: Path, sock_path: Path) -> None:
    """Write an executable Python CLI shim into `<trial_home>/.local/bin/` speaking to `SocketCommandBridge`."""
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    script = f"""#!/usr/bin/env python3
import json
import socket
import sys

SOCK_PATH = {json.dumps(str(sock_path))}

def main() -> int:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(300.0)
    try:
        s.connect(SOCK_PATH)
        payload = (json.dumps({{"argv": sys.argv[1:]}}) + "\\n").encode("utf-8")
        s.sendall(payload)
        chunks = []
        while True:
            buf = s.recv(65536)
            if not buf:
                break
            chunks.append(buf)
            if b"\\n" in buf:
                break
        resp = json.loads(b"".join(chunks).decode("utf-8"))
    except Exception as exc:
        sys.stderr.write(f"bridge client error: {{exc}}\\n")
        return 125
    finally:
        s.close()
    if resp.get("stdout"):
        sys.stdout.write(resp["stdout"])
    if resp.get("stderr"):
        sys.stderr.write(resp["stderr"])
    return int(resp.get("rc", 1))

if __name__ == "__main__":
    sys.exit(main())
"""
    bin_path.write_text(script, encoding="utf-8")
    bin_path.chmod(0o755)
