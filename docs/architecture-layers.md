# Enforced architecture layers

<!-- GENERATED FILE. Run `python scripts/render_architecture_layers.py`. -->

Dependencies flow downward only: a module may import from any layer below
it and from none above it. Names sharing a node share a layer and may not
import each other. The source of truth is the `[tool.importlinter]` layers
contracts in `pyproject.toml` -- see ADR 0002.

A container's own `__init__` is not a layer, so its imports are
unconstrained -- which is what lets a package import its own submodules
for their registration side effects without inverting the layering.

## `lesson_engine`

```mermaid
flowchart TD
    C0L0["cli / step_jobs"]
    C0L1["engine / review"]
    C0L2["commit_protocol / corrections / ladder / unit_pass"]
    C0L3["runner"]
    C0L4["builder_policy / checkpoint_policy / quality_check_policy / stage_attempt"]
    C0L5["fanin / gates"]
    C0L6["decision_validation / skillchain"]
    C0L7["approvals / config / emitters / generators / intake / lms_client / notifier / structure"]
    C0L8["fake_payloads"]
    C0L9["model_router"]
    C0L10["firestore_ledger / gcs_store / source_bundle"]
    C0L11["escalation / job / ledger / oracles / registry / runstore / specs"]
    C0L12["curriculum / quality_checks / routing / trajectory"]
    C0L13["gate_load / runstate / sentinels"]
    C0L14["errors"]
    C0L0 --> C0L1
    C0L1 --> C0L2
    C0L2 --> C0L3
    C0L3 --> C0L4
    C0L4 --> C0L5
    C0L5 --> C0L6
    C0L6 --> C0L7
    C0L7 --> C0L8
    C0L8 --> C0L9
    C0L9 --> C0L10
    C0L10 --> C0L11
    C0L11 --> C0L12
    C0L12 --> C0L13
    C0L13 --> C0L14
```
