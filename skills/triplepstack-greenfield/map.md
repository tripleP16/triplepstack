# The map

`.greenfield/map.json`. Use the user's own words.

```json
{
  "name": "Corner Bakery Orders",
  "problem": "Orders come by phone and get lost on paper",
  "result": "No lost orders in a week",
  "people": [{"id": "P1", "name": "Customer"}, {"id": "P2", "name": "Baker"}],
  "limits": ["Ready before Easter"],
  "not_now": ["Paying online"],
  "flows": [{
    "id": "F1", "name": "Order a cake", "who": "P1", "when": "first", "confirmed": true,
    "starts": "The customer opens the page",
    "steps": ["Picks a cake", "Picks a day", "Leaves a name and phone"],
    "ends": "The customer sees an order number",
    "goes_wrong": [{"case": "the day is full", "then": "the page offers the next free day", "story": "S2"}]
  }],
  "stories": [{
    "id": "S1", "title": "Order one cake and see its number", "flow": "F1", "who": "P1",
    "want": "to order a cake for a day", "so": "I do not have to call",
    "criteria": ["After sending, the page shows an order number", "The order is still there after a restart"],
    "needs": []
  }],
  "unsure": [{"question": "How many orders fit in a day?", "guess": "20", "story": "S2"}]
}
```

- `when`: `first` or `later`. Only `first` flows need steps and stories.
- `goes_wrong.story`: the story that handles it, or `later` if the user agreed to leave it out.
- `needs`: stories that must be finished before this one. Most should need none, or only the first.
- `unsure`: leave out `guess` when there is none, and `story` when it is about the whole product.
