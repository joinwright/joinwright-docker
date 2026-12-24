# How we work

<!-- Kept up to date by project-kit. Put this project's own rules in AGENTS.md instead. -->

These rules apply to every phase in [`plan.md`](plan.md). "The maintainer" is the person who
reviews and merges.

## One phase, one branch, one PR, then stop

1. Start each phase from an up-to-date `main`, on a new branch named `phase-<N>-<slug>`.
2. Commit in small, logical steps with clear messages. Don't add AI co-author or attribution lines.
3. When the phase is complete and `bash scripts/check.sh` passes, open a PR into `main` titled
   `Phase <N>: <title>`, using the PR template.
4. **Stop once the PR is open**, and say how to try it. Fixes from the review go on the same branch.
5. **When the maintainer says to merge**, check that CI is green, merge it, and update `main`. Start the
   next phase only if they said so too.
6. **Never merge a PR without the maintainer's word for that PR.** Never push to `main`, create a tag or
   publish a release: the maintainer does those.

This all happens in one conversation. The plan, decisions and review notes are in files, so it can also
be cleared between phases: read `docs/plan.md` to pick up where it stopped.

**Size:** a PR should stay under about 1,500 changed lines, not counting lockfiles and snapshots.
If a phase needs more, plan the split first and number the PRs `Phase <N> (1/2)`, and so on.

## Risky phases: brief and mockups first

If the plan marks a phase as **Risky**, its first PR has no code. It has:

- a **decisions brief**: each open choice, with 2 or 3 options, their trade-offs and a recommendation;
- **mockups** of what the user will see: example commands and output, API calls, file formats or screens.

Code starts once the maintainer has answered. Record the answers as decisions.

## Checks

`bash scripts/check.sh` runs everything, and CI runs the same command.

- Tests come with the code, in the same PR.
- If a check fails, fix the cause. Don't skip tests or loosen a rule without the maintainer's OK.
- Types are strict, and coverage has to stay at 95% or more. High coverage doesn't show that the
  tests are good: also test the inputs you'd rather not think about.
- Git hooks run quick checks on commit and the full check on push. Never bypass them with
  `--no-verify`. Turn them on once per clone: `git config core.hooksPath .githooks`.
- Commit messages follow Conventional Commits: `feat: …`, `fix(parser): …`, `docs: …`.

## Decisions

A decision is worth recording if it's hard to change later or the maintainer would want a say: a new
dependency, a file format, a public API, stored data, or something dropped from the plan.

- Record each one in its own file. This creates it with the next number:

  ```bash
  uvx joinwright run adr --title "Cache parsed files" --phase 2
  ```

- **Clear-cut:** decide, set the status to *Accepted*, and mention it in the PR.
- **A judgment call:** build the option you recommend, leave the status at *Proposed*, and list it
  under *Decisions for review* in the PR. It becomes *Accepted* when the maintainer agrees.
- **Hard to undo, or against the plan:** ask before building it.

## Docs

Update these in the same PR as the change:

- `docs/plan.md`: the status table, finished tasks, and where the work differed from the plan.
- `README.md`: what a user needs to run it.
- `CHANGELOG.md`: changes a user would notice, under *Unreleased*.
- `docs/showcase.md`: add an example for each new command, then run
  `uv run python scripts/update_showcase.py`. The check fails if its output is out of date.

## Reviews

Reviews and fixes happen in the conversation, not in PR comments.

1. `/pr-review` checks the current branch against the plan and runs it on inputs the tests don't have. The
   reviewer starts without the conversation that wrote the code, and its verdict comes back here.
2. The maintainer answers in plain words: "fix 1 and 3, skip 2". That's what `/fix-review` does. Fixes are pushed to
   the PR's branch without asking again.
3. `/pr-review recheck` looks at the fixes.
4. "Merge it and start phase 3."

- Findings and replies are kept in `.reviews/<branch>.md`, which Git ignores. That's how the re-check knows
  what was found.
- What a review teaches about this project goes in `.claude/skills/pr-review/project.md`.
- `/code-review` is a quicker look for bugs in the current branch.
- `REVIEW.md` says what reviews should flag or leave out.
- The PR's description says what changed because of the review, so the reasons aren't lost.
- **Comments on the PR are only for when someone else needs to see them**: `/pr-review --comment` drafts
  one. Never post one without the maintainer's yes for that comment. It goes out under their name.
