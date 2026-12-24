# 5 Proof

Show that it works. The script records the real output, so run every real check through it (never a no-op command). Only the commands locked at `flow start` count; `flow status` lists them.

`flow run --kind <test|lint|types|build|security|e2e> -- <the locked command>`

1. Run each kind listed in `checks` with its locked command. A test run counts only when its output shows tests ran and none failed.
2. For a bug, once the fix is in and the new test passes, run `flow repro -- <the locked test command>`, optionally followed by arguments that pick the new test, such as its file or name (no `&&`, `||`, `;` or pipes after it). Another command does not count, even one that runs the same test file. flow takes your source edits out, sees the test fail, puts them back, and sees it pass. It does not count when its output shows no test results, when the test also passes without the fix, fails only because something does not exist yet (an import or compile error), or when the change has no test of the bug.
3. Use the feature the way a user would, including one edge case from Refine. For something visual or browser-rendered, follow `references/visual-proof.md` and record it. When UI files change (components, templates, styles) and no new screenshot or recording is cited in `done_when` and no `e2e` run passed on the current code, `flow check` tells the user; with `ui_proof: require` in the settings it refuses.
4. Test the tests: `flow mutate`. It flips comparisons, equality, negations, `and`/`or`, booleans, 0 and 1, and arithmetic in the lines you changed, one at a time, and checks the locked tests catch each break; survivors are listed. Add the missing tests until the score meets `mutation_score` in `flow settings`. If it finds nothing to flip, flip the most important new condition by hand and run `flow run --kind mutation --keep-going -- <the locked test command>` (it may add arguments that pick tests, nothing else), then undo it. A hand-made break must be in source this change touches, not in a test.
5. Run `flow spots` as an advisory supplementary check for known antipatterns in changed lines. Fix real issues; if `antipatterns` is set to `must_fix`, keep an exception only with a reason in the brief: `"allowed": {"vue/v-html src/News.vue": "sanitized in clean()"}`.
6. If the brief sets a performance target, follow `references/performance.md`: `flow perf --metric '<regex>' -- <benchmark>` measures the old and the new code several times each and records the medians.

Shortcuts that count as failure: skipping or deleting a test, adding tautological dummy assertions (`assert True`, `assertEqual(2, 2)`), an early `return` in a test, an `if False:` branch, a swallowed `AssertionError` or an empty `catch {}`, loosening an assertion, special-casing the test's input, or changing an expected value to match the output. If a test really must change, put its path and the reason in `test_changes`, tell the user, and name that path in the PR text: `flow check pr` refuses a PR that leaves it out.

Run `flow check proof`. If the code changes afterwards, the proof is out of date and has to run again.
