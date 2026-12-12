---
description: Review all pending changes, run only relevant app tests, then commit and push after approval.
---

Review and prepare all changes in the current Git repository for a commit and push.

1. Inspect the current branch and complete worktree state, including staged, unstaged, and untracked files. Read the full diffs and inspect untracked files that would be included. Do not discard, overwrite, or amend any existing work.
2. Before staging, identify credentials, secrets, private keys, environment files, generated output, or other files that should not be committed. Never stage or expose their contents. Respect `.gitignore`; do not force-add ignored files. If any candidate looks sensitive or the intended scope is unclear, stop and ask.
3. Determine which app or apps are affected from the changed paths and their actual functionality. Run the documented test command for each affected app only; do not run unrelated apps. For backend changes, run `uv run pytest tests -q` from `backend/`. For frontend changes, run `npm test` from `frontend/`. For other apps, inspect their local instructions and package scripts to select the relevant test command. If no relevant test command exists or the affected app is ambiguous, explain and ask before continuing. If tests fail, stop before committing or pushing.
4. Stage all intended, non-ignored changes with `git add -A`. Review the staged names and full staged diff; ensure the staged set matches the changes you inspected and contains no credentials or unrelated files. Run `git diff --cached --check`. Do not continue if a check fails or the staged scope is unexpected.
5. Draft a specific 5–8-line commit message: one concise subject line, one blank separator, and 3–6 body lines. Make the body accurately cover every distinct change/functionality in the staged diff, grouping related files where appropriate. Include the relevant test result. Avoid generic or unsupported claims.
6. Show the staged file list, test commands and results, and proposed commit message. Ask for the user's confirmation before committing and pushing. If declined, leave the staged changes intact and stop.
7. After confirmation, create the commit with that exact message, then push the current branch to its configured upstream. Never force-push, switch branches, amend, or silently retry. If commit or push fails, report the exact failure and stop.
8. Report the resulting commit hash, branch, push status, and tests run.
