# 0004: Stop when a stage is gone

- **Status:** Accepted
- **Date:** 2026-12-26
- **Phase:** 1

## Context

Someone may rename or delete a stage after a generator edited it. The kind of error we raise decides whether joinwright
stops, or counts the edit as removed by hand. See section 4 of the [brief](../proposals/phase-1-brief.md).

## Decision

Stop, and list the stages there are, on the first run and on later ones. `--keep` goes on without the edit.

## Alternatives considered

- **Count it as removed by hand**: joinwright warns once and skips the edit. In a trial, a later run with a new value then
  said nothing, while the old value was still in the renamed stage.

## Consequences

- Someone who deleted a stage on purpose has to change the generator's options, or use `joinwright forget`.
- **Known gap:** if a stage is added after the one `LAST` meant, joinwright warns once that the edit was removed by hand, and
  then skips it, also with a new value. The backend can't tell, since it only sees the file as it is now. The docs
  should say to use a name where there is one.
