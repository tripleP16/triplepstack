# Linear

- **Read:** use the Linear connector. Tool names change, so look for the one that gets an issue by its key. Ask for comments, relations, parent, sub-issues and attachments too.
- **Not connected:** give the user the line for their tool. Add `/readonly` to the address if they want no write access.
  - Antigravity: install the Linear plugin from the Agent Marketplace, or add `"linear": {"url": "https://mcp.linear.app/mcp"}` under `mcpServers` in `~/.gemini/config/mcp_config.json`
  - Claude: `claude mcp add --transport http linear https://mcp.linear.app/mcp`, then `/mcp` to sign in
  - Codex: `codex mcp add linear --url https://mcp.linear.app/mcp`
- **Link the work:** put the key in the branch name and the PR title. The project's own branch format wins over the name Linear suggests.
- **In the PR text:** `Fixes ABC-123` finishes the ticket when the PR merges. Use `Part of ABC-123` in every PR that does not complete it.
