# Security, for risky changes

Naming a danger does not remove it. Each threat needs a change in the code and a check.

**In Plan:** for each entry point the change adds or touches, ask who can call it, what they control, and what they could reach. List the real threats, five at most, in `brief.json`:

```json
"threats": [{"threat": "a user opens another user's order", "task": "T2", "check": "test: other user's id returns 404"}]
```

**Look hardest here,** where strong models still fail most: cryptography and randomness, login and access control, sessions, two requests at once, and secrets or personal data in logs and errors.

**While building:**
- Check permission on the server, for the exact record, on every entry point.
- Treat all outside input as data: parameters for queries, encoding for output, an allowed list for paths and URLs.
- Use the platform's own login, session and crypto functions. Never invent them.
- Fail closed. An error must not grant access.

**In Proof:** one test per threat that tries the attack and is refused. Run the project's dependency and code scanners.
