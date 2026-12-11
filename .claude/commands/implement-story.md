---
description: Implement one backlog story (GitHub issue) end to end
argument-hint: <issue-number>
---

Implement GitHub issue #$ARGUMENTS for this repo.

1. Fetch the issue with `gh issue view $ARGUMENTS --comments` (or `gh api repos/{owner}/{repo}/issues/$ARGUMENTS`). Read the whole body: Context, Acceptance criteria, Technical notes, Tests, Dependencies, Docs to read.
2. Check each dependency issue is closed (merged). If any is still open, stop and tell me which.
3. Read the root `CLAUDE.md`, the `CLAUDE.md` of each package you'll touch, and every doc listed under "Docs to read".
4. Create a branch `feat/$ARGUMENTS-<short-slug>` from an up-to-date `main`.
5. Make a short plan (files to add/change, tests to write) and show it to me before writing code if the story is labelled `size:L`; otherwise proceed.
6. Write the tests from the "Tests" section first and run them to see them fail. Then implement until they pass.
7. Run `make lint` and the relevant test suites. Fix everything. Never skip or weaken a test.
8. Update docs if contracts changed (`docs/api.md`, `docs/data-model.md`, `docs/agents.md`), and run `make gen-types` after API changes.
9. Commit with a Conventional Commit message referencing #$ARGUMENTS, push, and open a PR using the template, with `Closes #$ARGUMENTS` and each acceptance criterion as a checked box.
10. Summarise what you did, anything you deferred (as "Follow-ups"), and how to try it locally.
