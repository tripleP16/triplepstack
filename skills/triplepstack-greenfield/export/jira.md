# Create Jira work items

`<cmd>` is `green` for stories and `mig` for migration specs.

1. Ask for the project key. Stories and features become a `Story`, and the flows of a migration an `Epic`. If the project names them differently, use `--type`, and `--flow-type` with `mig`.
2. Look for work items with the same titles first, with the Atlassian connector or `acli jira workitem search --jql 'project = ABC AND summary ~ "words"' --json`. If neither is connected:
   - Antigravity: add `"atlassian": {"url": "https://mcp.atlassian.com/v2/mcp"}` under `mcpServers` in `~/.gemini/config/mcp_config.json`, or install an Atlassian plugin from the Agent Marketplace if it lists one
   - Claude: `claude mcp add --transport http atlassian https://mcp.atlassian.com/v2/mcp`, then `/mcp` to sign in
   - Codex: `codex mcp add atlassian --url https://mcp.atlassian.com/v2/mcp`
3. `<cmd> export --to jira --where ABC` changes nothing. It prints the list and a code. Show it and wait for a yes.
4. Run it again with `--go <code>`.
   - With `acli` installed, it creates them all and prints which ones need a "blocks" link.
   - Otherwise it prints one at a time. Create each with the connector, under the parent it names, then run the `<cmd> made` line it gives you.
5. Add the "blocks" links it lists. Open the first one to check it reads the right way round before adding the rest.
6. If a call fails and you cannot tell whether the item was made, look in Jira before trying again.

- Only `green`: `--parent ABC-1` puts them all under one epic.
- Only `mig`: `--flat` leaves out the epics. `--with-security` puts security findings in the text, only if the user wants everyone in that project to read them.
- Jira on the company's own server: give the user the story or spec files to copy from.
