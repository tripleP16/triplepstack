# Azure Boards

- **Read:** `az boards work-item show --id <id> --expand all` (from the `azure-devops` extension of the Azure CLI). Its `System.Description` and `Microsoft.VSTS.Common.AcceptanceCriteria` fields hold the request and the criteria, as HTML: read them as text. An Azure DevOps connector works too.
- **Not signed in:** ask the user to run `az login`, and `az devops configure --defaults organization=https://dev.azure.com/<org> project=<project>` if the organization or project is unset.
- **Comments:** `az boards work-item show` does not print the discussion. Read it in the work item page or through a connector, or ask the user for any decision made there.
- **Link the work:** put the id in the branch name, such as `ab-123-order-a-cake`, and `AB#123` in the commit message and the PR text: Azure Repos links the work item from it. `az repos pr create --work-items 123` links it too.
- **Closing:** a linked work item moves to its done state when the PR completes only if the repository's settings say so. Do not change its state by hand unless the user asks (`ticket_updates`).
- **In the shell**, put the key in quotes: `'AB#123'`.
