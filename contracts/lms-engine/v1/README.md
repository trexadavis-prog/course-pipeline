# LMS–Engine Contract (`v1`)

Machine-checked JSON Schema (Draft 2020-12) contract between the **`host-lms` Course Builder** (`api/` .NET 10 + `app/` React 19 + MySQL 8.4) and **`lesson-engine`** (deterministic Python Stage 0–5 service).

Every schema in this directory is tested in [`tests/test_contract_lms_engine.py`](../../../tests/test_contract_lms_engine.py) against live `StepRegistry.load("registry")` enums so stage IDs, checkpoints, workflow roles, and defect-owner categories cannot drift from [`registry/pipeline.json`](../../../registry/pipeline.json).

---

## 1. Shared Wire Rules

1. **Version stamp:** Every request, response, and callback payload carries `"contract_version": "v1"` and sets `"additionalProperties": false`.
2. **IDs & timestamps:** Every entity ID is a non-empty `string`. Every timestamp is UTC ISO 8601 ending in `Z` (`YYYY-MM-DDTHH:MM:SSZ` or fractional seconds).
3. **IDs-only start rule (ADR 0015 §1):** No message from the LMS to the engine carries artifact markdown or reviewer prose. `POST /step-jobs` passes `lms_course_id`, `lms_lesson_id`, `approval_ref` (including `reopen_note_id` when `reopen_script` is `true`), and `send_back_id`; the engine fetches fresh inputs and send-back / reopen notes over `/builder/engine/*` and records their SHA-256 digests in the run trajectory (ADR 0012 §2).
4. **Canonical block SHA-256:** Computed over the UTF-8 JSON serialization of `[{"name": "<block_name>", "markdown": "<markdown>"}, ...]` in block order using compact separators `,` and `:`, `ensure_ascii=False`, and no trailing newline:
   ```python
   hashlib.sha256(
       json.dumps(
           [{"name": b["name"], "markdown": b["markdown"]} for b in blocks],
           separators=(",", ":"),
           ensure_ascii=False,
       ).encode("utf-8")
   ).hexdigest()
   ```
5. **Uniform error envelope (ADR 0015 §10):** Every non-2xx HTTP response returns:
   ```json
   {
     "error": {
       "code": "rerun_budget_used_up",
       "message": "Re-run budget (20 of 20) has been used for this lesson.",
       "reference": "ref-01JFA9X8Q2"
     }
   }
   ```
   Stack traces, SQL errors, and credentials are never serialized into `error`.

---

## 2. Frontend State & Layout Primitives

The v1 payloads include normalized UI fields so the React 19 Course Builder (`app/src/app/(admin)/course-builder/`) can render lane cards, co-sign pills, parallel tracks, Phase-1 quiz skips, and `reopen_script` stale banners without hard-coding DAG rules in client components:

