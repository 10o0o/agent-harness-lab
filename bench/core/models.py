#!/usr/bin/env python3
"""Typed data models for the pluggable A/B benchmark framework."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class QuotaExhaustedError(RuntimeError):
    """Raised immediately when an upstream LLM provider rejects calls due to quota exhaustion."""

    def __init__(self, provider_hint: str, detail: str) -> None:
        super().__init__(f"Provider quota exhausted ({provider_hint}): {detail[:240]}")
        self.provider_hint = provider_hint
        self.detail = detail


@dataclass(frozen=True)
class ModelProfile:
    name: str
    description: str
    frontier_plan: str
    frontier_orchestrator: str
    frontier_build: str
    worker_default: str
    worker_strong: str
    explore: str
    evaluator_plan: str
    evaluator_final: str

    def resolve_role(self, role_ref: str) -> str:
        """Resolve symbolic model ref like `@frontier_build` or pass literal `provider/model#effort`."""
        if not role_ref.startswith("@"):
            return role_ref
        key = role_ref[1:]
        val = getattr(self, key, None)
        if not isinstance(val, str) or not val:
            raise ValueError(f"Unknown model role reference '{role_ref}' in profile '{self.name}'")
        return val


def load_model_profiles(path: Path | None = None) -> dict[str, ModelProfile]:
    p = path or (Path(__file__).resolve().parents[1] / "profiles.json")
    raw = json.loads(p.read_text(encoding="utf-8"))
    out: dict[str, ModelProfile] = {}
    for name, cfg in (raw.get("profiles") or {}).items():
        out[name] = ModelProfile(
            name=name,
            description=str(cfg.get("description", "")),
            frontier_plan=str(cfg["frontier_plan"]),
            frontier_orchestrator=str(cfg["frontier_orchestrator"]),
            frontier_build=str(cfg["frontier_build"]),
            worker_default=str(cfg["worker_default"]),
            worker_strong=str(cfg["worker_strong"]),
            explore=str(cfg["explore"]),
            evaluator_plan=str(cfg["evaluator_plan"]),
            evaluator_final=str(cfg["evaluator_final"]),
        )
    return out


@dataclass(frozen=True)
class ArmOverrides:
    mode: str = "harness"  # "vanilla" | "harness"
    source: str = "HEAD"  # "HEAD" | "WORKTREE" | "<commit>"
    brake_agents: tuple[str, ...] | None = None  # None = keep dotfiles default
    allow_explore: bool | None = None
    allow_general: bool | None = None
    general_read_only: bool = False
    subagent_routing_mode: str = "default"  # "default" | "s2_explore_direct_test" | "s3_explore_general_test"
    delegation_hint: bool | None = None
    edit_lint: bool | None = None
    stuck_detector: bool | None = None
    stuck_prompt_mode: str = "default"  # "default" | "build_hypothesis_pivot"
    preserve_runtime_limits: bool = True
    include_instructions: bool = True
    include_skills: bool = True
    include_subagent_schemas: bool = True
    spec_only: bool = False
    allow_escalation: bool | None = None
    plan_review: str = "off"  # "off" | "on"
    final_review: str = "policy"  # "off" | "on" | "policy"
    allow_web: bool = False  # Deny webfetch/websearch/research-scout/context7/curl/wget/gh by default
    opencode_patch: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> "ArmOverrides":
        d = raw or {}
        ba = d.get("brake_agents")
        brake_tuple = tuple(str(x) for x in ba) if isinstance(ba, list) else None
        return cls(
            mode=str(d.get("mode", "harness")),
            source=str(d.get("source", "HEAD")),
            brake_agents=brake_tuple,
            allow_explore=d.get("allow_explore"),
            allow_general=d.get("allow_general"),
            general_read_only=bool(d.get("general_read_only", False)),
            subagent_routing_mode=str(d.get("subagent_routing_mode", "default")),
            delegation_hint=d.get("delegation_hint"),
            edit_lint=d.get("edit_lint"),
            stuck_detector=d.get("stuck_detector"),
            stuck_prompt_mode=str(d.get("stuck_prompt_mode", "default")),
            preserve_runtime_limits=bool(d.get("preserve_runtime_limits", True)),
            include_instructions=bool(d.get("include_instructions", True)),
            include_skills=bool(d.get("include_skills", True)),
            include_subagent_schemas=bool(d.get("include_subagent_schemas", True)),
            spec_only=bool(d.get("spec_only", False)),
            allow_escalation=d.get("allow_escalation"),
            plan_review=str(d.get("plan_review", "off")),
            final_review=str(d.get("final_review", "policy")),
            allow_web=bool(d.get("allow_web", False)),
            opencode_patch=dict(d.get("opencode_patch") or {}),
        )


@dataclass(frozen=True)
class ArmConfig:
    name: str
    description: str
    execution_mode: str  # "single" | "pipeline" | "two_track"
    agent: str  # "build" | "orchestrator" (for single/two_track)
    model_ref: str  # e.g. "@frontier_build" or "@worker_default"
    overrides: ArmOverrides = field(default_factory=ArmOverrides)
    is_baseline: bool = False

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ArmConfig":
        return cls(
            name=str(raw["name"]),
            description=str(raw.get("description", "")),
            execution_mode=str(raw.get("execution_mode", "single")),
            agent=str(raw.get("agent", "build")),
            model_ref=str(raw.get("model_ref", "@frontier_build")),
            overrides=ArmOverrides.from_dict(raw.get("overrides")),
            is_baseline=bool(raw.get("is_baseline", False)),
        )


@dataclass(frozen=True)
class TaskInstance:
    task_id: str
    dataset: str
    tier: int
    category: str
    title: str
    prompt: str
    verify_cmd: str
    timeout_sec: int = 480
    language: str = "python"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class WorkspaceHandle:
    repo_dir: Path
    base_commit: str
    container_id: str | None = None
    extra_binds: list[tuple[Path, Path, bool]] = field(default_factory=list)
    extra_env: dict[str, str] = field(default_factory=dict)
    cleanup_callbacks: list[Any] = field(default_factory=list)

    def cleanup(self) -> None:
        for cb in reversed(self.cleanup_callbacks):
            try:
                cb()
            except Exception:
                pass


@dataclass(frozen=True)
class SnapshotArtifact:
    label: str  # "pre_final_review" | "post_final_review" | "final"
    repo_dir: Path
    commit_sha: str | None
    patch_diff: str
    changed_files: tuple[str, ...]
    container_id: str | None = None


@dataclass(frozen=True)
class JudgeVerdict:
    passed: bool
    baseline_passed: bool
    oracle_passed: bool
    output_tail: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "baseline_passed": self.baseline_passed,
            "oracle_passed": self.oracle_passed,
            "output_tail": self.output_tail[-1200:],
            "details": self.details,
        }
