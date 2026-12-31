# ADR 0014 — The engine stays on GCP and reaches the LMS across clouds

- **Status:** Accepted (design only for the LMS side; nothing built there)
- **Date:** 2026-10-08
- **Decided in:** #95, on the course-builder map (#83).
- **Builds on:** ADR 0003 (durable runs on Agent Runtime), ADR 0009 (Gemini
  is the only model), and ADR 0012 (the LMS owns every artifact).
- **Unblocks:** #92, the contract between the LMS and the engine.

## Context

ADR 0012 makes the LMS the only home of every artifact, so the engine reads
from and writes to the LMS at every step. The LMS runs entirely on AWS, in
`us-east-1`: Host LMS-App, Host LMS-Api, Elastic Beanstalk, RDS MySQL, ElastiCache and
S3. The engine was built for GCP. It uses Agent Runtime, a Firestore ledger
and run store, the GCS run mirror, Terraform roots and agents-cli. It is
already deployed to Agent Runtime in `us-east1`, as `deployment_metadata.json`
records. The ticket was written before that deploy and says otherwise.

What decides it is that **one cloud crossing cannot be avoided.** Gemini 3.8
Flash is the only model (ADR 0009), and it is served from GCP. An engine on
GCP crosses to AWS to read and write the LMS. An engine on AWS would cross to
GCP for every model call instead, and the number of crossings per step is
about the same. The two regions are neighbours, so a crossing adds roughly
10–20 ms to a step whose model call takes tens of seconds. Moving the engine
would give up everything built for GCP without leaving a vendor behind.

There is no machine-to-machine authentication in Host LMS-Api today beyond a shared
`x-api-key` on two scheduled-task endpoints (#86). Permission checks pass on
any one of the listed permissions, and nothing is scoped to a course (#85).

## Decision

1. **The engine stays on GCP Agent Runtime.** It calls the LMS across clouds.
   The Firestore ledger and run store, the GCS run mirror and the Terraform
   stay as built.
2. **No long-lived keys cross between the clouds wherever federation
   exists.**
   - **LMS → engine** (for example, an ID approval that starts the next
     step): Workload Identity Federation. GCP trusts the LMS's AWS role, so
     no Google key file is stored in AWS.
   - **Engine → LMS** (reading and writing artifacts): a dedicated engine bot
     account in Host LMS-Api. Its credential lives in Secret Manager and never in
     code, images or logs.
3. **The engine's LMS credential reaches course-builder endpoints only.**
   That covers artifacts, review state and draft lessons. It also covers
   attempt counts for each quiz question, as plain numbers, for the correction
   path. It never reaches learner records or personal data, so no student
   data enters GCP.
4. **For now, the GCP project stays `notion-agents-502317`.** Moving it to an
   account owned by Example Academy-Worldwide is an open question on the map, not a
   decision.

## Consequences

- **Host LMS-Api needs three things from the LMS developer:**
  - an engine bot account
  - a narrower permission scope for that account than today's any-of checks
  - acceptance of the Workload Identity Federation setup for its AWS role on
    the GCP side

  All three go into the build spec.
- **#92 inherits both credential directions and the endpoint scope.** It
  decides the endpoints and payloads within them.
- **The "End state" in CLAUDE.md stays true as written.**
- **Who owns the GCP project stays open.** The engine's billing, access and
  audit sit in a project outside Example Academy-Worldwide until someone decides to move
  it.
