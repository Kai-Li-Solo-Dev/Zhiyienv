# Design: `execution_graph_core` (`zhiyienv/core/execution_graph_core.py`)

## Overview
- **Layer**: Layer 2 (Pure Python 3.11+ stdlib `collections.deque`, `fnmatch.fnmatchcase`; zero I/O)
- **Dependencies**: `schema_core`, `rules_core`
- **Complexity Budget**: `CC <= 6`, `nesting <= 3`, `lines <= 25` per function, `<= 350` lines total.

## Public API (`SPEC-EGC-01`)
1. `build_execution_graph(consumers, providers, launch_edges, scanned_files, spawn_boundaries=None) -> dict`:
   Returns `{"scope_providers", "provider_reached_consumers", "provider_external_targets", "implicit_root_active", "unresolved_edges"}`.
2. `provider_reaches_consumer(graph: dict, provider: dict, consumer: dict) -> bool`
3. `scope_launches_external(graph: dict, scope_id: str) -> bool`

## Core Mechanics
- Collects known scopes (`file:*`, `cargo_build:*`, `dotenv:*`, `compose:*`, `dockerfile:*`, `gha:*`, `call:*`).
- Converts `spawn_boundaries` into synthetic `repo_target` edges (`inherits_env=True`).
- Resolves `repo_target`: `"repo:root"` -> all `file:*` code scopes; `"cargo_build"` -> all `cargo_build:*` scopes; exact `scope_id`; normalized path (`file:` / `cargo_build:`); glob (`fnmatchcase`); Python dotted module path (`pkg.worker` -> `file:pkg/worker.py`, `file:pkg/worker/__init__.py`, `file:src/...`).
- Tracks `external_binary` targets per scope and `owned_by_orch` for narrow orchestrator (`compose:`, `dockerfile:`, `gha:`) edges (`target_ref != "repo:root"`).
- Applies implicit root fallback (`root:app_runtime`) linking unwired root `.env*` scopes to `code_scopes - owned_by_orch` when both sets are non-empty.
- Runs cycle-safe BFS (`collections.deque` + `visited`) across `inherits_env=True` edges to compute `provider_reached_consumers` and `provider_external_targets`.
