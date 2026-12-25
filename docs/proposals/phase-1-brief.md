# Phase 1: decisions brief

What to settle before there's code. Each choice has a recommendation. Answer in plain words, such as
"agree with all, but 5B", and the answers become decision records. The [mockups](phase-1-mockups.md) show
what a generator's author and a user would see.

| # | Question | Recommendation |
|---|---|---|
| 1 | How is an edit updated in place? | joinwright's `SetKey` for `ENV`, `ARG` and `LABEL`, with two exceptions. Our own operations for the rest, and wait for joinwright's fix |
| 2 | Which parser? | Our own, tested against BuildKit's |
| 3 | How is a stage named? | By name, `LAST`, or nothing if there's only one. Never by number |
| 4 | What if the stage is gone on a later run? | Stop, and list the stages |
| 5 | What does `$` mean in a value? | A variable, as in a Dockerfile. `\$` is a dollar sign |
| 6 | Where does a new value go, and what if it's set too late? | At the top of the stage. Stop if something uses it earlier |
| 7 | Which operations, and what are they called? | One module, `joinwright_docker.ops`: three functions and four classes |

**How this was tested.** With throwaway prototypes, on joinwright 0.2.0 and on its `main` (`a575015`), and with
Docker 29.10.2. "The real files" are 256 Dockerfiles from 61 public repositories. Many come from the same
few projects, such as Docker's official images, so read the counts as a rough picture.

## 1. Updating an edit in place

With joinwright 0.2.0, a package's own operation is never updated in place. Its record is matched on every
field, the value included, and only joinwright's `InsertInto`, `SetKey` and `ReplaceRegion` are told to
replace what's there. `main` has the same limits. A fix is planned after joinwright's Phase 11.

- **A. `SetKey` for `ENV`, `ARG` and `LABEL`; our own operations for the rest (recommended).**
- **B. Our own operations for everything.** One style, but no value could be changed until the fix is out.
- **C. joinwright's operations for everything**, such as `InsertInto` with our own anchors. It bends them to
  things they don't describe, and is a workaround for something that will be fixed.

### What `SetKey` does well

A value is one key: `("build", "ENV", "PORT")`. In the trial, all of this worked:

- A new value replaced the old one in its line. A second run changed nothing.
- A hand edit stopped the run. `--keep` and `--overwrite` both did what they say.
- Two generators that set the same value got joinwright's message that names the other one.
- A label with dots, such as `org.opencontainers.image.title`, is one key.

The backend still has to define `identity()`. Without it, a new `SetKey` value stopped the run too.

### Problems with `SetKey`

Two need another operation:

- **A value that extends itself**, such as `ENV PATH=/app/bin:$PATH`. That adds to a value rather than setting
  it, and a stage can have several. As a key, it would conflict with the project's own `PATH` line, or
  replace it. In the real files, 266 of 1,030 `ENV` values refer to their own name, and `PATH` is the most
  common. Use `AddInstruction` for these. `ENV VERSION=$VERSION` after `ARG VERSION` is fine, since it does set a
  value.
- **An `ARG` without a default**, such as `ARG VERSION`. `SetKey` needs a value, and an empty one means
  something else: Docker gives `ARG VERSION` the global value, and `ARG VERSION=` an empty one. In the real
  files, 417 of 729 `ARG` lines in a stage have no default. Use `AddInstruction` here too. There's no value to update.

The others can be lived with:

- **`Dockerfile.toml`, `.json` and `.yaml`** go to joinwright's own backends, which ask first and say the file isn't
  valid TOML. Choosing backends by filename is on joinwright's roadmap.
- **Values have to be strings.** `8080` and `"8080"` would be two different records, so a number is refused.
- **Messages show the key**, `build.ENV.PORT = "8080"`, and not the Dockerfile line.

### Which operations need joinwright's fix

"Needs it" means: without the fix, a newer generator can't change what an older one wrote. Making the edit,
running again and protecting hand edits work without it.

| Operation | Needs the fix? | Until then, when the generator changes |
|---|---|---|
| `ENV`, `ARG` with a default, `LABEL` (`SetKey`) | **No** | Updated in place |
| `AddInstruction`: `CMD`, `ENTRYPOINT`, `HEALTHCHECK`, `STOPSIGNAL` | **Yes** | Stops. `--overwrite` doesn't help |
| `AddInstruction`: `RUN`, `COPY`, `ENV PATH=…:$PATH` and others that can repeat | **Yes** | Adds the new line next to the old one, and warns about the old one |
| `AddInstruction`: `ARG` without a default | **No** | There's no value to change |
| `AddPackage` | **No** | Like joinwright's `AddDependency`: a package that's there stays, at any version |
| `CopyFromStage` | **Yes** | Stops, if the destination is the same |
| `AddStage` | **Yes** | Stops |

