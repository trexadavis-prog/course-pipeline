# course-pipeline — Architecture Overview

> **Note:** This document describes the architecture of the sanitized public showcase version of `course-pipeline`. Proprietary curriculum sources and internal production connectors are omitted.

## Executive Summary

**`course-pipeline` is an orchestrated multi-agent course development pipeline** that pairs specialized **Stage Agents** and **Quality-Check Auditor Agents** with deterministic Python guardrails and **Human-in-the-Loop (HITL) review checkpoints**.

The orchestrator owns **spec loading, input slicing, schema & rule validation, bounded retry caps, SQLite ledger writes, and DAG routing**, while specialized agents focus exclusively on structured authoring and rubric evaluation:

1. **Stage Agents (`Stage 0` – `Stage 5`):** Each stage invokes a focused authoring agent loaded with a SHA-pinned static skill specification (`specs/skills/stage-N/skill-X/`) and a typed input extract. Scoping each agent to one deliverable prevents context drift and makes every output auditable.
2. **Quality-Check Auditor Agents (`Quality Check 0, 1, 2, ALL`):** Independent evaluator agents inspect stage outputs against source-quoted rubrics and return strict `PASS`/`FAIL` verdicts with quoted evidence. On `FAIL` for Quality Checks 0–2, the orchestrator runs a bounded self-correction retry of the owning Stage Agent (up to `retry_cap=2`) **only on unedited outputs** (never overwriting human edits) before escalating to a human reviewer. `Quality Check ALL` (`whole_scope=True`, `retry_cap: 0`) evaluates cross-stage coherence and escalates directly to a human on `FAIL`.
3. **Human-in-the-Loop Checkpoints:** Every stage boundary is gated by deterministic validation checks and a human review checkpoint across **5 workflow roles** (`ID`, `SME`, `Editor`, `Video Editor`, `LMS`). Nothing advances without explicit human approval.

---

## Diagram 1 — Inside One Stage: Orchestrator Guardrails & Stage Agent Loop

Every stage (`Stage 0` through `Stage 5`) executes through the same deterministic stage runner. The Stage Agent operates inside a typed, contract-enforced execution boundary with bounded self-correction.

```mermaid
flowchart TD
    subgraph ORCH["Deterministic Orchestrator (Control, Guardrails & State)"]
        direction TB
        START["1. Registry Lookup: resolve (stage_id, skill_id, phase, lesson_type)"]
        SPEC["2. Load Static Skill Spec Chain (SHA-pinned)"]
        PRE{"3. Pre-Flight Guardrails: spec present, contracts met, ledger ok, budget left"}
        HARDSTOP["HARD STOP: report failure (0 model calls spent)"]
        EXTRACT["4. Assemble Typed Input Extract (declared sentinel blocks only)"]
        POST{"6. Post-Flight Guardrail Gates: structure, word caps, banned phrases, schema"}
        REPAIR{"7. Bounded Self-Correction: retries below retry_cap?"}
        ESC["Escalate to Human Reviewer with exact gate violations"]
        WRITER["8. Single-Writer Ledger Upsert: idempotent UNIQUE(unit, type, value) after gates pass"]
        HALT(["9. Human Review Halt: role (ID / SME / Editor / Video Editor) approves or edits before next stage"])
    end

    subgraph AGENT["Specialized Stage Agent"]
        direction TB
        GEN["5. Stage Agent Execution: static skill spec + typed extract → structured stage artifact"]
    end

    START --> SPEC --> PRE
    PRE -->|fail| HARDSTOP
    PRE -->|pass| EXTRACT
    EXTRACT -->|"typed prompt payload"| GEN
    GEN -->|"structured stage output"| POST
    POST -->|fail| REPAIR
    REPAIR -->|"yes: feed exact violations back for failing block"| GEN
    REPAIR -->|"no: retry_cap reached"| ESC
    POST -->|pass| WRITER --> HALT

    style ORCH fill:#eef6ff,stroke:#2b6cb0,stroke-width:2px,color:#1a365d
    style AGENT fill:#fff7ed,stroke:#c05621,stroke-width:2px,color:#7b341e
    style HALT fill:#ecfdf5,stroke:#2f855a,stroke-width:2px,color:#1c4532
    style HARDSTOP fill:#fff5f5,stroke:#c53030,stroke-width:2px,color:#742a2a
    style ESC fill:#fff5f5,stroke:#c53030,stroke-width:2px,color:#742a2a
```

**Key properties of the stage loop:**
- **Strict scope isolation:** Each Stage Agent sees only its pinned skill spec and declared input blocks.
- **No silent degradation:** If pre-flight checks fail, the orchestrator stops before spending a single model call.
- **Bounded self-correction:** If post-flight guardrail gates fail, the orchestrator feeds the exact rule violations for the failing block back to the Stage Agent up to `retry_cap`, then escalates to a human reviewer.
- **Commit only after validation:** The commitment ledger is updated by a single idempotent writer only after all gates pass.

---

## Diagram 2 — End-to-End Multi-Agent Course & Lesson Pipeline

