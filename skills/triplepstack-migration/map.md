# The map

Two kinds of file, so that flows can be explored at the same time. Paths are relative to the old project. Use the user's own words.

`.migration/map.json`:

```json
{
  "name": "Old shop to new shop",
  "why": "Nobody can maintain the old one",
  "old": "../old-shop",
  "new": "Nuxt 4, same database",
  "must_keep": ["Links in old emails keep working"],
  "switch": "Flow by flow. The old shop stays on for two weeks as the way back",
  "entries": [
    {"id": "E1", "what": "POST /cart", "at": "routes/cart.js:4", "flow": "F1"},
    {"id": "E2", "what": "GET /fax", "at": "routes/fax.js:2", "skip": "not used since 2019, the user agreed"}
  ],
  "flows": [{"id": "F1", "name": "Buy something", "who": "Customer", "steps": ["Adds a product", "Pays"], "confirmed": true}],
  "ignored": [{"files": "tools/*", "why": "only used by developers"}]
}
```

`.migration/flows/F1.json`, one for each flow:

```json
{
  "files": ["routes/cart.js", "src/cart.js"],
  "features": [{
    "id": "F1-1", "title": "Add a product to the cart", "entries": ["E1"], "used": "yes, seen in the logs", "move": "yes",
    "today": "The customer adds a product and sees the new total.",
    "rules": [{"text": "Shipping is free from 50 euros", "at": "src/cart.js:9", "code": "total >= 50", "example": "49.99 pays 4.95, 50.00 pays 0"}],
    "needs": []
  }],
  "findings": [
    {"id": "F1-C1", "feature": "F1-1", "kind": "caveat", "topic": "defaults", "what": "An empty amount is saved as 1",
     "at": "src/cart.js:3", "code": "qty || 1", "proof": "ran", "decision": "keep", "example": "no amount saves 1"},
    {"id": "F1-C2", "feature": "F1-1", "kind": "bug", "topic": "numbers", "what": "Amount 0 also saves 1",
     "at": "src/cart.js:3", "code": "qty || 1", "proof": "ran", "decision": "fix", "instead": "Amount 0 removes the product", "example": "amount 0 leaves an empty cart"}
  ],
  "looked": {"inputs": "no upper limit in code or database", "defaults": "F1-C1", "numbers": "F1-C2"},
  "decided": true
}
```

- **`at`** of an entry is `told` when it is not in the code, such as a job set up on the server.
- **Ids** of features and findings start with the id of their flow.
- **`code`** is a short quote of the whole statement or condition, copied exactly: at least 6 characters and two words or symbols, without cutting a name in two. The script looks for it at that line.
- **`example`** can be run on the old and the new version. Needed for every rule and for findings to `keep` or `fix`.
- **`kind`:** caveat, bug, security. **`proof`:** ran, read, user. With `user`, leave out `at` and `code`.
- **`decision`:** keep, fix (with `instead`), drop, later.
- **`move`:** yes, or no with `why_not`. Then it needs no rules.
- **`looked`** needs all twelve topics of `explore.md`.
- **`needs`:** features that must be finished first, also from other flows. Keep it short.
- **`files`, `ignored` and `scope`** take patterns: `src/cart/*` covers everything below. `scope` in `map.json` limits the whole migration to some folders. `also` adds file types the script does not know as code, such as `*.4gl`.
