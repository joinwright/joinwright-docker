# 0008: Leave versions out of AddPackage

- **Status:** Proposed
- **Date:** 2026-12-26
- **Phase:** 1

## Context

`AddPackage` counts a package as already there at any version. But the whole `package` field is recorded. If a generator goes
from `tini=0.19` to `tini=0.20`, the file stays the same, and joinwright 0.2.0 warns that the old line is no longer
generated and can be removed. Whoever removes it loses the package: the next run takes that as done by hand.

## Decision

`package` is a name without a version. `tini=0.19` is refused, with a message that says so.

## Alternatives considered

- **Allow a version, and wait for joinwright's fix**: the version still wouldn't be applied to a package that's already
  there, which is surprising.
- **Allow a version, and update it**: this is a different operation, and it also needs the fix.

## Consequences

- `AddPackage` works fully on joinwright 0.2.0.
- A generator can't pin a version with it.
- Versions can be allowed later without breaking a project. Taking them away after 0.1.0 couldn't be done.
