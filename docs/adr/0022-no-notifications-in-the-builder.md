# ADR 0022 — No notifications in the builder

- **Status:** Accepted (design only; nothing built or removed yet)
- **Date:** 2026-10-12
- **Decided in:** #98, on the course-builder map (#83).
- **Builds on:**
  - ADR 0005: the review desk and its notifier.
  - ADR 0016 §8: no notifications for now; the review list is the only
    signal.
- **Settles:** the notifications item from the map's "Not yet specified"
  list.

## Context

ADR 0016 retired the engine's Teams notifier for the builder and said
notifications would come back in a later ticket. This is that ticket.

Two separate things send messages:
- **The engine's notifier.** This is `notifier.py`, with its `TeamsNotifier`
  webhook adapter. It posts review-page links when a run halts.
- **The LMS's own notification system** (`Host LMS-Api/Notifications/`). It sends
  bell, push and email notices to students and families, such as the daily
  family digest and safety holds. The builder has never used it.

The user's view: the builder doesn't need a messaging system at this point.

## Decision

1. **The builder sends no notifications.** There is no bell, push, email or
   Teams message. The review list across all courses stays the only signal.
2. **The engine's notifier is retired.**
   - In the builder, the engine posts nothing to anyone. Halts reach people
     only through the review list.
   - The notifier stays wired on the Notion path until that path retires.
   - Removing the code is a build-spec task.
3. **The LMS's own notification system is out of scope.** It serves students
   and families. Nothing here changes it, and the Example Academy-Worldwide repos are
   read-only from this project.

## If notifications come back

They should be new types in the LMS's existing notification system, not a
new system. The user's answers in #98 are the starting point. They are not a
decision:

| Event | Who hears | Default channel |
| --- | --- | --- |
| A PM node or the Eval Gate ALL re-confirm is waiting | Every Sign-off holder | Bell |
| An ID node is waiting | Every builder user, switched off by default | Bell |
| A lesson stops (gates still fail, cap reached, engine error) | The person whose action started the step, plus Sign-off holders when it's the cap | Bell |
| Someone took over your edit lock | You | Bell |
| A re-run or send-back you asked for has finished | You | Bell |

Each person could change their own channels in the LMS.

## Consequences

- **ADR 0016 §8 stands,** and is now final rather than "for now".
- **The build spec removes `TeamsNotifier` from the builder path.** The
  `Notifier` seam can stay for the Notion path.
- **The item comes off the map's "Not yet specified" list.**