**What we'd need from it**, to pass on to joinwright:

1. A package's record is matched by the operation's kind and `identity()`, and not by every field.
2. The backend is told when it may replace, also for `--overwrite`. If that takes a field on the operation, such as
   `replace`, it shouldn't be recorded, as with the built-in ones.
3. Another run's record of the same thing is recognized, as for `SetKey`.
4. For a `RUN`, which has no name to go by, `same_thing()` and `replace()` (joinwright's ADR-0034) are asked about a
   package's operations too.

**What this means for the plan:** `SetKey` can be built in Phase 2 right away. The others can be built too, without
updates. 0.1.0 (Phase 5) waits for the joinwright release with the fix, because the fields can't change
after ours.

## 2. The parser

The edits need to know where each instruction starts and ends. BuildKit's own parser, which Docker uses, was the
reference. It accepted 255 of the 256 real files, and 34 of 38 of its own test files.

| Parser | Same as BuildKit, real files | Its test files | Upkeep |
|---|---|---|---|
| **Our own** (prototype, about 45 lines) | **254 of 255** | 33 of 34 | Ours |
| `dockerfile` (Go, wraps an older BuildKit) | 255 of 255 | 33 of 34 | Archived. No wheels for Linux on ARM or for Alpine |
| `dockerfile-parse` | 234 of 255 | 27 of 34 | Last release July 2023. Doesn't know heredocs |
| `tree-sitter-containerfile` | 215 of 255 | 32 of 34 | Active, new. 4 stars |
| `tree-sitter-dockerfile` | 191 of 255 | 11 of 34 | Last release June 2025 |

- **Ours:** the file it refused is a cookiecutter template with `{% if %}` lines, which Docker can't build either.
  In the test file that differed, it put the end of a last, unfinished line one line later.
- **The tree-sitter grammars** reported errors in valid files, such as `[ "$a" = "$b" ]` in Docker's Go and Python
  images. We couldn't tell those from files that are really broken. For `tree-sitter-containerfile` that's 39 files,
  in 15 repositories.

Options:

- **A. Our own (recommended).** Dockerfiles are read line by line, with few rules: comments, continuations,
  heredocs and two directives. It keeps the exact text, since an edit only touches the lines it needs, and it adds no
  dependency. The cost is that new syntax in Docker is ours to follow.
- **B. `tree-sitter-containerfile`.** Someone else follows Docker's syntax, but today it would refuse too many valid
  files.
- **C. `dockerfile`.** The most exact, but archived, and people on ARM or Alpine would need Go to install it.

To keep A honest, the tests compare it with BuildKit's answers for every collected file. The answers are
stored with the files, so CI doesn't need Go. An instruction we don't know is an error with its line number.

## 3. Naming a stage

In the real files, 92 of 253 have several stages. In 51 of those, the last one has no name. No other stage
was unnamed, and no name was used twice, though Docker allows it.

- **A. By name, `LAST`, or nothing (recommended).**
  - `stage="build"` is the stage with that name. Case doesn't matter, as in Docker. If two have it, stop.
  - `stage=LAST` is the last stage, the one Docker builds by default.
  - No `stage` means the file has only one. If there are more, stop and list them. It never means "probably the last".
  - `stage=GLOBAL`, only for `ARG`, is the part before the first `FROM`.
- **B. By number as well**, as in `COPY --from=0`. The manifest would record the number, and a stage added
  above it would silently make it mean another one.
- **C. By name only.** The strictest, but more than half of the multi-stage files would need a change first.

In the key, `LAST` and `GLOBAL` are `"@last"` and `"@global"`. Docker refuses `@` in a stage's name, so they can't clash.

## 4. When the stage is gone on a later run

Someone renames `build` to `builder`, or deletes it. The first run always stops if it can't find the
stage. For later runs, our choice of error decides what joinwright does:

- **A. Stop, and list the stages (recommended).** It's what the plan promises. `--keep` goes on without the edit.
  `--overwrite` stops too, since there's nowhere to write.
- **B. Count the edit as removed by hand.** That's joinwright's usual answer when an anchor is gone: it warns once and
  skips the edit. But in the trial, the run after that had a **new value** and reported nothing at all. The old value
  was still in the renamed stage.

B is kinder to someone who deleted a stage on purpose. With A, they change the generator's options, or use
`joinwright forget`.

**Neither covers `LAST`.** If someone adds a stage after the last one, `LAST` means the new stage, which doesn't have the
value. To joinwright that's an edit removed by hand: it warns once, and later runs skip it, also with a new
value. The backend can't tell, since it only sees the file as it is now. The docs should say to use a name where there is one.

## 5. `$` in a value

A third of the `ENV` values in the real files have a `$`, so refusing it, as `SetEnv` does, isn't an option for long.

- **A. A variable, as in a Dockerfile (recommended).** `"$HOME/app"` is expanded by Docker, and `"\$5"` is a dollar sign.
  Everything else is taken as it is: spaces, quotes, `#` and other backslashes are quoted or escaped for you.
- **B. Always a dollar sign.** The simplest rule, but then no value can refer to another one.
- **C. The value is Dockerfile text**, quotes included. The most freedom, and every author has to know Docker's
  quoting rules.

Two values are the same if Docker reads the same from them, so `PORT=8080`, `PORT="8080"` and `PORT 8080` are.

## 6. Where a new value goes, and values set too late

**A new value** goes at the top of its stage:

- `ENV` and `ARG`: after `FROM` and the `ENV` and `ARG` lines that directly follow it. Phase 0 puts it right after `FROM`,
  but then two edits end up in reverse order, and `ENV V=$VERSION` would come before `ARG VERSION`.
- `LABEL`: at the end of the stage. No instruction reads it, and there it doesn't undo Docker's build cache.
- A global `ARG`: after the other global ones, or before the first `FROM`.
- If an instruction above that place already uses the variable, stop.

This is the final form of what you agreed to for Phase 0: every instruction sees the value, at the cost of
rebuilding the stage when it changes.

**A value that's right, but set after it's used**, such as `RUN echo $PORT` and then `ENV PORT=8080`:

- **A. Stop, and name both lines (recommended).** Only if nothing sets it earlier in the stage, neither `ENV` nor `ARG`.
  In the real files, this would stop at one variable: a port in a script that only reads it when the container runs. That's
  a false alarm, with a clear message.
- **B. Count it as there.** Never a false alarm, but the `RUN` silently gets an empty value.

## 7. The operations

The manifest records an operation as `module:Class` with its fields, so these names are for good **once 0.1.0 is
out**. They're all in `joinwright_docker.ops`, and the classes are defined there too, since the module's name is
recorded.

| Name | What it's for | Already there | Conflict |
|---|---|---|---|
| `set_env(path, name, value, stage=None)` | Returns a `SetKey` for `ENV` | The variable has that value | Another value; set twice with different values; set too late; an `ARG` with that name |
| `set_arg(path, name, default, stage=None)` | The same for `ARG` | The same default | Another default, or none |
| `set_label(path, name, value, stage=None)` | The same for `LABEL` | The same value | Another value |
| `AddInstruction(path, instruction, stage=None, before=None, after=None)` | One instruction, at the end or next to another | The same instruction in that stage, apart from spacing | Another `CMD`, `ENTRYPOINT`, `HEALTHCHECK` or `STOPSIGNAL` |
| `AddPackage(path, package, manager, stage=None)` | A package in an `apt-get install` or `apk add` | The package, at any version | No such `RUN`, several, or one that can't be changed safely |
| `CopyFromStage(path, source, src, dest, stage=None)` | `COPY --from` another stage | The same copy | Another one to that `dest`; `source` missing, or not above |
| `AddStage(path, name, base, instructions=())` | A stage, above the last one | That name and base, with these instructions in this order. Others may be in between | That name with another base or other instructions |

- **Why functions for `SetKey`:** the author doesn't have to know how the key is built. It's recorded as a
  plain `SetKey`.
- **`before` and `after`** take the first words of an instruction, such as `"CMD"` or `"COPY . ."`. They have to match
  exactly one.
- **`CopyFromStage` isn't an `AddInstruction`**, because `--from=nginx` may be a stage or an image. Only the
  author knows, so only this operation can say that a stage is missing.
- **`AddStage` allows other instructions in between**, so another edit can go in the stage.
- **From joinwright's operations, only `SetKey`** gets a meaning in Dockerfiles. `ReplaceRegion` works in any file already.
- `SetEnv` and the `experimental` module go away in Phase 2.
