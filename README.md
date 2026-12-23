# triplepstack

One skill for **Claude Code, Codex and Gemini**. It takes a change from an idea, a ticket or an old project to a proven, reviewed pull request.

The agent does the work. A script checks it: tests must really run, findings must really be fixed, and quotes from the code must really exist.

```mermaid
flowchart LR
  I[Idea] -->|greenfield| T[Tickets]
  O[Old project] -->|migration| T
  T --> E[Explore] --> R[Refine] --> P[Plan] --> B[Implement] --> F[Proof] --> V[Review] --> X[Fix] --> A[Audit] --> M[Pull request]
```

## Install

You need git and Python 3.9 or newer.

```sh
git clone https://github.com/tripleP16/triplepstack.git
sh triplepstack/install.sh
```

This copies the skill to `~/.claude/skills` and `~/.agents/skills`, where Claude Code, Codex and Gemini look. Restart any open session.

To review code with another provider, install and sign in to its command-line tool: `claude`, `codex` or `gemini`. For pull requests, `gh` or `glab`.

## Use

| Tool | How to start it |
|---|---|
| Claude Code | `/triplepstack <what you want>` |
| Codex | `$triplepstack <what you want>` |
| Gemini | "use triplepstack to ..." |

It never starts by itself.

| Say | What happens |
|---|---|
| `add a coupon field to the checkout` | Small, safe changes: build, prove, pull request. Anything bigger or risky: all nine stages |
| `ENG-123`, or a ticket link | The same, starting from a Jira, Linear or GitHub ticket. Its acceptance criteria are tracked to the end |
| `ENG-123 only plan` | Stops after the plan |
| `review` | Reviews your branch and changes nothing |
| `why does this test fail` | Finds the cause, fixes it, proves it |
| `skip audit`, `from proof on` | Any mix of stages |
| `greenfield` | Interviews you, maps the flows, writes the main user stories, exports them |
| `migration` | Studies an old project, finds its hidden rules and bugs, writes a spec for each feature, exports them |

It stops and asks before it commits without a plan you approved, pushes, opens a pull request, or writes in a ticket.

**Good to know:** a review sends your change to the provider that reviews it. If your company does not allow that, choose the reviewers in the settings.

## Stacks

It reads the versions from your lock files and gives only the advice that fits them. It also checks the lines you changed for 54 known antipatterns. Each one must be fixed, or kept with a reason you will see.

| Stack | Advice checked up to | Checks |
|---|---|---|
| TypeScript | 7.1.2 | 5 |
| Vue | 3.5.48 | 8 |
| Nuxt | 4.7.1 | 7 |
| Python | 3.15 | 11 |
| Django | 6.1.4 | 9 |
| Dart | 3.14 | 4 |
| Flutter | 3.50 | 10 |

If your project is newer than the advice, it says so and points to the release notes.

**Add your own:** copy [`TEMPLATE.md`](skills/triplepstack/flavors/stacks/TEMPLATE.md) to `~/.triplepstack/flavors/<stack>.md` for all your projects, or to `.triplepstack/flavors/<stack>.md` in one project. A file with the same name replaces the built-in one.

## Settings

Put them in `~/.triplepstack/settings.json` for all your projects, or in `.triplepstack/settings.json` in one project, which wins. Write only what you want to change.

```json
{ "tracker": "linear", "review": ["claude", "codex"], "audit": ["gemini"] }
```

| Setting | Default | Meaning |
|---|---|---|
| `must_fix` | blocker, hard, medium, soft | Findings that must be fixed |
| `could_share` | `0.6` | Share of the "could fix" findings to fix |
| `antipatterns` | `must_fix` | `tell` only reports them |
| `stops` | plan, pr | Where it waits for you. `pr` cannot be removed |
| `review`, `audit` | chosen by the tool you use | Who reviews: `claude`, `codex`, `gemini` |
| `tracker` | asks | `linear`, `jira` or `github`, for keys such as `ENG-123` |
| `ticket_updates` | `ask` | `never` stops it from offering to update tickets |
| `versions` | read from the project | For example `{"flutter": "3.50"}` |
| `max_parallel` | `3` | Agents at the same time |
| `pr_words`, `pr_diagrams` | `200`, `1` | Size limits for the pull request text |

## Versions

See which one you have:

```sh
python3 ~/.agents/skills/triplepstack/scripts/flow.py version
```

**Update** to the newest version. Your settings stay, and the old copy goes to `~/.triplepstack/backup`.

```sh
cd triplepstack && git switch main && git pull && sh install.sh
```

**Stay on one version**, or go back to one. Do this in a team, so that everybody works the same way.

```sh
cd triplepstack && git fetch --tags && git switch --detach v0.1.0 && sh install.sh
```

Every version has its changes in the [changelog](CHANGELOG.md) and its file in the [releases](https://github.com/tripleP16/triplepstack/releases).

What the numbers mean here:

| Number | Changes when | For example |
|---|---|---|
| **Major** 1.x.x | Something you use stops working the same way | A command or setting is renamed, or a gate becomes stricter by default |
| **Minor** x.1.x | There is something new | A new stack, stage or setting, or advice for a new framework version |
| **Patch** x.x.1 | Something is fixed | A false alarm, a wrong version, a clearer text |

Before 1.0.0, a minor version can also break something. The changelog says so. Version 1.0.0 comes once the whole flow has been used on real work.

## Change it

```sh
python3 tests/run.py
```

Write what changed under `[Unreleased]` in the changelog. To publish a version:

```sh
python3 tools/release.py new 0.2.0
git push --follow-tags
```

The first command runs the tests, sets the version, dates the changelog, commits and tags. It stops if anything does not agree. The tag then makes GitHub run the tests again and publish the release with its file.

## Not tested yet

- Live reviews by the three providers, opening a real pull request, and creating real tickets in Jira and Linear. The tests use stand-ins.
- The Dart and Flutter advice comes from the official docs and source code. No Dart or Flutter tool was run.

If something goes wrong, please open an issue with the version and what you asked for.

## Thanks

The ideas come partly from [Matt Pocock's skills](https://github.com/mattpocock/skills), [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills) and Lauren Tan's pstack. This is a separate project, and they are not involved in it.

## License

None chosen yet, so all rights are reserved for now.
