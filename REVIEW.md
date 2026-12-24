# Review rules

What reviews of this project should flag, and what to leave out. `/code-review` and `/pr-review`
follow this file. `/code-review` reads the version on GitHub's default branch, so a change here
counts once it's merged and fetched.

## Always flag

- A change in behavior without a test that would fail without it.
- An error that's swallowed, or a message that would mislead the person reading it.
- Anything that can lose or corrupt a user's data.
- Docs that a change made wrong.
- An edit that changes lines it didn't need to, or loses a comment, continuation or heredoc.
- An edit that can end up in the wrong stage or order, or that guesses where it belongs.
- Anything that overwrites a hand edit without `--overwrite`.
- A renamed or moved operation, or a renamed field: the manifests of existing projects refer to them.
- An import from a joinwright module that starts with `_`.

## Leave out

- Formatting and style that `bash scripts/check.sh` already checks.
- Refactoring ideas unrelated to the change. Suggest them for the plan's *Later* list instead.
