# Model routing policy

This is the source of truth for choosing a generation model. Since 19 Sep 2026
there is one: **Gemini 3.8 Flash** (`gemini-3.8-flash`) with
`thinking_level=high`, for every stage, every deterministic-gate repair and
every eval-gate judge call ([ADR 0009](adr/0009-gemini-is-the-only-model.md)).
The code that enforces it lives in `src/lesson_engine/routing.py` (typed
reasons and classification) and `src/lesson_engine/model_router.py` (decisions,
block scoping, dispatch, telemetry).

What the router still decides, now that it no longer picks a model, is the
**shape** of each call: full artifact or single block, which block, and what
is recorded about it. Those decisions are the ones a reviewer needs to trust a
run directory, and they are made by code, never by a model.

## Typed route reasons

A route reason is a typed field, never a free-form string. It no longer
chooses a model; it is the lesson's classification, recorded on every call so a
reviewer can see it in `model_calls.json` without re-deriving it. The complete
set is:

| Reason | Who may set it | Effect |
| --- | --- | --- |
| `standard` | Default | Recorded on every call |
| `gold_fixture` | Job file `options.route_reason` | Recorded on every call |
| `capstone` | Job file, or derived from `lesson.lesson_type` | Recorded on every call |
| `nuanced` | Job file | Recorded on every call |
| `voice_rescue` | Job file | Recorded on every call |
| `sensitive_faith_source` | Job file | Recorded on every call |

Rules the code enforces:

- `JobFile.from_dict` rejects any `options.route_reason` outside the six
  reasons above. There is no engine-only reason: the judgment-repair reason
  that used to exist went with the judgment rung (ADR 0007).
- `AgentRequest` carries `route_reason` as a validated field. A `route_reason`
  key placed in `context` or `params` is refused by the router with an error,
  so a reason cannot be smuggled in through a dictionary.
- A model never reclassifies its own request. The reason travels from the job
  file, through the runner, onto every request for that lesson.

The five non-default reasons are kept because they name situations a reviewer
wants flagged on the run, and because job files already carry them. They are
the natural place to hang a per-reason policy again if one is ever wanted; that
would be a new ADR, not a code path a caller can reach by passing a new string.

### Derivation

One derivation exists, because the repository provides a basis for only one:

- **Capstone.** A lesson whose `lesson_type` is `unit_capstone_review` (or the
  short form `capstone`) is classified `capstone` when the job did not request
  a different reason. Basis: the registry treats the capstone as a distinct
  lesson type with its own spec (`CLAUDE.md`, "Registry row").

An explicit job request outranks the lesson-type derivation. `nuanced`,
`voice_rescue`, and `sensitive_faith_source` have no derivation; an
instructional designer states them in the job file. The classification and its
source (`job`, `lesson_type`, or `default`) are recorded on the run.

## The one route

Use Gemini 3.8 Flash with `thinking_level=high` for every stage under every
reason, for every eval-gate judge call (`eval_gate` purpose), and for every
deterministic-gate repair (`repair` purpose). The deployment names the model
once, in `LESSON_ENGINE_GEMINI_MODEL`, and the router is built from the
runner's configured model so the two cannot drift apart silently (see
"Actual-model verification").

Run the normal deterministic structure, repetition, sourcing, faith, and
language gates after generation.

## Block-scoped repair

When a deterministic gate fails, the ladder works per block rather than per
artifact. The failing block, alone, goes back to the stage's own agent with the
specific violations quoted; each attempt is its own request and its own charge
against the lesson's call budget, up to the registry row's `retry_cap`. A
failure still standing after that escalates to Teams. There is no second model
tier and nowhere to configure one. (Until 18 Sep 2026 a judgment rung ran a
Gemini-then-Fable repair per block; ADR 0007 retired it along with the critic
whose findings it repaired. ADR 0009 then removed Fable from the stages too.)

The router enforces the same shape from its side: a `repair` request must
name exactly one failed block, and one that names none or several is refused.

For single-block scope the dispatcher rewrites the outgoing request so that
`current_output` contains only the failed block and `inputs` is empty. The
governing specs, the failed rule details, and the read-only ledger tool are
still provided. The returned block is merged through the existing
block-addressed correction and single-writer paths.

## Actual-model verification

The dispatcher checks, before every call, that the runner it is about to
invoke exposes a configured `model` (and `thinking_level` where the runner
has one) equal to the routing decision. A mismatch is an error, not a logged
warning. Runners with no `model` attribute (test fakes) are dispatched but
recorded as unverified and mocked, so a mocked run can never be mistaken for a
real provider run in the telemetry.

## Required telemetry

Every model call appends one record to `stages/<stage>/model_calls.json` in
the run directory:

| Field | Meaning |
| --- | --- |
| `provider`, `model` | The decision |
| `actual_model`, `model_verified` | What the runner reported, and whether it matched |
| `thinking` | Thinking or effort setting |
| `stage`, `purpose`, `attempt` | Where in the ladder the call happened |
| `route_reason`, `tier` | The lesson's classification, and which rung of the policy shaped the call (`gemini_primary` or `gemini_gate_repair`) |
| `failed_block`, `scope` | Target block when repairing; `single_block` or `full_artifact` |
| `input_tokens`, `output_tokens`, `call_count` | Usage as reported by the runner |
| `estimated_cost` | A number from the configured estimator, or the string `unavailable` |
| `mocked` | True when the runner was a fake |

Costs are not hardcoded. `RoutedGeneratorRunner` accepts a cost estimator
callable; when none is configured, or the estimator declines, the record says
`unavailable` rather than guessing. Prices are configuration, verified against
the provider's published rates at deployment time.

Model prestige is not a success metric. Evals should compare total model cost,
gate pass rate, repair count, and measured human correction minutes per accepted
lesson.

## Illustrative cost

As of 6 September 2026, the published introductory Gemini 3.8 Flash price is
$0.75 per million input tokens and $3.75 per million output tokens. The figure
is illustrative only; the engine does not embed it.

For 25,000 input tokens and 8,000 output tokens, without caching or batch
discounts: `(25,000 × $0.75 / 1M) + (8,000 × $3.75 / 1M) = $0.04875`,
approximately **$0.05** per call.

Thinking tokens, caching, regional pricing, and future price changes can alter
the actual bill. Verify prices before deployment using the
[Gemini 3.8 Flash documentation](https://ai.google.dev/gemini-api/docs/latest-model).
