---
description: Review all pending changes, then commit and push after approval.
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
9. Write the pull request title and description. Base them on every commit the branch adds over the remote `develop` (`git fetch origin develop`, then `git log origin/develop..HEAD`), not only the last one. The title is one specific line of at most 70 characters, and never the branch name. The description follows `.github/PULL_REQUEST_TEMPLATE.md`: fill `## Summary` with a few bullets and tick the matching `## Type of change` box; leave the testing checkboxes as they are, since tests were not run here.
10. Check for an open pull request on this branch: `gh pr list --head <branch> --state open --json number,title,url`.
    - If one exists, the push already updated it, and its title and description are not changed by a push. Show its number, URL and current title, and give the new title and description. Update it with `gh pr edit <number> --title "<title>" --body-file <file>` only after the user confirms.
    - If none exists, give a link that opens GitHub's new pull request page with the title and description already filled in: `https://github.com/<owner>/<repo>/compare/develop...<branch>?quick_pull=1&title=<URL-encoded title>&body=<URL-encoded description>` (take `<owner>/<repo>` from `git remote get-url origin`; keep the whole link under about 8,000 characters, else shorten the description). Also print the title and description as plain text to paste.
    - Do not create the pull request unless the user asks.
