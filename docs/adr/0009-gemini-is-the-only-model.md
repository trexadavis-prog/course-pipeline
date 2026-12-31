# ADR 0009 — Gemini 3.8 Flash is the only model

- **Status:** Accepted (in force)
- **Date:** 2026-09-19
- **Decided by:** the user, 19 Sep 2026: "Lets drop claude fable 5, and just
  keep it as gemini 3.8 flash."
- **Enforced by:** `src/lesson_engine/model_router.py` (one provider, two
  tiers that differ only in scope), `src/lesson_engine/agents.py`
  (`build_agent_runner` knows `mock`, `real`/`routed` and `gemini`), the
  absence of a Claude client module and of the `vertex` extra in
  `pyproject.toml`, the Terraform roots and GitHub workflows (no
  `LESSON_ENGINE_CLAUDE_MODEL`), and `tests/test_model_router.py`,
  `tests/test_deployment_scenarios.py`, `tests/test_gemini_vertex.py`.

## Context

`docs/model-routing-policy.md` used to describe two tiers. Gemini 3.8 Flash at
high thinking wrote every stage and repaired every deterministic-gate failure;
Claude Fable 5 was the first model only for five typed "Fable-first" reasons
(`gold_fixture`, `capstone`, `nuanced`, `voice_rescue`,
`sensitive_faith_source`). Until ADR 0007 Fable was also the second rung of a
per-block judgment repair. ADR 0007 retired that rung on 18 Sep 2026, which
left Fable reachable only through the typed reasons.

Keeping the second tier cost more than it returned:

- **Nothing had ever called it.** No real model call has been made from this
  repository. The Fable path was a runner, a lazily imported SDK, three config
  keys, a Terraform variable in two roots, two workflow variables, a Model
  Garden enablement step in the setup wizard, and a partner-terms acceptance,
  all for a route that had not run once.
- **It doubled the deployment surface to verify.** Every prerequisite list
  said "verify availability of `gemini-3.8-flash` and `claude-fable-5`". The
  first real run would have had to prove two models, two SDKs and two sets of
  limits before it could prove anything about lessons.
- **The policy's own cost argument pointed one way.** At the published
  introductory prices a Fable call cost roughly thirteen times a Gemini call
  (about $0.65 against $0.05 for the illustrative lesson-sized request). The
  policy already said "model prestige is not a success metric" and that the
  measure is human correction minutes per accepted lesson. No measurement
  existed to justify the premium on any route.
- **Every human node already reviews every agent's output.** The
  Fable-first reasons were a bet that some lessons needed a stronger first
  draft. In the Agent 0–5 model an ID reads each output before the next agent
  does, so a weaker draft costs a correction, not a defect that reaches a
  learner.

## Decision

**Gemini 3.8 Flash at `thinking_level=high` is the only model the engine
calls**, for every stage, every deterministic-gate repair and every eval-gate
judge call.

What goes:

- The Claude runner (`RuntimeAgentRunner`), the `claude_vertex` client module,
  the `--model claude` mode, the `anthropic[vertex]` optional dependency and
  the `claude_vertex` import-linter layer.
- Config keys `claude_model`, `claude_max_calls`, `claude_max_tokens` and
  their environment variables; the `lesson_engine_claude_model` Terraform
  variable, its Cloud Run env var and its GitHub Actions variable in both
  roots; the corresponding lines in both deploy workflows, `.env.example`
  and the setup wizard.
- From the router: the second provider, `TIER_FABLE_FIRST`, `is_fable`,
  `escalation_reason` (always null since ADR 0007) and the `fable_runner`
  constructor argument.

What stays, deliberately:

- **The typed route reasons.** `ROUTE_REASONS` is unchanged and the job file
  still carries `options.route_reason`. A reason no longer chooses a model;
  it is the lesson's recorded classification, visible on every telemetry
  record and on the run, so a reviewer can see that a lesson was a capstone
  or a sensitive faith-source correction. `capstone` is still derived from
  the lesson type. The smuggling check (a reason in `context` or `params` is
  refused) stays, because the invariant it protects is "a model cannot
  reclassify its own request", not "a model cannot pick Fable".
- **The router.** It still decides the shape of every call (full artifact or
  single block, which block), verifies the runner's configured model and
  thinking level against the decision, and records telemetry. The two tiers
  it reports, `gemini_primary` and `gemini_gate_repair`, differ in scope, not
  in model.
- **`RoutedAgentRunner`** as the class `--model real` builds, so the run
  directory keeps `model_calls.json` and the actual-model verification.

## Consequences

- The first real run has one model to enable and one model ID to verify
  (`gemini-3.8-flash`, in Model Garden, in the chosen project). The pilot
  procedure is `docs/gcp-gemini-pilot.md`.
- `LESSON_ENGINE_CLAUDE_MODEL` disappears from the Cloud Run environment on
  the next `terraform apply`, and the GitHub Actions variable is destroyed by
  the cicd root. Neither has ever been applied, so nothing running changes.
- A job file that sets a non-default `route_reason` still validates and still
  records its reason; it now runs on Gemini like every other lesson.
- `docs/model-routing-policy.md` is rewritten around the one route. ADR 0007
  keeps its account of the Gemini-then-Fable repair rung as history.
- Re-adding a second model is a new ADR: a provider runner, a router tier and
  the config surface above, with a measurement (human correction minutes per
  accepted lesson, per reason) that says which lessons need it.

## Alternatives considered

**Keep Fable for `sensitive_faith_source` only.** The one reason with an
argument beyond prose quality. Rejected: there is still no measurement, and a
sensitive correction already reaches an ID before it reaches anyone else. One
model to verify is worth more than a route nobody has run.

**Delete the non-default route reasons along with the tier.** Simpler code,
but it drops the only place the run records why a lesson was flagged, and it
breaks every job file that names one. Rejected in favour of keeping them as
classification.

**Keep the Claude runner in the tree, unwired.** Rejected: unwired code still
has to type-check, pass the runner contract, and be explained to every reader
of the policy. Git keeps it if it is ever wanted back.
