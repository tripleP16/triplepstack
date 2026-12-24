# Create GitLab Issues

`<cmd>` is `green` for stories and `mig` for migration specs.

1. `<cmd> export --to gitlab --where group/project` changes nothing. It prints the list, says if the project is public, and gives a code. If an issue with the same title already exists, it stops and says so.
2. Show the user the list and the place. In a public project anyone can read them, with any quotes from the old code, so say it.
3. After a yes, run the same command with `--go <code>`. If it stops halfway, run it again: it never repeats one it already made.

- It creates the issues through `glab api`, so it works with gitlab.com and self-managed GitLab alike. "Needs first" links are written in the text; add blocking links in GitLab if your plan has them.
- `--label <name>` is created on the fly by GitLab if it does not exist.
- Not signed in: ask the user to run `glab auth login`.
- No `glab`, but a GitLab connector: add `--by connector` and follow what it prints. The script still asks glab whether the project is public when it can, and refuses `--with-security` when it cannot tell.
- Only `green`: `--parent` is not used on GitLab; name the parent issue in the text instead.
- Only `mig`: `--flat` leaves out the parent issues. Security findings stay out of the text. `--with-security` adds them, only in a private project and only if the user asks.
