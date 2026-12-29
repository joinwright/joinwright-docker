# Collected Dockerfiles

Dockerfiles from public repositories, and BuildKit's own test files, for testing how we read Dockerfiles.

- `sources.json`: the repository, commit and license of each file.
- `files/`: the files, unchanged. The license or notice of a repository is next to them if it has to be
  passed on. Those under Apache-2.0 share [`Apache-2.0.txt`](Apache-2.0.txt).
- `answers.json`: how BuildKit reads each one, or why it refuses it. Instructions are the keyword, the first and
  last line, and the names of its heredocs.
- `buildkit-answers/`: the Go program that asks BuildKit.

To add or update one, change `sources.json` and run `uv run python scripts/update_dockerfiles.py`. It needs Go.

They aren't part of the published package.
