# Create GitHub Issues

`<cmd>` is `green` for stories and `mig` for migration specs.

1. `<cmd> export --to github --where owner/repo` changes nothing. It prints the list, says if the repository is public, and gives a code. If an issue with the same title already exists, it stops and says so.
2. Show the user the list and the place. In a public repository anyone can read them, with any quotes from the old code, so say it.
3. After a yes, run the same command with `--go <code>`. If it stops halfway, run it again: it never repeats one it already made.

- Parent and "blocked by" links need gh 2.94 or newer. With an older one, the text still names them.
- `--label <name>` must exist already.
- Not signed in: ask the user to run `gh auth login`.
- No `gh`, but a GitHub connector: add `--by connector` and follow what it prints. The script still asks gh whether the repository is public when it can, and refuses `--with-security` when it cannot tell.
- Only `green`: `--parent <number>` puts them all under one issue.
- Only `mig`: `--flat` leaves out the parent issues. Security findings stay out of the text. `--with-security` adds them, only in a private repository and only if the user asks.
