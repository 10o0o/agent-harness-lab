#!/usr/bin/env python3
"""Pluggable dataset adapter registry."""

from __future__ import annotations

from adapters.base import DatasetAdapter
from adapters.cleanroom import CleanroomAdapter
from adapters.featurebench import FeatureBenchAdapter
from adapters.fullstack_v2 import FullstackV2Adapter
from adapters.git_history import GitHistoryAdapter
from adapters.harness_micro import HarnessMicroAdapter
from adapters.polyglot import PolyglotAdapter
from adapters.swebench import SWEBenchAdapter
from adapters.swebench_live import SWEBenchLiveAdapter
from adapters.swebench_pro import SWEBenchProAdapter
from adapters.tbench import TerminalBenchAdapter

ADAPTER_CLASSES: dict[str, type] = {
    "cleanroom": CleanroomAdapter,
    "featurebench": FeatureBenchAdapter,
    "fullstack_v2": FullstackV2Adapter,
    "git_history": GitHistoryAdapter,
    "harness_micro": HarnessMicroAdapter,
    "polyglot": PolyglotAdapter,
    "swebench": SWEBenchAdapter,
    "swebench_live": SWEBenchLiveAdapter,
    "swebench_pro": SWEBenchProAdapter,
    "tbench": TerminalBenchAdapter,
}


def get_adapter(name: str) -> DatasetAdapter:
    cls = ADAPTER_CLASSES.get(name)
    if cls is None:
        raise ValueError(f"Unknown dataset adapter '{name}'. Available: {', '.join(sorted(ADAPTER_CLASSES))}")
    return cls()


def list_adapters() -> list[tuple[str, str, bool]]:
    out: list[tuple[str, str, bool]] = []
    for name in sorted(ADAPTER_CLASSES):
        inst = ADAPTER_CLASSES[name]()
        out.append((name, inst.description, bool(inst.requires_docker)))
    return out
