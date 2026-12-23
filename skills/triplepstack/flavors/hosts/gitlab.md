# GitLab

Say "merge request" or "MR" to the user, not "PR".

- **Check first:** `glab auth status`, and the templates in `.gitlab/merge_request_templates/`.
- **Open:** push the branch, then `glab mr create --draft --source-branch <branch> --target-branch <target> --title "<title>" --description-file .flow/pr.md --yes`
- **Stacked:** set `--target-branch` to the branch of the MR below. Check the target again after that one merges.
- **Video or image:** add `--attach <file>` (marked experimental, so check `glab mr create --help`). It goes at the end of the description. Without it, ask the user to drag the file in. Never commit recordings.
- **Checks:** `glab ci status --live`. Read a failed job with `glab ci trace <job>`.
- **Comments:** `glab mr view <number> --comments`.
- **Diagram:** a `mermaid` code block shows inline.
- **Self-hosted:** set `GITLAB_HOST` if the server is not gitlab.com.
