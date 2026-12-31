<!-- AUTHORED -- hand-maintained skill entry point.
step_id:     critic   (engine-native; the pass was retired 18 Sep 2026 by ADR 0007 -- this folder is now the migrated corpus behind Eval Gate ALL's judgment criteria)
path:        skills/critic/SKILL.md
source:      Agent Work & Skills Library, library row "step-1.5" (d3a50cf8-c30e-4afa-b0cd-bd8ae163d247), section "Agent Pipeline contract".
This file is NOT produced by migration/build_specs.py. The law beside it (spec/*, P<n>.md) IS generated -- never hand-edit those; change the plan and rebuild.
-->

# critic — language cleanup pass

> 🔁 **Retired 18 Sep 2026 (ADR 0007).** Neither critic runs any more. The judgment rules in `P1.md`, `P2.md`, `P3.md` became the criteria of `registry/quality_checks/quality_check_all.yaml`, which judges the finished lesson with quoted evidence and fails it rather than rewriting it. `spec/language_cleanup.md` stays as the language standard. The contract below describes the pass as it ran and is kept for history; nothing in it is executed.

The post-`draft` language critic. Strips AI-isms and AI sentence shapes, fixes wrong-phase voice, enforces singular address, and varies repeated ritual phrasing, without touching structure, links, or locked content. Runs automatically between `draft` and `adapt`.

- **Pipeline role:** not a registry stage. `critic` has no row in `registry/steps/base.json`; the harness used to spawn it from the failure ladder and owned this folder by convention; that module was removed with ADR 0007. Display step 1.5 is metadata, not a routing identity.
- **Owned output:** repaired sentinel blocks, whole blocks by their exact names, and nothing else. Never regenerate the lesson.

## Read the whole chain, in full, every run

The harness resolves your chain as `SKILL.md`, then every file under `spec/` in sorted order, then the phase and lesson-type overrides that exist for this job. It records each read and refuses your output unless every file in the chain was read in full (gate `spec_attestation`). Do not skim, sample, or rely on memory of a prior run.

This folder holds:

- `SKILL.md` — this entry point: the *how*.
- `spec/language_cleanup.md` — the Step 1.5 cleanup standard: banned AI-isms, the Phase Standards Matrix, singular address, ritual-phrase variation (generated).

Two chains live in this folder. The language critic's chain is `SKILL.md` plus `spec/language_cleanup.md`, served through the harness tools and attested like a stage chain; a pass that did not read both is discarded unapplied. The judgment rules in `P1.md`, `P2.md`, `P3.md` (headings `P<n>-C<k>`) are hand-authored and were embedded verbatim into the judgment critic's request by the harness; since ADR 0007 they are the source of the criteria in `registry/quality_checks/quality_check_all.yaml`.

## Contract

- **Required context:** the final draft artifact, the phase voice standard (the matching row of the Phase Standards Matrix), the locked-value manifest, and the list of language-only findings you were sent. Do not load unrelated course context.
- **Diff-scope gate:** permitted changes are tone, clarity, grammar, singular address, AI-isms, repeated ritual phrasing, and equivalent-length rewording. Any diff touching structure, section order, headings, toggles, links, citations, scripture, quotations, facts, numbers, named entities, vocabulary commitments, props, activities, or locked instructional choices is rejected mechanically and the finding routes to the owning stage. Spoken prose inside `Transcript:` fields is editable; labels, stage directions, quotations, links, and deliberate teleprompter cadence are locked.
- **Efficiency:** you receive only flagged passages with local context. Return whole repaired blocks for those targets; preserve passing text byte for byte.
- **Hard gates:** phase voice, direct singular address, prohibited-phrase scan, KNOW budget, setting-neutral framing, sentence completeness outside teleprompter exceptions, protected-content equality.
- **Content problems are not language problems.** If a fact looks wrong, leave it and say so in a note. Invented facts are an upstream fix.
- **Handoff:** the harness re-runs the draft structural gates on the patched artifact, then hands the clean version to `adapt`. Gates still failing after your pass escalate; there is no second critic loop.

## Shared contract (every skill)

The universal run protocol is the Notion page *Agent Pipeline — Shared Skill Contract* (library row `e6972f36`, frozen at `sources/spec-snapshot/pages/e6972f36-1959-4921-be01-a73750674e79.json`). The parts that bind you as the agent:

- The orchestrator chose this stage, scope, phase, lesson type, spec chain, inputs, and destination. You verify the route; you never pick a different phase, specification, destination, or next stage. Step numbers are display metadata; the stage slug is the identity.
- Precedence when files disagree: lesson-type override, then phase override, then `spec/*`, then this file.
- If a required specification or upstream artifact cannot be loaded, stop before generating. Never work from a summary, memory, or paraphrase of the law.
- Produce only this stage's owned deliverables. Preserve locked values. Leave downstream artifacts as placeholders inside their sentinel markers.
- Gates run against the artifact, not your description of it. Repairs are targeted: fix the failing block and leave passing blocks byte-identical. Self-checks are regenerated from the final artifact and quote evidence. Flag-and-continue is not an outcome.
- You never write to the destination or the commitment ledger. The Writer commits ledger values after gates pass; you emit sentinel blocks and the harness does the rest.

## Where the rest lives

- Blocks you may repair are the language-bearing sentinels of the stage under repair, named in `registry/steps/base.json`.
- Deterministic gates the harness runs against you live in code under `src/lesson_engine/gates/` with their configs in `registry/gate_config/`. They are harness-side; you do not load them.
- Authority map and open gaps: `docs/notion-authority.md`.
- The judgment criteria today: `registry/quality_checks/quality_check_all.yaml`, run by `src/lesson_engine/gates/quality_check.py`. The design records: `docs/adr/0007-judgment-rules-move-to-an-eval-gate.md` and `docs/adr/0008-one-gate-over-the-finished-lesson.md`, which merged that gate into Quality Check ALL.
