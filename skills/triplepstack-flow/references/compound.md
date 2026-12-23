# Compound: institutional memory after shipping

Capture durable engineering lessons once the work is proven, so future sessions (across Claude Code, Codex, and Antigravity) never repeat the same mistake.

1. Run `flow compound` to generate a secret-scrubbed draft from `.flow/brief.json`, `.flow/findings.json`, and `.flow/proof.json`.
2. Keep only **reusable** knowledge:
   - Non-obvious domain invariants or contracts that broke or nearly broke.
   - Root causes of tricky bugs, concurrency races, or security edge cases.
   - Project-specific stack or lint rules that belong in `.triplepstack/flavors/<stack>.md`.
   - Delete one-off task chatter, file lists that git already stores, and anything obvious from the code.
3. Choose the right destination with the user before writing:
   - **Solution record:** `flow compound --write docs/solutions/YYYY-MM-DD-<slug>.md` for deep bug/security/architecture writeups.
   - **Repo instructions:** propose a 1–3 line bullet for `AGENTS.md` or `CLAUDE.md` only when every future task touching that area must obey it.
   - **Stack rule:** add a reusable rule to `.triplepstack/flavors/<stack>.md` (or `.json`) when it is a recurring pattern.
4. Never commit secrets, tokens, or personal data, and never edit `AGENTS.md`, `CLAUDE.md`, or `docs/solutions/` without the user's explicit ok.
