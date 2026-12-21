# Git Conventions & Workflow

How git work is done here — branching, commits, issues, and pull requests.
Follow these for every change. The short version: **one branch per change,
every issue traceable to its branch and commits, and nothing lands until the
full gate passes.**

## Principles

- One branch per feature or fix area.
- Every issue must be traceable: issue → branch → commit → PR.
- Do not commit, push, or open a PR unless explicitly asked.
- A change is not done until the full gate (`scripts/check.sh`) passes.
- When changing behavior, keep the surrounding safety (error handling,
  validation) — remove the behavior, not the checks.

## Branches

- Name: `topic/<Area>/<Description>`
  (e.g. `topic/LLM/BackgroundReply`, `topic/Core/IssueTraceability`,
  `topic/Calendar/Initial`).
- Branch from the latest `main`.
- Dependent work may be **stacked**: base a follow-up branch on a feature
  branch and target its PR at that branch. After the base PR merges, retarget
  the follow-up PR to `main` and merge it.

## Commits

- Conventional Commits: `type(scope): summary`
  (types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`).
- Explain the **why** in the commit body, not just the what.
- Name the issue in the message: `Refs #N` (or `Closes #N`).
- The pre-commit hook runs `scripts/check.sh` (`ruff check`, `ruff format
  --check`, `mypy --strict`, `pytest`). A commit only lands if every gate
  passes — run the full check before committing.

## Issues

- Every issue gets its **own branch** (or at least its **own commit**).
- That branch/commit names the issue number, so the work is traceable back to
  the issue.
- When a PR fully resolves an issue, put `Closes #N` in the PR body so the
  issue closes automatically on merge. Use `Refs #N` when the PR is related
  but does not fully close it.

## Pull Requests

- Open a PR for every piece of unmerged code.
- Suggested body layout:
  - **Summary** — what and why.
  - **Changes** — bullet list of the concrete changes.
  - **Notes** — anything special (e.g. stacked on another PR).
  - **Verification** — what the gate reported (e.g. "check.sh: 320 passed").
- Include `Closes #N` / `Refs #N` as appropriate.
- Merge base PRs before the stacked PRs that depend on them.

## Merging

- Merge with a **merge commit** (not squash, not rebase), so history keeps a
  `Merge pull request '...' (#N)` record.
- After merge, delete the **remote** branch but keep the **local** one.

## Safety

- Never commit, print, or paste secrets. The XMPP bot password is gitignored —
  keep it that way.
- Prefer a working, verified result over a description of one: run the gate and
  report the real output.
