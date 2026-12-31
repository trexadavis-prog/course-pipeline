# Eval gate examples

Good and bad examples for the three hand-off eval gates and for the
whole-lesson gate, one record per example, under `eval_gate_0/`,
`eval_gate_1/`, `eval_gate_2/` and `eval_gate_all/`. They are the judge's
worked examples: what a PASS looks like, what a FAIL looks like, and which
criterion is expected to fail. The first set was supplied on 19 Sep 2026 and
is recorded here verbatim.

`eval_gate_all/` is different in kind from the other three. Its gate judges a
finished lesson with `retry_cap: 0`, so a bad example there is not a defect on
its way to a repair — it is a lesson that would have shipped. The first set of
those came from one real pre-edit draft (`History P3 L1 Before Edits`,
supplied 21 Sep 2026): the records split it by defect, and each says whether
the defect is caught by a criterion, caught earlier by a deterministic gate,
or caught by nothing.

That gate's set is a **before/after pair of the same lesson**. Both drafts of
`History P3 L1` were supplied on 21 Sep 2026 — the ID's pre-edit draft and the
one they signed off after editing. The bad records split the pre-edit draft by
defect; the good records are the repairs, pinned from the post-edit draft and
paired to the defect they close. One bad record,
`gateall-ai-filler-survives-edit-bad`, is cut from the **post-edit** draft: an
approved script that still trips a criterion is the case a reviewer is most
likely to wave through, so it is kept.

The post-edit draft did not clear `hard_caps`, on the word budget and on the
Phase 3 `friend` term. Neither was recorded as a good example — a `good` record
may not carry a `gap`, and a passing record that quietly documents a failure is
worse than no record. Both are in
[`docs/followup-good-script-fails-hard-caps.md`](../../docs/followup-good-script-fails-hard-caps.md).
The `friend` half was ours and is now fixed: the cap scans a vocative rather
than the bare noun. The word budget went to the ID and came back on 21 Sep
2026 as a raised ceiling (`hard_max: 1300` for Phase 3), so the post-edit
draft clears `hard_caps` on both counts now.

These are **not** `*.fixture.json` records. The fixture catalog in the parent
directory pins whole artifacts by SHA-256 and promotes candidates to quality
oracles; an eval example is an excerpt with an expected verdict. The two
schemas are kept apart so `lesson_engine.oracles.FixtureCatalog` never reads
one of these by mistake (it globs `*.fixture.json`; these end in
`*.example.json`).

## Three kinds of record

| `kind` | `label` | Meaning |
| --- | --- | --- |
| `candidate` | `CANDIDATE` | A Notion page that is the nearest thing to a gold artifact. `notGoldBecause` says what stops it being called gold. No excerpt; `externalArtifact` points at the page. |
| `good` | `PASS` | A passing component or pattern. `exercisedCriteria` names the criteria it satisfies. |
| `bad` | `FAIL` | A defect preserved on purpose. `expectedFailingCriteria` names the registry criteria the judge must fail it on. |

Nothing here is labelled gold. Gold means a complete, validated,
version-pinned artifact, and that promotion goes through the fixture catalog's
policy, not through this folder.

## How a bad example is mapped

Every bad example carries the defect vocabulary it was supplied with
(`defectCodes`, upper snake case) **and** where that defect is actually caught
in this repository:

- `expectedFailingCriteria`: criterion ids from `registry/eval_gates/<gate>.yaml`
  (`EG0-C5`, `EG1-C3`, `EG2-C3`, ...). The test refuses an id that does not
  exist in the gate definition.
- `deterministicGates`: gate ids from the Python gate suite, or a pre-flight
  gate the gate map lists under `registry_external_gates`, with the finding
  codes expected, for defects a deterministic gate should catch before a judge
  call is spent (quiz format and counts, mostly).
- `gap`: set when no criterion rule and no deterministic gate owns the defect
  yet. A FAIL with an empty `expectedFailingCriteria` must say why.

`defectCodes` are a human vocabulary. They are not finding codes the engine
emits and nothing resolves on them.

## Gaps this set exposes

