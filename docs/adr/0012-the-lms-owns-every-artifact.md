# ADR 0012 — The LMS owns every artifact

- **Status:** Accepted (design only; nothing built)
- **Date:** 2026-10-08
- **Decided in:** #87, on the course-builder map (#83).
- **Changes:** the "Working artifacts" row of CLAUDE.md's "Where everything
  lives". The run directory stops being the home of the artifacts and keeps
  only trajectories and run state. ADR 0003 still governs the run record and
  the ledger.

## Context

The course builder moves every human review node into the LMS (Host LMS-App and
Host LMS-Api), and IDs must be able to edit everything the agents write, from the
course map down to the lesson scripts. Once an ID can edit an artifact in the
LMS, one copy has to be the real one.

There were three options:

1. **The LMS owns every artifact.** New LMS storage holds them, and the engine
   reads from it.
2. **Split when the lesson is created.** The engine owns artifacts up to Agent
   5, and the LMS owns the lesson after that.
3. **The engine owns everything,** and the LMS lesson is a copy it refreshes.

The research for the map (#84, #85, #86) found:
- The LMS has nowhere today to store a script, a production handoff or a
  quiz bank.
- It runs entirely on AWS.
- It has users, roles and draft handling that the engine lacks.

Option 2 needed the least new LMS work. It was not chosen because the user
requires that **IDs can keep reading and editing while the engine is down**.
That needs the LMS to hold the text, and holding two copies would bring back
the question of which one is real.

## Decision

1. **The LMS holds the only real copy of every artifact**, from the Approved
   Course Map down to the lesson. The engine never keeps one between steps.
2. **The engine fetches the current text at the start of every step.** It
   records a hash of what it read in the trajectory, so a trajectory still
   proves what the agent saw. There is nothing to reconcile after an outage:
   the engine accepts whatever it finds.
3. **Approval does not freeze an artifact.** Saves update a working copy, and
   the artifact stays editable after approval. The next agent reads the
   current text, not the text as approved. Each approval records a snapshot
   (who, when, what) that stays in the history.
4. **The engine keeps the commitment ledger, the run record and the
   trajectories.** These are pipeline logic, and they never move into the LMS.
5. **The ledger is re-read from LMS text on every fetch.** An ID's edit to a
   prop, scripture or hook updates the ledger the next time the engine reads
   that artifact.
6. **An ID's edit that duplicates a claimed commitment is saved and flagged.**
   It is never refused and never takes the claim from the other lesson. The
   next engine read finds the collision, and the review node shows it to a
   person, who decides.

## Consequences

- **Host LMS-Api needs new storage** for artifacts, working copies and approval
  snapshots. That is work for the LMS developer, and the build spec has to
  describe it.
- **The engine on GCP would cross clouds at every step**, because the LMS is
  on AWS. Where the engine runs is now its own question on the map.
- **ADR 0003's "rows append only after gates pass" now has an exception.** A
  person's edit can bring a commitment into being without a gate. Decision 6
  keeps the constraint honest: a duplicate is surfaced to a person, never
  silently allowed and never silently resolved.
- **Approval snapshots give WikiSkill clean correction pairs:** what the
  agent wrote against what the ID approved. How they reach correction capture
  is decided on the WikiSkill ticket of the map.
- **Reading current text rather than approved text** means an edit after
  approval reaches every later agent that has not yet run. What happens to
  agents that have already run is the downstream-edits ticket's question.
