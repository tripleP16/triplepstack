# Explore one flow

1. **Follow it through the code,** from each entry to the database and back. List every file you read in `files`.
2. **Look where reading does not reach:**
   - Tests, and above all the ones with odd names or numbers.
   - Past fixes: `git log --oneline -i -E --grep='fix|bug|revert|hotfix|workaround' -- <files>`. Each one marks a case that surprised somebody.
   - `TODO`, `FIXME` and `HACK` comments, database triggers and constraints, configuration, scheduled jobs.
   - Known bugs in their tracker, if the user points you to it.
3. **Split the flow into features.** A feature is something a person can do and check alone. Write down its rules, each with the code it comes from and an example: "49.99 pays 4.95, 50.00 pays nothing".
4. **Go through every topic.** Each finding is one of three kinds. A **caveat** works, but not as anyone would guess. A **bug** does something nobody wants. A **security** finding is something someone could use to do harm. In `looked`, name the findings, or say in a few words what you checked:

| Topic | Look for |
|---|---|
| inputs | limits, empty, very long, wrong type, what is quietly cut or fixed |
| defaults | silent fallbacks, magic values such as 0, -1 or 9999 |
| permissions | who can really do this, checks only in the screen, special users |
| numbers | rounding, currency, tax, units, sorting of numbers stored as text |
| time | time zones, summer time, end of month, "today", expiry |
| repeats | double click, retry, two at once, order of events |
| errors | swallowed errors, half-finished work, what the user sees |
| effects | mails, files, queues, webhooks, logs others read |
| outside | services it calls, systems that call it or share its data |
| data | old rows that break today's rules, empty columns, encodings, deleted items |
| settings | environment, flags, hard-coded customers, differences between servers |
| links | addresses in bookmarks, mails and search engines, redirects, translations |

5. **Try to prove each bug,** with a test or a run on a safe copy. In one study, about one in five bugs that an AI reported was not real. Mark it `ran` when you saw it happen, `read` when you only read it, `user` when they told you.
6. **Look once more for what is missing,** in the longest file and the deepest nested conditions, where rules hide best. For a flow with money, access or data that can be lost, offer a second look by a fresh agent or another tool. Give it the files and your list, and ask only for what is not on it.