The pipeline defines two DAGs in `registry/pipeline.json`: a **Course Lane** (`course`, once per course) and a **Lesson Lane** (`lesson`, once per lesson), executing parallel **Lesson Track (Track A)** and **Video Track (Track B)** branches after Script Freeze (`stage-3-skill-3.1`).

- **Blue rectangles** = Specialized Stage Agent (pre/post guardrail gates + Stage Agent + ledger commit)
- **Amber diamonds** = Quality-Check Auditor Agent (`PASS`/`FAIL` rubric evaluation with quoted evidence + bounded retry on unedited outputs)
- **Green rounded nodes** = Human Review / Co-Sign Checkpoint (`ID`, `SME`, `Editor`, `Video Editor`, `LMS`)

```mermaid
flowchart TD
    subgraph COURSE["Course Lane (once per course)"]
        CO["External: Course Outline (SME)"]
        COA(["Human Review: Course Outline Approval (SME)"])
        S0["Stage 0 Agent: Course Map"]
        R0(["Human Co-Sign: Course Map Review (ID → SME)"])
        QC0{"Quality Check 0 Auditor Agent"}
        CO --> COA --> S0 --> R0 --> QC0
    end

    subgraph LESSON["Lesson Lane (once per lesson)"]
        S1["Stage 1 Agent: Research & Learn It Script"]
        R1(["Human Review: Principle & Break Selection (ID)"])
        S12["Stage 1.2 Agent: Reason & Relate"]
        R12(["Human Co-Sign: Lesson Plan Review (ID → SME)"])
        S2["Stage 2 Agent: Production Handoff (Scripts + Props)"]
        QC1{"Quality Check 1 Auditor Agent"}
        S31["Stage 3.1 Agent: Apply It Option Bank (Script Freeze)"]

        subgraph TRACKA["Track A — Lesson Track"]
            R31(["Human Review: Apply It Selection (ID)"])
            S32["Stage 3.2 Agent: Apply It Cleanup & Activity Pairs"]
            R32(["Human Review: Apply It Cleanup Review (ID)"])
            S4["Stage 4 Agent: Quiz Bank (P2/P3; skipped in P1)"]
            R4(["Human Review: Assessment Selection (ID · P2/P3)"])
            QC2{"Quality Check 2 Auditor Agent (P2/P3)"}
            FLA(["Human Review: Final Lesson Approval (SME)"])
            R31 --> S32 --> R32 --> S4 --> R4 --> QC2 --> FLA
        end

        subgraph TRACKB["Track B — Video Track"]
            SR(["Human Review: Script Review (SME)"])
            TSE(["Human Review: Technical Script Edit (Editor)"])
            FILM["External: Video Production (video_links)"]
            VH(["Human Review: Video Handoff (Video Editor)"])
            SR --> TSE --> FILM --> VH
        end

        S5["Stage 5 Agent: LMS Record Assembly"]
        FCR(["Human Review: Final Course Review (ID)"])
        QCA{"Quality Check ALL Auditor Agent"}
        EMIT["Emitter / LMS Publish (LMS)"]

        S1 --> R1 --> S12 --> R12 --> S2 --> QC1 --> S31
        S31 --> R31
        S31 --> SR
        FLA --> S5
        VH --> S5
        S5 --> FCR --> QCA --> EMIT
    end

    style S0 fill:#eef6ff,stroke:#2b6cb0,color:#1a365d
    style S1 fill:#eef6ff,stroke:#2b6cb0,color:#1a365d
    style S12 fill:#eef6ff,stroke:#2b6cb0,color:#1a365d
    style S2 fill:#eef6ff,stroke:#2b6cb0,color:#1a365d
    style S31 fill:#eef6ff,stroke:#2b6cb0,color:#1a365d
    style S32 fill:#eef6ff,stroke:#2b6cb0,color:#1a365d
    style S4 fill:#eef6ff,stroke:#2b6cb0,color:#1a365d
    style S5 fill:#eef6ff,stroke:#2b6cb0,color:#1a365d
    style QC0 fill:#fff7ed,stroke:#c05621,color:#7b341e
    style QC1 fill:#fff7ed,stroke:#c05621,color:#7b341e
    style QC2 fill:#fff7ed,stroke:#c05621,color:#7b341e
    style QCA fill:#fff7ed,stroke:#c05621,color:#7b341e
    style COA fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style R0 fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style R1 fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style R12 fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style R31 fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style R32 fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style R4 fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style FLA fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style SR fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style TSE fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style VH fill:#ecfdf5,stroke:#2f855a,color:#1c4532
    style FCR fill:#ecfdf5,stroke:#2f855a,color:#1c4532
```

---

## Contract & Observability Guarantees

- **Machine-Checked LMS–Engine Contracts:** All payloads exchanged with a host LMS are validated against Draft 2020-12 JSON Schemas in [`contracts/lms-engine/v1/`](../contracts/lms-engine/v1/README.md).
- **Append-Only Trajectories:** Every Stage Agent run, Auditor Agent verdict, guardrail check, and human review decision is persisted under `trajectories/<step_id>.jsonl` with SHA-256 hashes of all inputs and specs.
- **Deterministic Offline Testing:** Every agent is backed by a pluggable `Generator` interface, enabling full end-to-end regression testing with `pytest` and `--model mock` without network access or API keys.
