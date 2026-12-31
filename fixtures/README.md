# Fixture and quality-oracle catalog

This directory implements the rules from the Notion page **Agent Pipeline —
Fixture & Quality Oracle Policy** (`5cc3ed6c-870b-4bb5-9106-e74fd006e8d6`).

- `structure/` proves parser or importer shape only.
- `content/` proves a declared piece of instructional content.
- `negative/` intentionally contains one defect and names the gate that must fail.
- A `quality_oracle` is created only by the promotion policy in
  `lesson_engine.oracles`; passing automated gates alone is insufficient.

Every `*.fixture.json` file pins its artifact by SHA-256. A validated oracle also
pins the LMS schema, curriculum specifications, source artifacts, validation
run, evidence, date, and human validator. Any changed pin makes it stale until
it is revalidated.

The GEO P3 U2 L2 entry remains a candidate. Its full Notion export is frozen
locally with two PDFs and two PNGs, and every file is SHA-256 pinned. Package
re-read, importer verification, and human approval are still outstanding; the
two PNGs also contain visibly overlapping labels. It must not be copied into
`quality_oracle` or described as an approved golden yet.

## Eval gate examples

`eval_gates/` holds good and bad examples for Eval Gates 0, 1 and 2 as
`*.example.json` records with an expected verdict and the criterion ids that
must fail. They are a separate schema from the fixture catalog above and are
never promoted to oracles; see `eval_gates/README.md`.
