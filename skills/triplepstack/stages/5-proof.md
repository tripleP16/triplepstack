# 5 Proof

Show that it works. The script records the real output, so run every check through it:

`flow run --kind <test|lint|types|build|e2e|repro|mutation> -- <command>`

1. Run each kind listed in `checks`, plus the same `repro` command for a bug.
2. Use the feature the way a user would, including one edge case from Refine. For something visual, look at it and record it.
3. Test the tests. Flip the most important new condition in the code, then run `flow run --kind mutation --keep-going -- <test command>`. If the tests still pass, a test is missing: add it. Undo the flip either way.
4. Run `flow spots`. It lists known antipatterns in the lines you changed. Fix each one. Keep one only for a real reason, and write it in the brief: `"allowed": {"vue/v-html src/News.vue": "sanitized in clean()"}`. The user will see it.
5. If the brief sets a performance target, follow `references/performance.md`.

Shortcuts that count as failure: skipping or deleting a test, loosening an assertion, special-casing the test's input, or changing an expected value to match the output. If a test really must change, put its path and the reason in `test_changes` and tell the user.

Run `flow check proof`. If the code changes afterwards, the proof is out of date and has to run again.