| Example | What has no owner today |
| --- | --- |
| `gate0-work-selection-developmental-bad` | No Gate 0 rule judges whether a chosen work fits the phase. EG0-C4's quote mentions developmental calibration; its rule does not. |
| `gate0-approval-missing-bad` | Approval is a review-node precondition, not a criterion. Cannot occur in the engine; real on the manual Notion path. |
| `gate1-prop-vague-bad` | Prop quantity and physical specification. `EXTRACT_PROP_EVIDENCE_COMPLETE` is `missing` in the gate map. |
| `gate1-source-artifact-duplicate-bad` | Provenance of the source lesson. Cannot occur in the engine, which reads the prior stage's named blocks. |
| `gate2-package-shape-wrong-bad` | An H1 `Lesson Quiz` heading is not caught. The format gate's page-heading check runs only once it finds `## Lesson Quiz`, so a wrong heading level also hides the missing Blueprint line. |
| `gateall-hook-invented-scenario-bad` | An invented scenario outside a labelled immersive moment. EGJ-C08 and its source (P3 §2.1) are both scoped to the immersive moment, so a fabricated hook or a mid-video "imagine you're…" passes. |
| `gateall-broken-media-link-bad` | **Half closed (#62).** `link_wellformed` now owns the malformed address and fails it deterministically. What is left is the cue that says "Picture of…" and points at a `.pdf`: EGJ-C14 is the only rule about a link matching its stated purpose and it is scoped to Explore modules, so that half needs a sourced sentence about media cues before any rule can exist. |
| `gateall-harrowing-event-handled-casually-bad` | Gravity. EGJ-C08 asks whether an immersive moment is real and concrete; a breezy treatment of a mass-casualty event satisfies it. No sentence in the Step 1 corpus is about reverence, so no criterion can cite one. |
| `gateall-reiteration-within-budget-bad` | Restatement of substance. Assigned to EGJ-C05, but its rule enumerates filler phrase shapes and there is no phrase to quote; the assignment rests on the word "repetitive" in the source quote. `word_budgets` is a per-lesson total and cannot see one padded paragraph. |
| `gate1-run-on-teleprompter-line-bad` | Sentence length on the prompter. EG1-C1 judges spacing, and a 69-word sentence correctly set as its own paragraph passes it. ID-26 covers the opposite defect. |
| `gate1-prop-roi-quantity-over-quality-bad` | Whether a prop earns its place. EG1-C3 asks only that it trace to a segment. The deck's rule is a per-unit budget, and `eval_gate_1` is lesson-scoped while `eval_gate_unit` reads only `vocabulary_terms` and `source_claims`. |

### Closed in the suite, 21 September 2026

One gap named its own fix and was built rather than raised: the
`gateall-broken-media-link-bad` address carries three literal spaces, so
`links.yaml`'s URL pattern — which stops at whitespace, by design, and which
both link gates share — matched it only as far as `…-The`, found no expiry
marker, and passed. `link_wellformed` (`src/lesson_engine/gates/links.py`,
code `malformed_link`) reads the rest of the filename back out of the line and
fails it before any model call, which is where the record said the check
belonged. It cites the same sentence EGJ-C18 does — P3 §E.1, "every fact,
story, statistic, name, date, and link … must be real and verifiable" — and
takes only the part of it the characters settle on their own. Whether a
resolvable address points at what the line claims is still the judge's.

### Closed by the ID, 21 September 2026

Two of the gaps this set exposed were questions for the ID rather than
missing rules, and both were answered the day after the drafts were supplied.

| Example | What was asked | The answer |
| --- | --- | --- |
| `gateall-learn-it-hands-off-to-next-lesson-bad` | Does the Reason & Relate hand-off ban also cover the end of the last recorded Learn It video? | Yes. `reason_and_relate_ending.applies_to_blocks` is now `[become_reason_and_relate, learn_it_scripts]` and the record is no longer a gap. The two forbidden phrases are unchanged, so the **post-edit** close ("Next time, we'll see… / I'll see you then.") still passes — it was approved, and banning its shape would need a sourced sentence. |
| *(no record — see the follow-up)* | The ID-approved draft runs ~1,240 Learn It words against a 1,000–1,100 band with `hard_max: 1200`. Is the draft over, or is the ceiling miscalibrated? | The ceiling is flexible. 1,200 stands as the target ceiling, 100 words over it fails, so Phase 3's `hard_max` is now 1300 and the approved draft passes. The band is unchanged. |

Both are written up in
[`docs/followup-learn-it-ending-handoff-scope.md`](../../docs/followup-learn-it-ending-handoff-scope.md)
and
[`docs/followup-good-script-fails-hard-caps.md`](../../docs/followup-good-script-fails-hard-caps.md).

## Pinning

`specVersion` pins the sha256 of the gate definition file the example was
written against, the same digest the engine stamps on every verdict. When a
gate definition changes, `tests/test_eval_gate_examples.py` fails until the
examples for that gate are re-read and re-pinned. That is the point: a
criterion renumbered or reworded silently invalidates the expectations here.

Regenerate the pins with:

```bash
.venv/bin/python -c "import hashlib,pathlib; [print(p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(pathlib.Path('registry/eval_gates').glob('eval_gate_*.yaml'))]"
```

## Source pages

| Pointer | Page |
| --- | --- |
| `notion:b20eef7a-6df9-4906-9760-dced5c63fea5` | Phase 1 Humanities Year 1 Course Map (American Classics), Step 0 |
| `notion:e2e2e1db-87f7-4de2-8553-c8649a78ee62` | Props List |
| `notion:a9e6e09d-6b70-4f5e-ad2d-a77e0a0ed074` | Lesson Plan (GEOL): P2_U2_L9, Minerals |
| `notion:c2bdd5f3-e40b-47ac-85ea-e05838b3a3d9` | Lesson Quiz (forbidden-source example) |

None of these pages has been fetched from this repository. The descriptions
are as supplied on 19 Sep 2026.

A second source was added on 21 Sep 2026: `Example Academy Scripts — Feedback and
Recommendations`, a production-team deck. It is the first source here written
from the camera's point of view rather than the curriculum's, and it contains
**no script text**, so the five records pinned from it carry illustrative
excerpts — each says so in its first rationale line. They are weaker evidence
than the History P3 L1 records and should be replaced with real passages the
first time one of these defects is caught in a live script. What the deck
raises that no rule owns, and the one item where it contradicts a live
criterion, are in
[`docs/followup-production-feedback-script-quality.md`](../../docs/followup-production-feedback-script-quality.md).

The `eval_gate_all` records cite no Notion page. Their source is two PDFs of
one Phase 3 lesson draft, both supplied on 21 Sep 2026 and held outside this
repository: `History P3 L1 Before Edits` and `History P3 L1 After Edits`
(Modern US History, Unit 1 Lesson 1). Each record's `source` names which draft
it is cut from. The excerpts here are the record of them. The measured
per-video word counts are taken the way `HardCapGate._word_budget` takes
them — `artifact.videos()` with prop-prep lines excluded, and the BECOME
Reason & Relate video not counted because it is outside `learn_it_scripts`
— so the two drafts' numbers are comparable with each other and with what
the gate would report.
