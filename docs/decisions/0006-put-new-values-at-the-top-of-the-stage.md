# 0006: Put new values at the top of the stage

- **Status:** Accepted
- **Date:** 2026-12-26
- **Phase:** 1

## Context

A value has to be set before something uses it, and after the variables it refers to. Docker doesn't complain about
either: it silently uses an empty value. See section 6 of the [brief](../proposals/phase-1-brief.md).

## Decision

**A new value:**

- `ENV` and `ARG` go after `FROM` and the `ENV` and `ARG` lines that directly follow it.
- `LABEL` goes at the end of the stage.
- A global `ARG` goes after the other global ones, or before the first `FROM`.

**For each variable the value refers to**, the first of these that fits:

1. It's set in the lines at the top, or in a stage this one is built from: nothing changes.
2. One line further down in the stage sets it: the new line goes directly below that one.
3. Several lines further down set it: stop, and list them.
4. It's only a global `ARG`, or one that BuildKit predefines, such as `TARGETARCH`: stop, and say that the stage needs an
   `ARG` line for it.
5. Nothing in the file sets it: it's taken to come from the base image.

**Stop as well if**

- an instruction above that place already uses the variable;
- a value that's already there is set after it's used, and neither `ENV` nor `ARG` sets it earlier in the stage;
- a value that's already there, or is updated in its line, refers to a variable that's only set further down, or to one
  from 4. A line that's there is never moved.

## Alternatives considered

- **Right after `FROM`**, as in Phase 0: two edits end up in reverse order, and a value can come before its `ARG`.
- **Accept a value that's set too late**: never a false alarm, but the `RUN` silently gets an empty value.

## Consequences

- Changing a value at the top rebuilds the whole stage.
- In 253 public Dockerfiles, the checks on values already there would stop at two lines. One is a false alarm.
- We can't check 5. If the base image doesn't set the variable, the value is empty.
- Phase 2's tests build these cases with Docker and print the variable.
