# 1 Explore

Find what could go wrong before anything is decided. Read only.

Whenever your tool supports subagents, delegate exploration to one or more fresh read-only subagents (up to three in parallel on a large codebase, each with a distinct question) so raw file dumps stay out of the main conversation.

1. Read the request, the project's rules, the code it touches, the callers of that code, and its tests.
2. Look for:
   - **Contradictions:** request against code, docs against code, two places that do the same thing differently.
   - **Reuse:** components, helpers and patterns that already exist. Search before you say there are none.
   - **Problems:** edge cases, other users of the same data or API, old data, and the risks listed in `SKILL.md`.
3. For a bug, find one fast command that fails because of it: `flow run --kind repro --keep-going -- <command>`. Look for the cause only after it fails for the right reason. A test that cannot load, or that collects nothing, fails for the wrong one and does not count.

Report in ten lines or fewer, worst problem first, with `file:line` for each claim.
