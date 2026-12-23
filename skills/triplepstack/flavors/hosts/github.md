# GitHub

- **Check first:** `gh auth status`, and the template in `.github/pull_request_template.md`.
- **Open:** `gh pr create --draft --base <target> --head <branch> --title "<title>" --body-file .flow/pr.md`
- **Stacked:** set `--base` to the branch of the PR below. Point it back to the main branch once that one merges.
- **Video or image:** add `--attach <file>` (gh 2.99 or newer). To place it, reference the local path in the text and gh swaps in the link. With an older gh, open the PR without it and ask the user to drag the file in. Never commit recordings.
- **Checks:** `gh pr checks --watch`. Read failures with `gh run view --log-failed`.
- **Comments:** `gh pr view --comments`, and `gh api repos/{owner}/{repo}/pulls/<number>/comments` for those on lines.
- **Diagram:** a `mermaid` code block shows inline.
