# Jira

- **Read:** use the Atlassian connector if there is one. Otherwise, if `acli` is installed and signed in:
  - `acli jira workitem view ABC-123 --fields "*all" --json` (acceptance criteria are often in a custom field)
  - `acli jira workitem comment list --key ABC-123 --json`
  - `acli jira workitem link list --key ABC-123 --json`
- **Not connected:** give the user the line for their tool.
  - Antigravity: add `"atlassian": {"url": "https://mcp.atlassian.com/v2/mcp"}` under `mcpServers` in `~/.gemini/config/mcp_config.json`, or install an Atlassian plugin from the Agent Marketplace if it lists one
  - Claude: `claude mcp add --transport http atlassian https://mcp.atlassian.com/v2/mcp`, then `/mcp` to sign in
  - Codex: `codex mcp add atlassian --url https://mcp.atlassian.com/v2/mcp`
- **Jira on the company's own server:** these are for Atlassian Cloud. Ask the user to paste the ticket.
- **Link the work:** put the key, in capitals, in the branch name, the commits and the PR title.
- **In the PR text:** name the key. Unlike in Linear, words such as "Fixes" do not move the ticket by themselves.
