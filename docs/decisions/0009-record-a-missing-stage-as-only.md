# 0009: Record a missing stage as @only

- **Status:** Proposed
- **Date:** 2026-12-26
- **Phase:** 1

## Context

Every edit's key starts with its stage (see [0003](0003-choose-a-stage-by-name-last-or-nothing.md)). Leaving out `stage` needs a
value too. The manifest records it, so it's permanent once 0.1.0 is out, and people see it in messages.

## Decision

No `stage` is recorded as `"@only"`, such as `("@only", "ENV", "PORT")`.

## Alternatives considered

- **Leave it out of the key**, `("ENV", "PORT")`: keys would have two shapes, and messages wouldn't show which was meant.
- **Record it as `"@last"`**: the backend couldn't tell the two apart, so it couldn't stop when there are several stages.

## Consequences

- All keys have the same shape, and messages show `"@only".ENV.PORT`.
- Docker refuses `@` in a stage's name, so it can't clash with a real one.
