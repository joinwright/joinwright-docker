# joinwright-docker: plan

What we're building and in what order. How we work is in [`workflow.md`](workflow.md).

## Summary

[joinwright](https://github.com/joinwright/joinwright) is a framework for writing code generators.
It can edit Python, TypeScript, TOML, JSON and YAML by their structure, but in a Dockerfile it can only
fill marked regions. This package adds Dockerfile operations that any generator can use, and one
generator that uses them.

**Goals**

- Edit an existing Dockerfile by its structure: stages and instructions, not text matching.
- Change only the lines an edit needs. Comments, line continuations and heredocs stay as they were.
- Stop with a clear error when it isn't certain where an edit belongs.
- Keep joinwright's promises: a preview of every change, re-runs that change nothing, and hand edits
  that are never overwritten without being asked.
- Prove the operations with one generator that adds a service across a Dockerfile and Compose.
- Use only joinwright's public API, as any other package would have to.

**Not goals**

- Running Docker. No operation or generator builds an image or needs a daemon. Tests may.
- Linting or optimizing Dockerfiles. Tools such as hadolint do that.
- Editing CI files.

## Phase status

Update this table in every phase PR.

| Phase | Title | Status | PR |
|---|---|---|---|
| 0 | Foundation: one edit, end to end | Done | [#1](https://github.com/joinwright/joinwright-docker/pull/1) |
| 1 | Reading Dockerfiles, and the shape of the operations | Done | [#2](https://github.com/joinwright/joinwright-docker/pull/2) (1/2), [#3](https://github.com/joinwright/joinwright-docker/pull/3) (2/2) |
| 2 | Editing instructions in a stage | In review (1/3) | [#4](https://github.com/joinwright/joinwright-docker/pull/4) (1/3) |
| 3 | Packages, copies and stages | Not started | |
| 4 | A generator for a service | Not started | |
| 5 | Hardening and 0.1.0 | Not started | |

Statuses: *Not started* → *In progress* → *In review* (PR open) → *Done* (PR merged).

## Phase 0: Foundation: one edit, end to end

The smallest version that runs from end to end: joinwright finds this package once it's installed, and
a generator uses it to set an `ENV` value.

joinwright picks backends by file extension, and `Dockerfile` has none. Until it can match filenames,
the backend declares `extensions = ("*",)` and checks the name itself (see *Later*).

**Tasks**

- [x] Remove the starter's `main` and its `joinwright-docker` command: joinwright's CLI is the interface.
- [x] A backend, registered in the `joinwright.backends` entry point group, that accepts only its own
  operations, and only on `Dockerfile` and `Dockerfile.*`.
- [x] An experimental operation that sets an `ENV` value. It handles one-stage files without
  continuations or heredocs, and stops with an error on anything else.
- [x] No `equivalent()` method: joinwright calls it without a path, so it would answer for files that
  aren't Dockerfiles.
- [x] The showcase runs a small generator on a sample Dockerfile.
- [x] Add an MIT license, as joinwright has.

**Done when**

- `bash scripts/check.sh` passes locally and in CI.
- The showcase has a real diff of a Dockerfile, and a second run that changes nothing.
- Changing the `ENV` line by hand and running a new version of the generator stops, and writes nothing.
- An unrelated project with this package installed behaves as before, `joinwright status` included.

**Where it differed**

- `Dockerfile.dockerignore` is left alone. It matches `Dockerfile.*`, but it's an ignore file.
- A variable that isn't set yet is added right after `FROM`, so every instruction in the stage sees it.
  The maintainer agreed to this for the experiment. The Phase 1 brief records it for the final operations.
- `SetEnv` also stops if the variable is an `ARG` in the stage, or if `FROM` is in a joinwright region.
- **joinwright 0.2.0 never updates a package's own operation in place.** It compares all of a recorded
  edit's fields, the value included, and only tells its built-in operations to replace something. So a
  new value stops the run even if nobody changed the line, and `--overwrite` doesn't help. Phase 1 has to
  settle this, since Phase 2 needs it.

## Phase 1: Reading Dockerfiles, and the shape of the operations

**Risky:** its first PR is a decisions brief and mockups, without code.

Two things are hard to undo here. Everything later builds on how Dockerfiles are read. And joinwright's
manifest records an operation by its module, class and field names, so renaming one breaks the projects
that used it.

**The brief settles**

- **First, how an edit is updated in place.** Until that's settled, a new value always stops the run (see
  Phase 0), and the shape of the operations depends on it.
- **The parser:** our own, or an existing one such as a tree-sitter grammar. Try each on real
  Dockerfiles, and compare what it gets wrong, whether it keeps the exact text, and its upkeep.
- **Saying where an edit goes:** how to name a stage (by name, by position, the last one), and what
  happens when the stage has no name or there are two matches.
- **The operations** for phases 2 and 3: names, fields and modules, and which joinwright operations
  to support instead of adding our own. With joinwright 0.2.0, only its own operations can be updated in
  place or overwritten (see Phase 0). In a quick trial, `SetKey("Dockerfile", ("ENV", "PORT"), "8080")`
  handled by our backend did both. The other way is a change in joinwright first.
- **What counts as already there**, and what is a conflict, for each operation. That includes a value
  that's right but set too late: `SetEnv` accepts an `ENV` that comes after the `RUN` that uses it, and
  that `RUN` doesn't see it.

**Tasks**

- [x] (1/2) The [brief](proposals/phase-1-brief.md), and [mockups](proposals/phase-1-mockups.md) of a generator's
  code and the diffs it makes. The answers are in [`decisions/`](decisions/).
- [x] (2/2) The parser: stages, instructions, comments, continuations, heredocs, and parser directives
  (`# syntax=`, `# escape=`). Its tests include `ENV MSG it's`, which Docker refuses and `SetEnv` accepts.
- [x] (2/2) Collect a set of real Dockerfiles for tests, with their sources and licenses noted.

**Done when**

- The decisions are recorded, and the maintainer has agreed to them.
- Every collected Dockerfile is read and written back byte for byte.
- A file that can't be read gives an error with the line number.

**Where it differed**

- The backend uses the parser already, so `joinwright` now refuses an invalid Dockerfile that `SetEnv` accepted.
  `SetEnv` itself has the same limits as before, until Phase 2 replaces it.
- A file without `FROM` gives an error without a line number, since there's no line to name.
- The parser leaves some mistakes to Docker, such as an unknown flag or a `COPY` without a destination. They don't
  change where an edit goes.
- The collected set also has BuildKit's own test files. Real files rarely have a backtick as the escape character or `\r\n`.

## Phase 2: Editing instructions in a stage

In three PRs, since it's too much for one: setting values, variables and order, and adding instructions.

joinwright 0.3.0 updates a package's own operations in place, if the backend has `identity()` and `replace()`
([its ADR-0038](https://github.com/joinwright/joinwright/blob/main/docs/decisions/0038-updating-a-packages-operations-in-place.md)).
`joinwright prune` uses the backend's `remove()`. So this package needs 0.3.0.

**Tasks**

- [x] (1/3) Require `joinwright>=0.3.0`.
- [x] (1/3) Set `ENV`, `ARG` and `LABEL` values in a chosen stage, replacing Phase 0's experiment. A value with a `$` is
  refused until 2/3.
- [x] (1/3) A newer generator updates its own values in place, a hand edit stops the run, and `prune` removes a value. That
  takes `identity()` and `remove()`. joinwright updates a `SetKey` through `apply()`, so `replace()` comes with 3/3.
- [ ] (2/3) Order matters: an `ARG` before the first `FROM` isn't the same as one inside a stage, and a value
  has to be set before it's used. That goes for the variables a value refers to as well: tests build
  `ENV APP_VERSION=$VERSION` with `ARG VERSION` further down, and with only a global one.
- [ ] (2/3) A value that refers to its own name is refused, unless an `ARG` with that name is above it. Test both.
- [ ] (2/3) `prune` leaves a variable that the file still uses, with the backend's `still_uses()`.
- [ ] (3/3) Add an instruction to a stage, before or after another one, or at the end, with `identity()`, `replace()` and
  `remove()`. Those that can repeat, such as `RUN`, have no name to go by: work out whether `same_thing()` fits
  them better, and record the choice.

**Done when**

- The showcase edits one stage of a multi-stage Dockerfile, and the diff has only the lines it needed.
- A missing or ambiguous stage stops the run, and the message lists the stages there are.
- On every collected Dockerfile, each operation changes nothing the second time.

## Phase 3: Packages, copies and stages

**Tasks**

- [ ] Add system packages to an existing `RUN apt-get install` or `apk add`, keeping its layout. If there
  isn't one it can safely change, say so instead of guessing.
- [ ] Add a `COPY --from` between stages. The source stage has to exist and come first.
- [ ] Add a build stage, without changing which stage is built by default.

**Done when**

- The showcase has a diff for each.
- Tests build the edited Dockerfiles with real Docker in CI, and check the result is in the right stage.

## Phase 4: A generator for a service

`docker-service` adds a service to a project: a stage in the Dockerfile, and a service in the Compose file
that builds it. The Compose file is edited with joinwright's YAML support.

**Tasks**

- [ ] Agree on the command and its options with the maintainer first. The manifest records options too.
- [ ] Edit both files in one run, or neither.
- [ ] Create a small Dockerfile if the project has none.
- [ ] `identity=("name",)`, so running it again with other options updates the same service.
- [ ] Find `compose.yaml` and its older names, and stop if there are several.

**Done when**

- In a sample project, one command adds a service, and `docker compose config` accepts the result.
- Changing an option updates the service, and a hand edit to it stops the run.

## Phase 5: Hardening and 0.1.0

Our operations' fields can't change after 0.1.0, since the manifest records them.

**Tasks**

- [ ] Probe with odd files: `\r\n`, no final newline, tabs, templates, Windows' `escape` directive.
- [ ] Read every error message as a user would.
- [ ] Docs: using the operations in your own generator, and what each one does and refuses to do.
- [ ] Release 0.1.0 to PyPI. The maintainer publishes it, following `RELEASING.md`.

**Done when**

- `pip install joinwright-docker` in a new project is enough to run the README's example.

## Later

Ideas worth keeping that aren't part of a phase yet.

- **Match backends by filename.** It's on joinwright's roadmap. Once released, drop the `"*"` workaround,
  and add `equivalent()`.
- More package managers, such as `dnf`.
- A generator that takes over an existing hand-written stage.
