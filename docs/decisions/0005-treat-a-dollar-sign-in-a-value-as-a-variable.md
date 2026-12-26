# 0005: Treat a dollar sign in a value as a variable

- **Status:** Accepted
- **Date:** 2026-12-26
- **Phase:** 1

## Context

A third of the `ENV` values in the collected files have a `$`. Phase 0's `SetEnv` refuses them. See section 5 of the
[brief](../proposals/phase-1-brief.md).

## Decision

`$` starts a variable, as in a Dockerfile, and `\$` is a dollar sign. Everything else is taken as it is: spaces, quotes,
`#` and other backslashes are quoted or escaped for the author.

Two values are the same if Docker reads the same from them, such as `PORT=8080` and `PORT="8080"`.

## Alternatives considered

- **Always a dollar sign**: no value could refer to another one.
- **The value is Dockerfile text**: every author would have to know Docker's quoting rules.

## Consequences

- Python has its own rule for `\$`, so examples write `r"\$5"`.
- The variables a value refers to have to be set above it: see
  [0006](0006-put-new-values-at-the-top-of-the-stage.md).
