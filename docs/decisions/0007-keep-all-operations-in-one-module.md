# 0007: Keep all operations in one module

- **Status:** Accepted
- **Date:** 2026-12-26
- **Phase:** 1

## Context

joinwright's manifest records one of our operations as `module:Class` with its fields. Renaming or moving one after 0.1.0
breaks the projects that used it. See section 7 of the [brief](../proposals/phase-1-brief.md), which also has what counts as already there and what is a
conflict for each operation.

## Decision

Everything is in `joinwright_docker.ops`, and the classes are defined there:

- the functions `set_env`, `set_arg` and `set_label`, which return a `SetKey`;
- the classes `AddInstruction`, `AddPackage`, `CopyFromStage` and `AddStage`;
- the names `LAST` and `GLOBAL`.

`SetEnv` and the `experimental` module are removed in Phase 2.

## Alternatives considered

- **Let authors write `SetKey` themselves**: they would have to know how our keys are built.
- **`COPY --from` as an `AddInstruction`**: `--from=nginx` may be a stage or an image, and only the author knows which.

## Consequences

- Names and fields can still change until 0.1.0, and not after.
- Whether `AddPackage` takes a version is in [0008](0008-leave-versions-out-of-addpackage.md).
