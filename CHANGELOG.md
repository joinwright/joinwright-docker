# Changelog

Changes a user would notice, newest first.

## Unreleased

- joinwright finds this package's edit backend for `Dockerfile` and `Dockerfile.*` once it's installed.
- An experimental operation, `joinwright_docker.experimental.SetEnv`, sets an `ENV` value in a Dockerfile
  with one stage and no line continuations or heredocs. It will be replaced, so don't rely on it.
- The package has an MIT license.
