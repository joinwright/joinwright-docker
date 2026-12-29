# What to know when reviewing joinwright-docker

The part of `/pr-review` that's about this project. Add to it whenever a review finds a real bug.

## How to run it

- Checks: `bash scripts/check.sh`. One test file: `uv run pytest tests/test_x.py`.
- Try it: there's no command of its own. In a scratch project, put a generator in
  `.joinwright/generators/` and run it with this checkout's `.venv/bin/joinwright run <generator>`.

- Compare how we read a file with BuildKit: `tests/dockerfiles/buildkit-answers` is a Go program that takes paths on
  stdin. Try it on random files too, and look for ones that both accept but read differently.

## What would be worst to get wrong

- Changing lines the edit didn't need: comments, continuations, heredocs, spacing.
- A Dockerfile that still parses but builds the wrong thing: an instruction in the wrong stage, a value
  set after it's used, or a different default stage.
- Overwriting something a person changed by hand.

## What to probe

- **Odd layouts:** comments inside a continued `RUN`, heredocs containing lines that look like
  instructions, `# escape=`, `\r\n`, no final newline, lowercase instructions. Only the needed lines may
  change.
- **Stages:** unnamed stages, two with the same name, `FROM` with an `ARG` in it, `ARG` before the first
  `FROM`. Check where the edit went, not only that it's there.
- **Re-runs:** run twice, change an option, change the generator, edit the result by hand, delete it. Read
  `.joinwright/manifest.toml` after each.
- **Real builds:** where Docker is available, build before and after, and compare the default stage.
- **Error hints:** do what the hint says, run again, and check that it helped.
- **Other files:** in a project with this package installed, edit a TOML file and a `.txt` file. The
  backend must stay out of both.

## What got through before

<!-- One line per bug: what it was, and how to look for it next time. -->

- `ENV` lines that Docker refuses were read as valid (`ENV A=1 # c`, `ENV A`, `ENV A it's`). Compare what we
  accept with `docker build` on `FROM scratch`, in both the `NAME=value` and `NAME value` forms.
- A new `ENV` was placed above the `ARG` its value refers to, so it was empty. For every value with a `$`, build
  the result and print the variable.
- A new line was placed after a file's last line that ended in `\`, so it became part of that instruction. Try every
  edit on files whose last line ends in `\`.
