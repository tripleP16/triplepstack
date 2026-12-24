# After merge: watch, roll back, learn

Open this when the user merges a PR from this flow and asks what to do next, when a deploy of it goes wrong, or when an incident or a security advisory starts a new flow. Agents never deploy, roll back, change flags or infrastructure on shared systems, or page anyone: they say what a human should run or check, and they read logs and dashboards only through tools the user has connected.

## Watch the release

Use the **Signal** the plan named (`references/release-safety.md`). Give the user a short checklist they can follow while the release goes out:

- **Errors:** the error tracker's new issues and the error rate of the endpoints or jobs the change touched, compared with the hour before.
- **Latency and saturation:** p95 latency of those endpoints, queue depth and consumer lag for changed jobs, database load for changed queries.
- **Business signal:** the one number that shows the feature works, such as orders placed or sign-ins completed.
- **Logs:** the log query that finds the new code path, with the field or message to look for. Write it in the project's log tool syntax when the stack flavor or the repository shows one.
- **How long:** until the canary or percentage rollout reaches everyone, and at least one normal traffic peak.

If the user connected an observability tool (Sentry, Datadog, Grafana, CloudWatch, a log MCP), read the same signals yourself and report them with links. Otherwise give the checklist and ask the user what they see.

## Canary and rollback

- Name the rollout in the PR: flag percentage, canary hosts, one tenant, or everyone.
- Write the rollback as commands or clicks, in order, in the PR: turn the flag off, revert the merge commit, or the documented down migration. Say what data written since the deploy does after a rollback.
- Say when to roll back without waiting for a fix: the error rate or latency crosses the level the plan named, or the business signal drops.
- A revert is a new flow (`--kind bug`, with `--stages proof,pr` when it is the plain `git revert` of one merge): prove the old tests pass on the revert.

## When something breaks: incident, then postmortem

1. **Stop the harm first.** Suggest the rollback above to the user. Do not debug while users are hurt, unless the user says the rollback is worse.
2. **Collect the facts** in a file the user keeps (not `.flow/`): when it started, what users saw, the first signal, the deploys and flags changed around then, and what was done when. Quote log lines and links; do not paste customer data or secrets.
3. **Find the cause** with a new flow: `flow start --kind bug --ticket <incident or ticket>`. The repro test reproduces the failure (`flow repro`), and the fix goes through review and audit like any risky change (`--risk` for what it touched).
4. **Postmortem.** Draft it for the user, blameless: summary, impact (who, how long, how many), timeline, root cause, why tests and review did not catch it, what went well, and follow-ups each with an owner and a ticket. The user decides what is shared and with whom.
5. **Keep the lesson.** If the cause is a non-obvious invariant, run `flow compound` (`references/compound.md`) to propose a short note for the user's approval.

## Security advisories and dependency fixes

A plain version bump with no code change is for the project's update bot (Dependabot, Renovate), not this flow. Use the flow when an advisory needs code or config changes, or when a ticket asks for an upgrade with breaking changes:

1. **Check it applies.** Read the advisory (GHSA, CVE, OSV): the affected versions, the vulnerable function or option, and the fixed version. Find whether the project calls it (`grep`, the lockfile, the import graph). Say to the user when it does not apply, with the evidence, and stop unless they still want the upgrade.
2. **Start** with `flow start --kind bug --risk security --check test --check security`. The security check is the project's own scanner (`pip-audit`, `npm audit`, `pnpm audit`, `cargo audit`, `govulncheck`, `osv-scanner`); it must fail before the upgrade and pass after.
3. **Upgrade the smallest step** that fixes it: the patched minor or patch version, not the newest major, unless the user asks. Update the lockfile with the package manager, never by hand.
4. **Read the changelog** between the two versions for breaking changes and deprecations, and fix the call sites. When the vulnerable call is reachable, write a test that shows the safe behaviour.
5. **PR text:** the advisory ID and link, whether the project was affected and how you know, the versions, what changed in the code, and whether a deploy is urgent. In a public repository, do not describe how to exploit an unfixed issue: ask the user first.
