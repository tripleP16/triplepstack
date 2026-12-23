# 1 Explore

Find what could go wrong before anything is decided. Read only.

1. Read the request, the project's rules, the code it touches, the callers of that code, and its tests.
2. Look for:
   - **Contradictions:** request against code, docs against code, two places that do the same thing differently.
   - **Reuse:** components, helpers and patterns that already exist. Search before you say there are none.
   - **Problems:** edge cases, other users of the same data or API, old data, and the risks listed in `SKILL.md`.
3. For a bug, find one fast command that fails because of it: `flow run --kind repro --keep-going -- <command>`. Look for the cause only after it fails for the right reason.
4. In a large codebase, up to three read-only helpers can search in parallel, each with a different question.

Report in ten lines or fewer, worst problem first, with `file:line` for each claim.
