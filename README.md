# course-pipeline

> [!IMPORTANT]
> **Public Showcase Version — Not the Full Build**
>
> This repository is the **sanitized public version** of `course-pipeline`, published to showcase the multi-agent architecture, deterministic guardrail gates, contract schemas, and test harness. **It is not the full internal production build.** Proprietary curriculum corpora, live Notion/LMS integrations, internal migration tooling, and production deployment configurations have been excluded and replaced with synthetic sample data so the pipeline and test suite run cleanly offline.

> **Visual Architecture & Diagrams:** See **[Architecture Overview (`docs/architecture-overview.md`)](docs/architecture-overview.md)**, **[Enforced 15-Layer Dependency Graph (`docs/architecture-layers.md`)](docs/architecture-layers.md)**, **[24 ADRs (`docs/adr/`)](docs/adr/)**, and **[LMS–Engine JSON Contracts (`contracts/lms-engine/v1/README.md`)](contracts/lms-engine/v1/README.md)**.

**`course-pipeline` is a spec-driven, multi-agent course development pipeline** that coordinates specialized **Stage Agents**, **Quality-Check Auditor Agents**, deterministic guardrail gates, and **Human-in-the-Loop (HITL) review checkpoints** to author structured courses and lessons end to end.

---

## Multi-Agent Architecture

Rather than relying on a single unconstrained chatbot, `course-pipeline` decomposes course authoring into **narrow, specialized agents** governed by a deterministic Python orchestrator (`lesson_engine`):

1. **Specialized Stage Agents (`Stage 0` – `Stage 5`):** Each stage runs a dedicated authoring agent bound to a SHA-pinned static skill specification (`specs/skills/stage-N/skill-X/`) and a typed input extract. Each agent owns one well-defined deliverable—from course mapping and research scripts to activities, quiz banks, and final LMS assembly.
2. **Quality-Check Auditor Agents (`Quality Check 0, 1, 2, ALL`):** Independent evaluator agents audit stage artifacts against explicit, source-quoted rubrics (`registry/quality_checks/`) and return structured `PASS`/`FAIL` verdicts with quoted evidence. On `FAIL` for Quality Checks 0–2, the orchestrator triggers a bounded self-correction retry of the owning Stage Agent (up to `retry_cap=2`) on unedited outputs—never overwriting human edits—before escalating to a human reviewer. `Quality Check ALL` evaluates cross-stage coherence across the entire lesson and escalates directly to a human on `FAIL`.
3. **Deterministic Guardrail Gates & Single-Writer Ledger:** Every agent output passes pre-flight and post-flight Python validation gates (structural schema, word caps, banned phrases, link checks, and full-load attestations) before a single idempotent writer commits state to the SQLite ledger.
4. **Human-in-the-Loop (HITL) Checkpoints across 5 Workflow Roles:** Every major stage boundary halts for structured review, co-signing (`ID -> SME`), in-place editing, or send-back across five roles: `ID` (Instructional Designer), `SME` (Subject Matter Expert), `Editor`, `Video Editor`, and `LMS`.
5. **Reproducible Trajectories & Zero-Spend Local Testing:** Every agent invocation, spec SHA, gate verdict, repair attempt, and human decision is logged to `trajectories/<step_id>.jsonl`. Every agent runs behind a mockable `Generator` interface (`FakeGenerator` locally; Gemini Flash in live mode), so the entire multi-agent pipeline is testable offline with **zero API spend, no network, and no credentials**.

---

## Pipeline DAG

The orchestrator supports two lanes defined in [`registry/pipeline.json`](registry/pipeline.json): a **Course Lane** (`course`) and a **Lesson Lane** (`lesson`) with parallel **Lesson Track (Track A)** and **Video Track (Track B)** branches after script freeze.

