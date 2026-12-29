# Changelog

Changes a user would notice, newest first.

## Unreleased

- joinwright finds this package's edit backend for `Dockerfile` and `Dockerfile.*` once it's installed.
- `set_env`, `set_arg` and `set_label` in `joinwright_docker.ops` set a value in a stage of any Dockerfile. A generator can
  change its values later, hand edits are protected, and `joinwright prune` removes a value that's no longer generated.
  A value can't have a `$` yet.
- It needs joinwright 0.3.0 or newer.
- A Dockerfile that Docker would refuse, such as one with a quote that doesn't end or a heredoc without its last line,
  gives an error with the line number.
- The package has an MIT license.
