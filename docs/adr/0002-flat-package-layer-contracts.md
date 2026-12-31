# ADR 0002 — Flat package, layer contracts as the architecture

- **Status:** Accepted (in force)
- **Date:** 2026-09-05
- **Enforced by:** `tests/test_architecture.py` (runs `lint-imports`) and
  `tests/test_architecture_docs.py` (the diagram matches the contract).

## Context

`lesson_engine` is one flat package: thirty-odd modules directly under
`src/lesson_engine/`, with `gates/` and `emitters/` as the only sub-packages,
and both exist because they hold families of interchangeable implementations
rather than because they name a layer.

The obvious instinct as the package grows is to add folders —
`orchestration/`, `runners/`, `services/`, `data/` — so the architecture is
visible in the file tree. That instinct is worth resisting here, and it is
worth writing down why, because the pressure recurs every time a module is
added.

Two things are true at once:

1. The engine genuinely **has** a layering. `cli` may call `engine`; `engine`
   may call `ladder`; nothing below `gates` may import the notifier. These are
   real invariants, and CLAUDE.md's non-negotiables depend on some of them
   ("gates address blocks by name only", the ledger writer as the single write
   path, `StepRunner` staying the simple reference runner).
2. A folder tree does **not** enforce any of that. `runners/runner.py`
   importing `orchestration/engine.py` is an upward import that a directory
   layout is powerless to stop; it just looks wrong in review, which is a
   weaker guarantee than it appears and a much weaker one than a test.

The repo already had the stronger mechanism: import-linter contracts in
`pyproject.toml`, run by `tests/test_architecture.py`. Adding folders on top
of them would have moved every module and enforced nothing new.

## Decision

**`lesson_engine` stays a flat package.** The architecture is the
`[tool.importlinter]` layer contract in `pyproject.toml`, not the directory
layout. Sub-packages are for families of implementations (`gates/`,
`emitters/`), never for layers.

Three contracts carry the design:

- a **layers** contract giving the full dependency order, top to bottom;
- **"Gates stay pure"**, forbidding `lesson_engine.gates` from importing the
  emitters, notifier, escalation, or ledger — the gate suite evaluates, it does
  not act;
- **"StepRunner stays the simple reference runner"**, keeping notifier,
  escalation, and emit out of `runner.py` so the ladder remains the only place
  the failure ladder lives.

Because the layer list is the architecture, it is also the thing readers need
to see. `scripts/render_architecture_layers.py` reads the contract straight out
of `pyproject.toml` and renders `docs/architecture-layers.md` as a Mermaid
flowchart, dependencies flowing downward, same-layer modules sharing one node.
`tests/test_architecture_docs.py` fails if the committed diagram and the
renderer's output disagree, so the diagram cannot drift from the contract it
documents.

## Consequences

**What this buys.** No shallow folders that merely repeat a name
(`runners/runner.py`, `gates/gates.py`). No module churn when a layer is split
or merged — that is a one-line edit to the contract. And the invariants that
matter are checked by a test on every run rather than noticed in review.

**What it costs.** The file listing tells a reader nothing about layering, so
the layer contract has to be documented and kept visible; that obligation is
what the generated diagram discharges. Adding a module means deciding which
layer it belongs to and saying so in `pyproject.toml` — a real step that a
folder-based layout would let a contributor skip (and get wrong silently).
Regenerating the diagram after a contract change is mandatory, not
housekeeping; the test enforces it.

**Where the pressure will come back.** When `lesson_engine` reaches the point
where the layer list is longer than a screen, revisit this — not by adding
folders, but by asking whether two layers have collapsed into one concern that
deserves to become a sub-package with its own internal contract, the way
`gates/` already is.
