# 5 Proof

Show that it works. The script records the real output, so run every real check through it (never a no-op command):

`flow run --kind <test|lint|types|build|e2e|repro|mutation> -- <command>`

1. Run each kind listed in `checks` (using the project's native AST linters such as `ruff`, `eslint`, `tsc`, or `dart analyze`), plus the same `repro` command for a bug.
2. Use the feature the way a user would, including one edge case from Refine. For something visual or browser-rendered, follow `references/visual-proof.md` and record it.
3. Test the tests. After tests pass on the final code, flip the most important new condition in the code and run `flow run --kind mutation --keep-going -- <same test command>`. If the tests still pass, a test is missing: add it. Keep the code loading: a flip that breaks an import or the build stops the tests before they test anything, and does not count. Undo the flip either way.
4. Run `flow spots` as an advisory supplementary check for known antipatterns in changed lines. Fix real issues; if `antipatterns` is set to `must_fix`, keep an exception only with a reason in the brief: `"allowed": {"vue/v-html src/News.vue": "sanitized in clean()"}`.
5. If the brief sets a performance target, follow `references/performance.md`.

Shortcuts that count as failure: skipping or deleting a test, adding tautological dummy assertions (`assert True`), loosening an assertion, special-casing the test's input, or changing an expected value to match the output. If a test really must change, put its path and the reason in `test_changes` and tell the user.

Run `flow check proof`. If the code changes afterwards, the proof is out of date and has to run again.
