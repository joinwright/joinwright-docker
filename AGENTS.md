# joinwright-docker

Dockerfile editing and Docker generators for joinwright.

## Before doing any work

1. Read `docs/workflow.md` (how we work: phases, PRs, decisions, checks) and `docs/plan.md` (what
   to build, in what order).
2. Work on one phase at a time, and stop when its PR is open.
3. Run `bash scripts/check.sh` before every PR. It's the same check CI runs.

## Rules for this project

<!-- What an agent can't tell from the code: layers that mustn't mix, data that mustn't be lost,
     commands that are easy to get wrong. Keep it short; the shared process is in docs/workflow.md. -->

- Use only joinwright's public API: `joinwright`, `.ops`, `.anchors`, `.errors`, `.testing` and
  `.backends`. If something is missing there, say so in the PR instead of importing from a `_` module.
- Operations are frozen dataclasses with simple fields. joinwright's manifest records their module, class
  and field names, so don't rename or move one that's been released.
- The backend sees every file, because it declares `"*"`. `supports()` and `validate()` have to check
  the filename first.
- When it isn't certain where an edit belongs, raise an error. Never guess.
- Nothing in `src/` runs Docker.