```text
Course Lane (once per course):
  course_outline (SME) -> [COURSE OUTLINE APPROVAL · SME] -> Stage 0 Agent (Course Map)
    -> [COURSE MAP REVIEW · ID -> SME] -> <Quality Check 0 Auditor Agent>

Lesson Lane (once per lesson):
  Stage 1 Agent (Research & Script) -> [PRINCIPLE & BREAK SELECTION · ID]
    -> Stage 1.2 Agent (Reason & Relate) -> [LESSON PLAN REVIEW · ID -> SME]
    -> Stage 2 Agent (Production Handoff) -> <Quality Check 1 Auditor Agent>
    -> Stage 3.1 Agent (Apply It Option Bank · Script Freeze)
       ├── Track A (Lesson Track):
       │     [APPLY IT SELECTION · ID] -> Stage 3.2 Agent (Activity Cleanup) -> [APPLY IT REVIEW · ID]
       │       -> (Phases 2/3: Stage 4 Agent (Quiz Bank) -> [ASSESSMENT SELECTION · ID] -> <Quality Check 2 Auditor Agent>)
       │       -> [FINAL LESSON APPROVAL · SME]
       └── Track B (Video Track):
             [SCRIPT REVIEW · SME] -> [TECHNICAL SCRIPT EDIT · Editor]
               -> video_production (external) -> [VIDEO HANDOFF · Video Editor]
    -> join at Stage 5 Agent (LMS Record Assembly) -> [FINAL COURSE REVIEW · ID]
    -> <Quality Check ALL Auditor Agent> -> Emit / LMS Publish
```

- **Stage N Agent** = Specialized authoring agent + pre/post deterministic guardrail gates + ledger commit
- **`<Quality Check ...>`** = Independent Auditor Agent returning `PASS`/`FAIL` verdicts with quoted evidence
- **`[...]`** = Human-in-the-Loop review / co-sign checkpoint (never automated away)

---

## Quickstart (Offline, Zero API Keys)

Requires **Python 3.11 or newer**.

```bash
python -m pip install -e ".[dev]"
```

Run a full sample lesson through the multi-agent pipeline using deterministic mock agents:

```bash
python -m lesson_engine --job examples/job.sample.yaml --model mock --spec-source local:./specs --dry-run-emit
```

Run a sample course-map job:

```bash
python -m lesson_engine --job examples/job.course.sample.yaml --model mock --spec-source local:./specs --dry-run-emit
```

Run the test suite:

```bash
python -m pytest
```

None of the commands above require credentials or network access.

---

## CLI Reference

| Flag | Purpose |
| :--- | :--- |
| `--job PATH` | Path to the YAML/JSON job file (single entry contract) |
| `--model {mock,real}` | `mock` runs offline deterministic agents; `real` routes agent calls to Gemini Flash per [`docs/model-routing-policy.md`](docs/model-routing-policy.md) |
| `--spec-source SRC` | `local:./specs`, a bare path, or `github:owner/repo@tag` |
| `--structure-schema PATH` | Committed course-structure schema validated before emission |
| `--dry-run-emit` / `--live-emit` | Build the emission payload locally or deliver to the configured emitter |
| `--emitter NAME` | Target emitter name |
| `--resume-run RUN_ID` | Resume a halted run from the last passed checkpoint |
| `--run-id ID` | Explicit run identifier |
| `--registry PATH` | Pipeline & gate registry directory (default `registry`) |
| `--runs-root PATH` | Output directory for run artifacts and trajectories (default `runs`) |
| `--ledger PATH` | SQLite commitment ledger path (default `.engine/ledger.sqlite3`; pass `:run:` for isolated dev runs) |
| `--json` | Emit machine-readable JSON output |

Exit codes: `0` complete, `1` invalid invocation, `2` agent/gate failure, `3` halted waiting on human review, `4` rejected at checkpoint.

---

## Repository Structure

```text
course-pipeline/
├── src/lesson_engine/        # Core multi-agent orchestrator, stage runners, gates, ledger, trajectories
├── app/                      # FastAPI & A2A agent runtime adapter
├── registry/                 # Pipeline DAG (pipeline.json), gate configs, and auditor agent rubrics
├── contracts/lms-engine/v1/  # Machine-checked JSON Schemas (Draft 2020-12) for LMS–Engine handoffs
├── specs/                    # Static, versioned skill specifications for each Stage Agent
├── examples/                 # Synthetic sample job files and source bundles
├── fixtures/                 # Synthetic test fixtures and auditor evaluation examples
├── tests/                    # Offline unit, contract, gate, and end-to-end integration tests
├── docs/                     # Architecture overview, ADRs, and model routing policy
└── deployment/               # Reference Terraform & container templates (sanitized placeholders)
```

---

## License

MIT — see [LICENSE](LICENSE).
