# Create Linear issues

`<cmd>` is `green` for stories and `mig` for migration specs.

1. Use the Linear connector. Tool names change, so look for the ones that list teams, search issues and create an issue. If not connected:
   - Antigravity: install the Linear plugin from the Agent Marketplace, or add `"linear": {"url": "https://mcp.linear.app/mcp"}` under `mcpServers` in `~/.gemini/config/mcp_config.json`
   - Claude: `claude mcp add --transport http linear https://mcp.linear.app/mcp`, then `/mcp` to sign in
   - Codex: `codex mcp add linear --url https://mcp.linear.app/mcp`
2. Ask which team, and which project if they use them. Look for issues with the same titles first.
3. `<cmd> export --to linear --where "<team>"` changes nothing. It prints the list and a code. Show it and wait for a yes.
4. Run it again with `--go <code>`. It prints the first issue. Create it with exactly that title and text, set the parent and "blocked by" it names, then run the `<cmd> made` line it gives you to get the next one.
5. If a call fails and you cannot tell whether the issue was made, look in Linear before trying again.

Only `mig`: `--flat` leaves out the parent issues. `--with-security` puts security findings in the text, only if the user wants everyone in that team to read them.
