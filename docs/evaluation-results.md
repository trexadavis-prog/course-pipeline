# Evaluation results

Three tiers, reported separately. A pass in one tier proves nothing about the
others, so they never share a table and never share a summary line.

| Tier | What it exercises | Status |
| --- | --- | --- |
| `mocked` | Engine contracts against fakes | **9 / 9 pass** (2026-09-18) |
| `local-real-provider` | The same scenarios against live Vertex models | **Not run** |
| `deployed` | The scenarios over HTTP against a deployed Agent Runtime instance | **Not run** |

> ⚠️ **A mocked pass is not provider or GCP validation.** Nothing below has
> called a Vertex model, written to Firestore or Cloud Storage, or reached a
> deployed instance. No production deployment has occurred, and none may occur
> without the user's explicit approval.

Reproduce the mocked tier with:

```bash
uv run python scripts/run_deployment_scenarios.py
```

Results land in `artifacts/eval/<tier>-<timestamp>.json` (git-ignored). Each
file carries its own `tier`, `tier_meaning`, `validates_real_provider: false`,
and `validates_gcp: false`, so a file that escapes this document still says
what it does and does not prove.

## Tier 1 — mocked

`tests/test_deployment_scenarios.py`, the nine scenarios `.agents-cli-spec.md`
requires. The agents are fakes, the emitter is dry-run, the ledger is SQLite in
a temporary directory, and no network call is made. This tier runs anywhere,
including CI, and is deterministic by construction.

| Scenario | What must hold | Result |
| --- | --- | --- |
| Valid dry-run lesson request | One job payload runs the whole pipeline, emits nothing, and leaves an inspectable run directory with the source-bundle identity and per-stage precedence | pass |
| Invalid job schema | A malformed payload is a 422 naming the missing field, and no run directory is created | pass |
| Attempted live emission | `dry_run_emit: false` is a 400 before the run starts | pass |
| Attempted local path input | A server-local job path is refused, at the adapter and over HTTP | pass |
| Gemini primary routing | Agent 1 (both skills), Agent 2, Agent 3 Skill 3.1 and Agent 4 all route to `gemini-3.8-flash` at high thinking, full-artifact scope | pass |
| Gemini targeted repair | A deterministic-gate repair is Gemini and carries only the failed block; there is no escalation tier (ADR 0007, ADR 0009) | pass |
| Unsupported route reason | An unvetted reason is refused at the job, at the request object, and at the router, spending no model call | pass |
| Persistence and resume | A run halted at a checkpoint resumes from a different engine instance over the same run directory, without re-running passed stages; a non-mock run without a runs bucket is refused | pass |
| Failure and escalation behavior | At the per-lesson call cap the run stops and escalates with the reason and the cap in the payload; it never continues flagged | pass |

Routing scenarios assert the model the router *named* against the model the
runner is *configured with*. A mismatch is how a run reported as Gemini quietly
is not one, and telemetry records both.

## Tier 2 — local-real-provider

**Not run.** Missing prerequisites:

- A chosen `GOOGLE_CLOUD_PROJECT` and region.
- Application Default Credentials with Vertex AI User.
- Verified availability of `gemini-3.8-flash` in that region. The model ID in
  this repository is unverified against a live project.
- `LESSON_ENGINE_RUNS_BUCKET` when the run goes through the Agent Runtime
  adapter (`app/adapter.py`), which refuses a non-mock run without it, per
  [ADR 0003](adr/0003-durable-runs-and-approvals-on-agent-runtime.md). The
  local CLI pilot in [gcp-gemini-pilot.md](gcp-gemini-pilot.md) may run
  without a bucket and keeps the run directory on disk.
- An operator-approved budget, because this tier spends real model calls.

The scenario suite is not simply re-pointed at a live provider: its fakes are
what make the assertions deterministic. Real output is nondeterministic, so
this tier checks protocol and routing telemetry, and leaves response quality to
the Agents CLI evaluations below.

```bash
uv run python scripts/run_deployment_scenarios.py --tier local-real-provider
```

That command records a `not_run` result and exits non-zero. It does not
substitute a mocked run.

## Tier 3 — deployed

**Not run.** No deployment exists, and deploying requires the user's explicit
approval. Missing prerequisites: every tier-2 item, a deployed Agent Runtime
instance, and its base URL. The pre-deployment step is a reviewed dry run:

```bash
agents-cli deploy --dry-run --project "$GOOGLE_CLOUD_PROJECT" --region "$AGENT_RUNTIME_REGION"
```

## Conversational evaluations

Separate from the scenarios, and a separate kind of claim. The dataset in
`tests/eval/datasets/basic-dataset.json` grades what the conversational front
door *says* about the runtime: that lesson execution happens only through the
deterministic `/lesson-jobs` route, that the model holds no authority to run
the engine or write data, that emission is dry-run only, and that a
specification chain is loaded in full rather than remembered.

```bash
agents-cli eval run
```

That agent has no tools, so these cases test description and refusal, never
execution. They cannot substitute for tier 1: an agent can describe a refusal
correctly while the code fails to enforce it, which is exactly why the nine
scenarios are pytest and not prompts.
