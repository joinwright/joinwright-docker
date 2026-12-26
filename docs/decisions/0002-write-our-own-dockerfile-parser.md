# 0002: Write our own Dockerfile parser

- **Status:** Accepted
- **Date:** 2026-12-26
- **Phase:** 1

## Context

An edit needs to know exactly where each instruction starts and ends. We compared a prototype and four existing
parsers with BuildKit's own on 256 public Dockerfiles. See section 2 of the [brief](../proposals/phase-1-brief.md).

## Decision

We write our own parser: comments, continuations, heredocs, and the `syntax` and `escape` directives. An instruction
it doesn't know is an error with its line number.

Tests compare it with BuildKit's answers for every collected Dockerfile. The answers are stored with the files.

## Alternatives considered

- **`tree-sitter-containerfile`**: reported errors in 39 of 255 valid files.
- **`tree-sitter-dockerfile`**: reported errors in 64 of them.
- **`dockerfile`**: the most exact, but archived, and without wheels for Linux on ARM or for Alpine.
- **`dockerfile-parse`**: doesn't know heredocs. Its last release was in July 2023.

## Consequences

- No new dependency, and the text we don't edit stays exactly as it was.
- New syntax in Docker is ours to follow.
- CI doesn't need Go, but refreshing the stored answers does.
