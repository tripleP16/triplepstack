# 2 Refine

Settle every decision before planning. Count settled topics instead of giving a confidence score, because models rate themselves too high.

1. Look up facts yourself, in the code and in the ticket if there is one. Ask the user only about decisions.
2. Walk the edge cases: empty, very large, duplicate, wrong order, two at once, slow or offline, no permission, old data. Ask about the ones where the right behaviour is a choice.
3. Ask everything open in one message, most important first. Give a recommended answer to each, worded so that "yes" accepts it. Hold back questions that depend on another answer.
4. Repeat until nothing is open, then fill in these parts of `.flow/brief.json` and leave the rest as it is. Keep `from` on each `done_when` item that came from a ticket criterion, so the ticket check can still match them:

```json
{
  "done_when": [{"text": "a result someone can check", "proof": ""}],
  "out_of_scope": ["..."],
  "checklist": [
    {"topic": "goal", "status": "decided", "answer": "..."},
    {"topic": "reuse", "status": "known", "answer": "...", "source": "src/ui/Button.vue"}
  ],
  "risk": ["user input"]
}
```

- **Topics, all required:** goal, done-when, out-of-scope, edge-cases, data-contracts, reuse, tests.
- **Status:** `known` (give the source), `decided` (the user answered), `assumed` (shown to the user with the plan), `open`.

Run `flow check refine`.
