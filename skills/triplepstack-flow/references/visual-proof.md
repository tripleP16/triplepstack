# Visual & browser verification

Use this when a change affects rendered UI, layout, navigation, or client-side state.

1. **Baseline (before):** if comparing visually against the base branch, create an isolated checkout with `flow worktree create visual-base --base <base>` so your working changes stay untouched, run the app there, and capture the baseline screenshot or <20s video. Clean up afterwards with `flow worktree clean visual-base`.
2. **After:** run the exact same user steps (including one edge case from Refine) on the current branch using Playwright, Chrome DevTools, or the harness browser agent.
3. **Verify runtime health:** check browser console errors, uncaught page errors, and failed network requests (`4xx`/`5xx`)—a UI that looks right while throwing console errors is not proven.
4. **Record proof:** save screenshots/recordings outside git (e.g., `.flow/visual-before.png`, `.flow/visual-after.png`), scrub any personal data or tokens before attaching to a PR, and cite the artifact path in `brief.json` `done_when[].proof`.
