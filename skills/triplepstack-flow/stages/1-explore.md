# 1 Explore

Find what could go wrong before anything is decided. Read only, except a new failing test that reproduces a bug.

For a small targeted area, read it directly. When exploration spans many files or independent areas and your tool supports subagents, delegate distinct questions to `triplepstack:triplepstack-explorer` (`triplepstack-explorer` when installed with `flow install-agents`; up to `max_parallel` in `flow settings`) so raw file dumps stay out of the main conversation; pass exact paths, the specific question, and the 10-line `file:line` return format, since subagents do not see prior chat history. A scout only reads and summarizes, so start it on your harness's fast, cheap model tier when the spawn call takes one (Claude Code's Agent tool: `model: "haiku"`); the agent file names no model, because the same file loads in harnesses whose tiers differ. Write the repro yourself.

1. Read the request, the project's rules, the code it touches, the callers of that code, and its tests.
2. Look for:
   - **Contradictions:** request against code, docs against code, two places that do the same thing differently.
   - **Reuse:** components, helpers and patterns that already exist. Search before you say there are none.
   - **Problems:** edge cases, other users of the same data or API, old data, and the risks listed in `SKILL.md`.
3. For a bug, write one fast test that fails because of it, and run it with `flow run --kind test --keep-going -- <the locked test command>`. Look for the cause only after it fails for the right reason. A test that cannot load, or that collects nothing, fails for the wrong one. Once the fix is in, `flow repro` in Proof checks the same test fails without it.

Report in ten lines or fewer, worst problem first, with `file:line` for each claim.
