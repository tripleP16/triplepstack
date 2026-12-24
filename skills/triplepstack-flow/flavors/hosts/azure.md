# Azure DevOps Repos

Say "pull request" to the user. Commands come from the `azure-devops` extension of the Azure CLI (`az extension add --name azure-devops`, which the user runs).

- **Check first:** `az account show` and `az devops configure --list`. If the organization or project is unset, pass `--org https://dev.azure.com/<org> --project <project>` or ask the user to configure the defaults.
- **Open:** push the branch, then `az repos pr create --draft true --source-branch <branch> --target-branch <target> --title "<title>" --description "$(cat .flow/pr.md)"`. Add `--work-items <id>` to link an Azure Boards item. The guard asks before it runs.
- **Stacked:** set `--target-branch` to the branch of the PR below. Check the target again after that one merges.
- **Checks:** `az repos pr policy list --id <number>` shows the build and review policies and their state. A failed build is in `az pipelines runs show --id <run>`.
- **Comments:** read them in the PR page, or through a connector; the CLI has no command that lists threads.
- **Video or image:** ask the user to drag the file into the description. Never commit recordings.
- **Diagram:** check that a `mermaid` block renders in the PR preview; if it does not, describe the flow in a short list instead.
- **Tickets:** `AB#<id>` in a commit message or PR text links an Azure Boards item when the project uses Boards.
