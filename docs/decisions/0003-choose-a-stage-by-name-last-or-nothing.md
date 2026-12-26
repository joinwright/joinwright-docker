# 0003: Choose a stage by name, LAST or nothing

- **Status:** Accepted
- **Date:** 2026-12-26
- **Phase:** 1

## Context

An edit has to say which stage it's for. Of 253 public Dockerfiles, 92 have several stages, and in 51 of those the last
one has no name. See section 3 of the [brief](../proposals/phase-1-brief.md).

## Decision

- `stage="build"` is the stage with that name, in any case. If two have it, stop.
- `stage=LAST` is the last stage. It's recorded as `"@last"`.
- No `stage` means that the file has only one. If there are more, stop and list them.
- `stage=GLOBAL`, only for `ARG`, is the part before the first `FROM`. It's recorded as `"@global"`.

## Alternatives considered

- **By number as well**: a stage added above would silently make the number mean another one.
- **By name only**: more than half of the files with several stages would have to be changed first.

## Consequences

- Docker refuses `@` in a stage's name, so the recorded names can't clash with a real one.
- A generator without `stage` stops as soon as anything adds a second stage.
- Giving the same stage another way, such as `LAST` instead of nothing, makes it a different edit. joinwright then warns
  about the old one, even if nothing changed in the file. The docs should mention both.
- How no `stage` is recorded is in [0009](0009-record-a-missing-stage-as-only.md).
