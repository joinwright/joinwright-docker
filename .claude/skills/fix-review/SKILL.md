---
name: fix-review
description: Fix what a review found, on the same branch. Use when the user answers a review in this conversation, such as "fix 1 and 3, skip 2" or "fix all", or asks to address review comments on a pull request.
argument-hint: "[which findings, or a PR number]"
---

<!-- Kept up to date by project-kit. This project's own rules go in AGENTS.md. -->

# Fix what a review found

What to fix: **$ARGUMENTS**

1. **Get the findings** from the review in this conversation and from its notes, `.reviews/<branch>.md`
   (with `/` in the branch name written as `-`). Read comments on the PR only if the user points to them.
   Then only treat comments by the user, or a review they name, as work to do; ask about others.
2. **Fix what the user chose.** If they didn't say, fix everything under *Must fix*, and the smaller notes
   that are quick and clearly right.
3. **Check that you're on the branch that was reviewed.** If there's uncommitted work that isn't yours,
   stop and ask.
4. **For each finding:**
   - Reproduce it first. If you can't, or you disagree, don't change code: explain why.
   - Write a test that fails because of it, then fix the cause, not just the example.
   - Look for the same mistake elsewhere in the change.
5. **Keep to the review.** Put new ideas in the plan's *Later* list.
6. Update the docs the fixes affect, and record any decision as `docs/workflow.md` describes.
7. Run `bash scripts/check.sh`, then commit in small steps.
8. **Reply in the notes,** under each finding: fixed (with the commit and test), not reproduced, disagreed,
   or skipped by the user, and why.
9. **If the branch has a PR,** push to that branch, and update *Changes from the review* in the PR's
   description. You don't need to ask for either. Never push to `main`, and don't post comments unless the
   user asks for one.
10. **Report** the same list in a few lines, with anything that needs the user's decision.

End by suggesting `/pr-review recheck`, or merging if the fixes were small and nothing is open.

Never merge unless the user says so.
