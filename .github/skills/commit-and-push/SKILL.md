---
name: commit-and-push
description: "Review all pending changes, then commit and push after approval."
disable-model-invocation: true
---
Review and prepare all changes in the current Git repository for a commit and push.

1. Inspect the current branch and complete worktree state, including staged, unstaged, and untracked files. Read the full diffs and inspect untracked files that would be included. Do not discard, overwrite, or amend any existing work.
2. Before staging, identify credentials, secrets, private keys, environment files, generated output, or other files that should not be committed. Never stage or expose their contents. Respect `.gitignore`; do not force-add ignored files. If any candidate looks sensitive or the intended scope is unclear, stop and ask.
3. Do not run tests as part of committing or pushing; CI runs them. Run them only if the user asks (`.\dev --test`).
4. Stage all intended, non-ignored changes with `git add -A`. Review the staged names and full staged diff; ensure the staged set matches the changes you inspected and contains no credentials or unrelated files. Run `git diff --cached --check`. Do not continue if a check fails or the staged scope is unexpected.
5. Draft a specific 5–8-line commit message: one concise subject line, one blank separator, and 3–6 body lines. Make the body accurately cover every distinct change/functionality in the staged diff, grouping related files where appropriate. Avoid generic or unsupported claims.
6. Show the staged file list, and proposed commit message. Ask for the user's confirmation before committing and pushing. If declined, leave the staged changes intact and stop.
7. After confirmation, create the commit with that exact message, then push the current branch to its configured upstream. Never force-push, switch branches, amend, or silently retry. If commit or push fails, report the exact failure and stop.
8. Report the resulting commit hash, branch, and push status.
9. Give a pull request title and description ready to paste. Base them on every commit the branch adds over the remote `develop` (`git fetch origin develop`, then `git log origin/develop..HEAD`), not only the last one. The title is one specific line of at most 70 characters; the description is a few bullets. Do not open the pull request unless the user asks.
