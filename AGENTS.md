# Instructions for coding agents

Read [CONTRIBUTING.md](CONTRIBUTING.md) first, especially "AI-Assisted
Contributions".

## Choosing what to work on

If the user has a specific bug or feature in mind, work on that. Otherwise,
pick an open issue. Do not scan the code for bugs to fix: a problem that a user
reported is worth more review time than one nobody has run into.

- Start with issues labeled `Status: Issue Confirmed`, `Type: Regression`,
  `Priority: High` or `easy`.
- Skip issues labeled `Status: Has PR` or `Status: On-hold`, and issues that
  someone is already working on.
- Many issues are old. Reproduce the problem on current master first. If it no
  longer happens, tell the user. A short comment with the test code, Kivy
  version and platform helps us close the issue.
- Read the whole thread. It may explain why an earlier fix was rejected.

## Helping with open PRs

Reviving an old PR is as useful as fixing an issue. Look for one that fixes a
confirmed bug and has had no activity for several months.

- Check that the problem still happens on current master, and that the PR
  fixes it. Report what you tested, even if the PR is no longer needed.
- Ask in the PR before taking it over, and give the author time to answer.
- Keep the author's commits when you rebase. If you can't, credit them with
  `Co-authored-by`. Link the original PR.
- Don't post general AI code reviews. Comment only with results you have
  tested.

## Before writing code

- Search open and closed issues and PRs for the same problem. If a PR is
  already open for it, stop and tell the user.
- Reproduce the bug on current master. If you can't, don't propose a fix.

## The change

- One problem per PR. No unrelated refactoring or reformatting.
- Add a regression test that fails without the change.
- Keep public behavior compatible. Document API changes with `versionadded`
  or `versionchanged`.
- Rebuild after changing Cython files: `make build`.
- Run `pytest kivy/tests/test_<area>.py`, then `make test`.
- Run `ruff check` on the files you changed.

## Optional: a demo app

For a fix or feature the user can see or interact with, consider including a
small app that demonstrates it. It is an addition to the regression test, not
a replacement.

- Make it one self-contained file that runs with `python demo.py`, using only
  Kivy and no external assets.
- It must show the bug on master and the correct behavior on the PR branch,
  through normal use: real clicks, drags or typing, not internal calls.
- Show on screen what to do and what to expect.
- Run it on both master and the branch before including it. If you couldn't
  check it visually, say so.
- Put it in the PR description, in a collapsed `<details>` block. Do not commit
  it to the repository unless a maintainer asks for it.

## The pull request

- Describe the behavior before and after, with a short runnable example. The
  demo app can serve as the example.
- List the tests you ran, the platform, and anything you did not test.
- Do not open issues or PRs, or post comments, until the user has reviewed
  the exact text and diff. Do not submit in batches.
