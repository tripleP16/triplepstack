# Create Azure Boards work items

`<cmd>` is `green` for stories and `mig` for migration specs.

1. `<cmd> export --to azure --where <organization>/<project>` changes nothing. It prints the list, says if the project is public, and gives a code. It does not look for work items with the same title: ask the user whether any of these exist already.
2. Show the user the list and the place. In a public project anyone can read them, with any quotes from the old code, so say it.
3. After a yes, run the same command with `--go <code>`. If it stops halfway, run it again: it never repeats one it already made.

- It creates them with `az boards work-item create`, from the `azure-devops` extension of the Azure CLI. The type is `User Story` (and `Epic` for `mig` parents) unless `--type` names another, such as `Product Backlog Item` in a Scrum project or `Issue` in a Basic one.
- `--label <name>` becomes a tag.
- "Needs first" links are written in the text. At the end it lists the blocking links and the parents still to set in Azure Boards: set them there, or ask the user to.
- Not signed in: ask the user to run `az login`, and `az extension add --name azure-devops` if `az boards` is missing.
- No `az`, but an Azure DevOps connector: add `--by connector` and follow what it prints. `--with-security` is refused when the script cannot tell whether the project is public.
- A made item is recorded as `AB#<id>`: `<cmd> made <ID> AB#123 <link>`.
- Only `mig`: `--flat` leaves out the parent items. Security findings stay out of the text. `--with-security` adds them, only in a private project and only if the user asks.
