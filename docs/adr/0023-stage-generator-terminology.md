# ADR 0023 — Rename Agent/Eval terminology to Stage/Generator/Quality Check, remove WikiSkill, and clarify AWS production target

- **Status:** Accepted
- **Date:** 2026-12-17
- **Supersedes:**
  - ADR 0004 (`0004-wikiskill-boundary-and-autonomous-publish.md`) — WikiSkill runtime overlay removed.
  - ADR 0010 (`0010-wikiskill-durability-on-agent-runtime.md`) — WikiSkill durability on Agent Runtime removed.
  - ADR 0019 (`0019-wikiskill-learns-from-lms-edits.md`) — WikiSkill LMS edit-learning loop removed.
- **Supersedes (in part):**
  - ADR 0014 (`0014-the-engine-stays-on-gcp.md`) — production deployment targets AWS; GCP Agent Runtime, Terraform, and `app/agent.py` are reclassified as a legacy personal prototyping wrapper.
- **Builds on:**
  - ADR 0001 (single-writer commit protocol), ADR 0002 (flat package layer contracts), ADR 0006–0008 (Quality Check / Eval Gate criteria and merge), ADR 0017 (LMS lesson assembly and Stage 5 retirement on the builder path).

## Context

The codebase is a deterministic Python pipeline (`lesson-engine`) where Python code owns 100% of orchestration, spec loading, input slicing, deterministic validation, bounded retry caps, idempotent ledger writes, and human-checkpoint routing. Every LLM call is a stateless, tool-less (`tools=[]`), non-reasoning task executor.

However, the repository accumulated legacy naming from early prototyping — `CurrDevAgents`, `Agent 0–5`, `agent_id`, `agents.py`, `Eval Gate`, `WikiSkill`, and GCP Agent Runtime deployment scaffolding (`app/agent.py`, `deployment/`). During engineering leadership reviews and AI-assisted code inspections, this vocabulary created three false impressions:

1. **Perceived autonomy:** Calling pipeline stages `Agent 0–5` and putting stateless text generators in `agents.py` made the system look like an autonomous multi-agent swarm capable of self-routing or taking tool actions.
2. **Perceived mutable prompts:** `WikiSkill` implied runtime prompt self-modification rather than immutable, git-reviewed, SHA-pinned static specifications.
3. **Cloud target ambiguity:** Legacy GCP Agent Runtime and Terraform files obscured the fact that production targets **AWS** alongside the LMS, while `app/agent.py` is a non-executing compatibility stub (`tools=[]`).

Aligning names, modules, and documentation with the actual deterministic architecture removes this friction without changing the core execution guarantees.

## Decision

### 1. Standardize terminology on `Stage`, `Generator`, and `Quality Check`

The codebase adopts the following canonical rename map:

| Old Symbol / Path / Term | New Symbol / Path / Term | Scope |
| --- | --- | --- |
| `CurrDevAgents` | `lesson-engine` | Repository, docs, user-facing naming |
| `Agent 0` – `Agent 5` | `Stage 0` – `Stage 5` | Pipeline stages, docs, UI labels |
| `agent_id` | `stage_id` | Registry schema, loader, Python symbols |
| `agent-N-skill-X` | `stage-N-skill-X` | Canonical `step_id` format (e.g., `stage-1-skill-1.2`) |
| `specs/skills/agent-N/` | `specs/skills/stage-N/` | Static SHA-pinned instruction spec paths |
| `src/lesson_engine/agents.py` | `src/lesson_engine/generators.py` | Stateless stage text-generator adapters |
| `Eval Gate` (`Eval Gate 0, 1, 2, ALL`) | `Quality Check` (`Quality Check 0, 1, 2, ALL`) | Stateless `PASS`/`FAIL` rubric checks returning quoted evidence |
| `WikiSkill` (`src/lesson_engine/wikiskill/`, `wikiskill_trial.py`, `LESSON_ENGINE_WIKISKILL_ROOT`) | **Removed** | Runtime prompt overlay subsystem |

### 2. Remove `WikiSkill` and load static Git-pinned specs only

- `WikiSkill` is removed from the engine, configuration, and documentation.
- ADRs **0004**, **0010**, and **0019** are superseded.
- Every stage loads its static spec chain directly from `specs/skills/` in Git, SHA-stamped into the run trajectory. Prompt changes go through normal pull requests and code review — never runtime overlays.

### 3. Clarify AWS as the production deployment target

- Production deployment of `lesson-engine` targets **AWS**, co-located with the LMS (`Host LMS-Api`, `Host LMS-App`, RDS MySQL, S3).
- Existing GCP Agent Runtime, Terraform (`deployment/`), and `app/agent.py` files are retained only as a **legacy personal prototyping wrapper** until AWS deployment scaffolding replaces them.
- `app/agent.py` remains a descriptive compatibility wrapper with `tools=[]` and **zero authority** to execute the engine or write data.
- ADR 0014 is superseded with respect to production hosting target.

### 4. Preserve honest framing of Quality Checks

- `Quality Check 0, 1, 2, ALL` are stateless LLM rubric checks that evaluate artifacts and return structured `PASS`/`FAIL` verdicts with quoted evidence.
- Deterministic Python code parses every verdict, enforces the per-lesson call cap (45), and routes `FAIL` findings to human review checkpoints. Quality Checks never auto-re-run stages.

### 5. Keep historical ADRs (0001–0022) immutable

- Existing ADRs `0001` through `0022` are not edited retroactively; they remain the historical record of prior design decisions, superseded forward by this ADR.

## Consequences

- **Leadership and AI code review clarity:** [docs/architecture-overview.md](../architecture-overview.md) and the renamed symbols make the boundary between deterministic Python control flow and stateless LLM calls immediately obvious on first read.
- **Simpler spec loading and fewer moving parts:** Removing `WikiSkill` eliminates overlay resolution, GCS sync concerns, and import-linter rules dedicated solely to isolating mutable prompt trees.
- **Scoped refactor tasks:** Subsequent refactor tasks will execute the Python symbol/module renames, registry/spec path updates, `WikiSkill` deletion, and documentation updates (`CLAUDE.md`, `README.md`, `CONTEXT.md`) while keeping the test suite green.
