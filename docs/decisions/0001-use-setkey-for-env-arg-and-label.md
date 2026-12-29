# 0001: Use SetKey for ENV, ARG and LABEL

- **Status:** Accepted
- **Date:** 2026-12-26
- **Phase:** 1

## Context

With joinwright 0.2.0, a package's own operation is never updated in place: its record is matched on every field,
the value included. Of joinwright's operations, `SetKey` can be updated and overwritten.
See section 1 of the [brief](../proposals/phase-1-brief.md).

**Since then:** joinwright 0.3.0 updates a package's own operations too, if the backend has `identity()` and `replace()`.
The decision stays: `SetKey` describes these values well, and the other operations can now be updated as well.

## Decision

- `ENV`, `ARG` with a default, and `LABEL` are set with joinwright's `SetKey`. The key is the stage, the instruction and
  the name, such as `("build", "ENV", "PORT")`. Values are strings.
- Two cases use our own `AddInstruction` instead: a value that extends itself, such as `PATH=/x:$PATH`, and an `ARG`
  without a default.
- A value may refer to its own name only if an `ARG` with that name is above it in the stage. The backend checks this,
  since it sees the file.
- Everything else gets our own operations.

## Alternatives considered

- **Our own operations for everything**: no value could be changed with joinwright 0.2.0.
- **joinwright's operations for everything**, such as `InsertInto`: it bends them to things they don't describe.

## Consequences

- Values can be updated in place from Phase 2 on. The backend has to define `identity()` for that.
- `AddInstruction`, `CopyFromStage` and `AddStage` can be updated with joinwright 0.3.0, which this package requires. Phase 4
  and 0.1.0 don't have to wait for anything.
- `Dockerfile.toml`, `.json` and `.yaml` go to joinwright's own backends, so they can't be edited.
