# ADR 0021 — The filming hand-off

- **Status:** Accepted (design only; nothing built on either side)
- **Date:** 2026-10-12
- **Decided in:** #97, on the course-builder map (#83).
- **Builds on:**
  - ADR 0012: the LMS owns every artifact.
  - ADR 0013 §5: the "doesn't match the filmed video" flag.
  - ADR 0016: the Sign-off permission.
  - ADR 0017: the PM pastes the video links into the Learn It fields.
- **Changes:**
  - ADR 0017 §2: links can be pasted after film sign-off, not only at it.
  - ADR 0017 §5: Ready to publish also waits for every Learn It link.
- **Settles:** the filming hand-off item from the map's "Not yet specified"
  list.

## Context

Filming stays outside the pipeline. PM Film and Sign-off is the node where the
lesson comes back in, and it is what lets Agent 3 start. Agents 3 and 4 never
read the videos.

In the LMS, a video is a `video_url` field that holds a YouTube or Vimeo link.
`parseVideoUrl` turns the link into an embed. So the "video ID" the map asked
about is that link.

Editing a video often takes longer than filming it.

## Decision

1. **Film sign-off means "it's been filmed".** The video links don't need to
   be in yet, and Agent 3 can start right away.
2. **Links can be added after sign-off.**
   - Any builder user can paste a link into an empty Learn It video field.
   - Only a Sign-off holder can change a link that's already filled, because
     that's a re-film.
3. **"Ready to publish" stays locked until every Learn It video field has a
   link.** Students never see a lesson with a missing video.
4. **Every link is checked with `parseVideoUrl`.** It must be a valid YouTube
   or Vimeo link. Nothing calls YouTube or Vimeo to check that the video
   exists; the PM can see that in the preview.
5. **Sign-off records which script versions were filmed.** The PM doesn't
   pick them.
   - The filmed version of the Step 1 script and of Reason & Relate is their
     text at the moment Eval Gate 1 was settled. That is what the studio
     received: Eval Gate 1's findings must be fixed before filming
     (ADR 0016 §7).
   - An approved script can still be edited (ADR 0012 §3), including during
     filming. So if either script changed after Eval Gate 1 was settled, the
     PM sees what changed at sign-off, and the step starts out flagged
     "doesn't match the filmed video" (decision 7).
   - This record is what the flag compares against.
6. **The engine keeps no copy of the links.** They live only in the LMS
   lesson, because no agent reads them.
7. **Only Sign-off holders can clear "doesn't match the filmed video".**
   They clear it by confirming the edit is fine with the current video, or
   by pasting the re-filmed link. Either way, the filmed script versions are
   recorded again.

## Consequences

- **The LMS needs:**
  - a link check on Learn It video fields, using `parseVideoUrl`
  - a "Ready to publish" check that every Learn It field has a link
  - the script text as it stood when Eval Gate 1 was settled, stored with
    the film sign-off, and a view of what changed since, shown at sign-off
  - a Sign-off check on changing a filled link and on clearing the flag
- **The engine changes nothing.** Film sign-off is a checkpoint, and the
  links never reach it.
- **The item comes off the map's "Not yet specified" list.**