| Field | Values | Frontend Purpose |
| --- | --- | --- |
| `track` | `"course" \| "plan" \| "build3" \| "lesson_track" \| "video_track" \| "publish"` | Groups steps into the 6 visual Course Builder lanes (Course Map, Plan, Build #3 Script Freeze, Parallel Lesson Track A, Parallel Video Track B, Final Publish). |
| `workflow_role` | `"ID" \| "SME" \| "Editor" \| "Video Editor" \| "LMS"` | Drives role filter chips on the Review List, active reviewer seat badges, and action-button authorization alongside `builder_course_seat`. |
| `state` | `"queued" \| "running" \| "needs_review" \| "awaiting_cosign" \| "skipped" \| "stale" \| "approved" \| "halted"` | Single status pill enum across Step Jobs, SignalR `BuilderHub` events, and artifact headers. |
| `awaiting_checkpoints` | `string[]` | Concurrent active checkpoints across parallel Track A (`lesson_track`) and Track B (`video_track`), matching `RunResult.awaiting_checkpoints`. |
| `co_signoffs` | `{required_order, awaiting_roles, signed[]}` | Renders sequential `["ID", "SME"]` co-sign pills (`signed: []` with `awaiting_roles: ["ID", "SME"]` in `needs_review`; `[ID]` with `awaiting_roles: ["SME"]` in `awaiting_cosign`; `[ID, SME]` with `awaiting_roles: []` in `approved` and `approval_ref`). |
| `reopen_script` + `reopen_note_id` + `stale_reason` | `boolean` + `string \| null` + `{triggered_by_checkpoint, triggered_by_user_id, notes, at}` | When SME approves `final_lesson_approval` with `reopen_script: true`, `approval_ref` carries `reopen_note_id` (fetched via `/builder/engine/send-backs/{sendBackId}`) and Track A stays approved while Track B (`technical_script_edit`, `video_production`, `video_handoff`) flips to `state: "stale"` with the SME's reopen banner before re-joining at `stage-5-skill-5` / Build #4. |
| `has_lesson_quiz` + `skipped_step_ids` | `boolean` + `string[]` | On `lesson_identity` for Phase 1 (`phase: "1"`), `has_lesson_quiz` is `false` and `skipped_step_ids` lists `["stage-4-skill-4", "assessment_selection", "quality_check_2"]` so the UI renders a muted **Skipped in Phase 1** badge with `0` model calls. |
| `editable_blocks` | `string[] \| null` | Restricts in-place editor boxes when non-null (e.g., `["scripts_page"]` for `Editor` at `technical_script_edit`). |

---

## 3. 2027–28 Workflow DAG, Roles & 5 LMS Builds

```mermaid
flowchart LR
    subgraph COURSE["track: course (Build #1)"]
        CO["course_outline (SME)"] --> COA(["course_outline_approval · SME"])
        COA --> S0["stage-0-skill-0"] --> CMR(["course_map_review · ID → SME"]) --> QC0{"quality_check_0"}
    end
    subgraph PLAN["track: plan (Build #2)"]
        S1["stage-1-skill-1"] --> GPS(["gospel_principle_selection · ID"])
        GPS --> S12["stage-1-skill-1.2"] --> LPR(["lesson_plan_review · ID → SME"])
    end
    subgraph BUILD3["track: build3 (Build #3)"]
        S2["stage-2-skill-2"] --> QC1{"quality_check_1"} --> S31["stage-3-skill-3.1"]
    end
    subgraph TRACK_A["track: lesson_track (Track A)"]
        AIS(["apply_it_selection · ID"]) --> S32["stage-3-skill-3.2"] --> AIC(["apply_it_cleanup_review · ID"])
        AIC --> S4["stage-4-skill-4 (P2/P3)"] --> AS(["assessment_selection · ID (P2/P3)"]) --> QC2{"quality_check_2 (P2/P3)"}
        QC2 --> FLA(["final_lesson_approval · SME (allows_reopen_script)"])
    end
    subgraph TRACK_B["track: video_track (Track B)"]
        SR(["script_review · SME"]) --> TSE(["technical_script_edit · Editor"]) --> VP["video_production"] --> VH(["video_handoff · Video Editor"])
    end
    subgraph PUBLISH["track: publish (Builds #4 & #5)"]
        S5["stage-5-skill-5"] --> FCR(["final_course_review · ID"]) --> QCA{"quality_check_all"}
    end
    QC0 -.-> S1
    LPR --> S2
    S31 --> AIS
    S31 --> SR
    FLA --> S5
    VH --> S5
```

| LMS Build | Trigger | What Lands in `host-lms` |
| --- | --- | --- |
| **Build #1** | `course_map_review` (`ID -> SME`) + `quality_check_0` pass | Creates the 4 units × 8 draft lessons shell in MySQL and attaches per-lesson map slices. |
| **Build #2** | `lesson_plan_review` (`ID -> SME`) approved | Places `# Introduction` Learning Objectives + `# Reason & Relate` (`Bridge → Learn It → Apply It → Learn It`) into the draft lesson. |
| **Build #3** | `stage-3-skill-3.1` finishes after `quality_check_1` | Freezes `scripts_page` + `props_page` for Track B filming and opens the 19/23-item `apply_it_option_bank` + 6-field `Project` shell for Track A. |
| **Build #4** | `final_lesson_approval` (`SME`) + `video_handoff` (`Video Editor`) complete | Places `# Introduction` `Materials`, `# Research` (`Learn It` video links + clean transcripts, `Check It`, `Apply It` Teacher/Student pairs, `Review It`), and `# Record` (`Project`, L4/L8 `Assignment`, `Lesson Quiz` draft in P2/P3, `Lesson Game` published). |
| **Build #5** | `final_course_review` + `quality_check_all` pass + **LMS** Publish action | Flips `Review Quiz` and `Lesson Quiz` (P2/P3) from `Status: draft` to published and marks the lesson live. |

---

## 4. Schemas & Endpoints Inventory

### Engine HTTP Endpoints (called by `host-lms` `api/`)

| Method & Path | Request Schema | Response / Event Schema | Notes |
| --- | --- | --- | --- |
| `POST /step-jobs` | [`start_step_job.request.schema.json`](start_step_job.request.schema.json) | `202` / `200` queued receipt | Idempotent per `idempotency_key` and active `(lms_lesson_id, step_id)`. |
| `GET /step-jobs/{step_job_id}` | — | [`step_job_status.schema.json`](step_job_status.schema.json) | Polled on screen load (`refresh`) for any job still shown as running. |

### LMS Bot Endpoints under `/builder/engine/*` (called by `lesson-engine`, requires `ui.builder.engine`)

| Method & Path | Schema | Direction | Notes |
| --- | --- | --- | --- |
| `GET /builder/engine/lessons/{lessonId}` | [`lesson_identity.schema.json`](lesson_identity.schema.json) | LMS → Engine | Returns `phase`, `lesson_type`, `lesson_number` (`1..32`), slugs, and Phase-1 `skipped_step_ids`. |
| `GET /builder/engine/courses/{courseId}/course-map` | [`course_map.schema.json`](course_map.schema.json) | LMS → Engine | Returns approved Course Map (`ID -> SME` `co_signoffs`) + canonical `sha256`. |
| `GET /builder/engine/lessons/{lessonId}/steps/{stepId}` | [`step_current.schema.json`](step_current.schema.json) | LMS → Engine | Returns `working_copy`, `latest_engine_version`, `latest_approval`, and `editable_blocks`. |
| `GET /builder/engine/send-backs/{sendBackId}` | [`send_back.schema.json`](send_back.schema.json) | LMS → Engine | Returns `kind` (`send_back` or `reopen_script`), `mode` (`keep_my_edits` or `fresh`), block-targeted `notes`, and `defect_category`. |
| `POST /builder/engine/lessons/{lessonId}/steps/{stepId}/versions` | [`add_version.request.schema.json`](add_version.request.schema.json) | Engine → LMS | Append-only version insert stamped with `stage_id`, `skill_id`, `skill_version`, and `spec_sha`. |
| `POST /builder/engine/step-job-events` | [`step_job_event.schema.json`](step_job_event.schema.json) | Engine → LMS | Monotonic `seq` callback stored on `builder_step_job` and broadcast over SignalR `/hubs/builder`. |
| `POST /builder/engine/review-notifications` | [`review_notification.schema.json`](review_notification.schema.json) | Engine → LMS | Role-targeted, PII-free handoff event (`review_ready`, `cosign_handoff`, `script_reopened`, `intake_ready`, `send_back`) resolved by the LMS roster into in-LMS "My Reviews" rows + 1-on-1 Power Automate Teams DMs. |

---

## 5. Examples Directory

- Valid fixtures (`examples/*.json`):
  - [`course_map.sample.json`](examples/course_map.sample.json) — 4-unit × 8-lesson Earth Science map with completed `ID -> SME` `co_signoffs`.
  - [`start_step_job.normal.json`](examples/start_step_job.normal.json) — First lesson step start (`stage-1-skill-1`, `charge: "pipeline"`).
  - [`start_step_job.rerun.json`](examples/start_step_job.rerun.json) — Send-back rerun (`mode: "keep_my_edits"`, `charge: "rerun"`).
  - [`start_step_job.cosign_approval.json`](examples/start_step_job.cosign_approval.json) — Starting `stage-2-skill-2` from an `ID -> SME` co-signed `lesson_plan_review` `approval_ref`.
  - [`start_step_job.reopen_script.json`](examples/start_step_job.reopen_script.json) — Joining into `stage-5-skill-5` (`track: "publish"`) after Track B (`technical_script_edit → video_production → video_handoff`) re-completes following Step 6 `final_lesson_approval` (`reopen_script: true`, `reopen_note_id` pointing at [`send_back.reopen_script.json`](examples/send_back.reopen_script.json)).
  - [`lesson_identity.phase1.json`](examples/lesson_identity.phase1.json) & [`lesson_identity.phase3.json`](examples/lesson_identity.phase3.json) — Phase 1 (`has_lesson_quiz: false`, Stage 4 skipped) and Phase 3 Lesson 4 (`has_assignment: true`, `has_lesson_quiz: true`).
  - [`step_job_event.running.json`](examples/step_job_event.running.json), [`step_job_event.needs_review.json`](examples/step_job_event.needs_review.json) (parallel `awaiting_checkpoints`), [`step_job_event.awaiting_cosign.json`](examples/step_job_event.awaiting_cosign.json), [`step_job_event.skipped.json`](examples/step_job_event.skipped.json), [`step_job_event.stale.json`](examples/step_job_event.stale.json), [`step_job_event.approved_reopen_script.json`](examples/step_job_event.approved_reopen_script.json), [`step_job_event.halted.json`](examples/step_job_event.halted.json).
  - [`step_job_status.running.json`](examples/step_job_status.running.json) & [`step_job_status.needs_review.json`](examples/step_job_status.needs_review.json).
  - [`step_current.json`](examples/step_current.json), [`step_current.cosign_needs_review.json`](examples/step_current.cosign_needs_review.json) (pre-sign `signed: []`), [`send_back.json`](examples/send_back.json), [`send_back.reopen_script.json`](examples/send_back.reopen_script.json), [`add_version.request.json`](examples/add_version.request.json).
  - [`review_notification.review_ready.json`](examples/review_notification.review_ready.json), [`review_notification.cosign_handoff.json`](examples/review_notification.cosign_handoff.json), [`review_notification.script_reopened.json`](examples/review_notification.script_reopened.json), [`review_notification.intake_ready.json`](examples/review_notification.intake_ready.json).
- Invalid fixtures (`examples/invalid/*.invalid.json`): negative fixtures covering every schema and verifying rejection of legacy keys, out-of-order `[SME, ID]` co-signs, Phase-1 quiz mismatches, missing halt/stale payloads, and malformed `sha256` digests.
