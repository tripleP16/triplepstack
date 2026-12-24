import json
import os
import sys
import unittest
from pathlib import Path
import test_flow as t
from test_flow import Base, sh


class FlexBase(Base):
    """A test project with its own HOME, for tests about settings. Holds no tests of its own, so it can be shared."""

    def setUp(self):
        super().setUp()
        self.home = Path(self.t.name) / "home"
        self.home.mkdir()
        self.old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)

    def tearDown(self):
        if self.old is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old
        super().tearDown()

    def conf(self, where, **k):
        d = where / ".triplepstack"
        d.mkdir(exist_ok=True)
        (d / "settings.json").write_text(json.dumps(k))

    def start(self, *a):
        # Each start here begins new work on purpose, so it sets the unfinished one aside. The fixture has tests, so a
        # flow with a proof stage locks them unless the call names its own checks.
        checks = () if any(x == "--check" or x == "--no-tests" for x in a) else ("--check", "test")
        return self.flow("start", "--goal", "g", "--restart", *a, *checks)


class Flex(FlexBase):
    def test_modes_list_only_their_stages(self):
        for mode, n in (("full", 9), ("small", 3), ("debug", 3), ("plan", 3), ("review", 1)):
            r = self.start("--mode", mode)
            self.assertEqual(r.returncode, 0, r.stderr)
            files = [l.split(": ")[1].split(", then")[0] for l in r.stdout.splitlines() if l.startswith("- ")]
            self.assertEqual(len(files), n, r.stdout)
            [self.assertTrue(Path(f).is_file(), f) for f in files]

    def test_any_mix_in_flow_order(self):
        r = self.start("--stages", "pr, proof")
        self.assertEqual(self.get("brief.json")["stages"], ["proof", "pr"])
        self.assertIn("then stop", r.stdout)
        self.assertIn("unknown stage", self.start("--stages", "cook").stderr)
        self.assertIn("at least one", self.start("--stages", ",").stderr)

    def test_new_work_keeps_the_old(self):
        self.start()
        self.js("findings.json", {"reviews": [], "findings": []})
        self.start()
        self.assertFalse((self.r / ".flow/findings.json").exists())
        self.assertEqual(len(list((self.r / ".flow/old").glob("*/findings.json"))), 1)

    def test_pr_only_asks_for_chosen_stages(self):
        (self.r / "new.py").write_text("1\n")
        self.start("--stages", "pr", "--risk", "login")
        (self.r / ".flow/pr.md").write_text("ok")
        out = self.ok("pr")
        self.assertIn("proof, review, audit", out)
        self.assertIn("nobody reviewed", out)
        self.start("--stages", "proof,pr", "--check", f"test={t.TEST_CMD}")
        (self.r / ".flow/pr.md").write_text("ok")
        self.no("pr", "no recorded test run")
        self.change()
        self.runtests()
        self.broke()
        self.ok("pr")
        self.start("--stages", "review,fix,pr")
        (self.r / ".flow/pr.md").write_text("ok")
        self.no("pr", "run the review stage")
        self.record([{"severity": "soft", "file": "new.py", "line": 1, "claim": "c", "evidence": "e", "fix": "f"}])
        self.no("pr", "must be fixed")

    def test_plan_without_refine(self):
        self.start("--stages", "plan")
        self.js("plan.json", {"tasks": [{"id": "A", "files": ["a"], "check": "c", "pr": 1}]})
        self.ok("plan")
        self.start("--mode", "plan")
        self.js("plan.json", {"tasks": [{"id": "A", "files": ["a"], "check": "c", "pr": 1}]})
        self.no("plan", "checklist has no 'goal'")

    def test_settings_layers(self):
        self.conf(self.home, could_share=0.2, pr_words=50)
        self.conf(self.r, could_share=1)
        s = json.loads(self.flow("settings").stdout.split("\nread")[0].split("\nnot used")[0])
        self.assertEqual((s["could_share"], s["pr_words"], s["max_rounds"]), (1, 50, 2))
        self.assertIn("settings changed", self.flow("detect").stdout)

    def test_settings_change_the_gates(self):
        f = lambda *r: self.js(
            "findings.json",
            {
                "reviews": [{"mode": "review", "tree": x, "reviewer": "x"} for x in "abc"],
                "findings": [dict(id=f"F{i}", severity=s, status=st, note="n", claim="c") for i, (s, st) in enumerate(r)],
            },
        )
        self.brief()
        f(("soft", "skipped"), ("could", "skipped"))
        self.no("fix", "must be fixed")
        self.conf(self.r, must_fix=["blocker"], could_share=0, max_rounds=3)
        self.ok("fix")
        f(("soft", "open"))
        self.no("fix", "no decision")
        self.conf(self.r, break_tests="never")
        self.runtests()
        self.ok("proof")
        self.conf(self.r, break_tests="always")
        self.brief(size="small")
        self.no("proof", "not tested yet")
        (self.r / "b.py").write_text("x\n" * 20)
        self.conf(self.r, small_lines=10)
        self.no("proof", "not a small change")
        T = lambda i: {"id": str(i), "files": [str(i)], "check": "c", "pr": 1, "parallel": "p"}
        self.brief()
        self.js("plan.json", {"tasks": [T(1), T(2)]})
        self.conf(self.r, max_parallel=1)
        self.no("plan", "limit is 1")

    def test_bad_settings_are_explained(self):
        for k, text in (
            ({"could": 1}, "unknown setting"),
            ({"could_share": 2}, "0 to 1"),
            ({"could_share": "a"}, "should look like"),
            ({"max_rounds": True}, "should look like"),
            ({"must_fix": ["huge"]}, "does not know"),
            ({"review": ["bard"]}, "does not know"),
            ({"stops": ["plan"]}, "must keep 'pr'"),
            ({"host": "x"}, "github, gitlab, bitbucket or azure"),
            ({"break_tests": "x"}, "always, full or never"),
            ({"models": {"codex": 123}}, "non-empty model name string"),
            ({"versions": {"vue": "latest"}}, "version string"),
        ):
            self.conf(self.r, **k)
            r = self.flow("settings")
            self.assertEqual(r.returncode, 1)
            self.assertIn(text, r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        (self.r / ".triplepstack/settings.json").write_text("{")
        self.assertIn("not valid JSON", self.flow("settings").stderr)

    def test_share_rounding(self):
        self.brief()
        self.conf(self.r, could_share=0.6)
        f = lambda a, b: self.js(
            "findings.json",
            {
                "reviews": [{"mode": "review", "tree": "a", "reviewer": "x"}],
                "findings": [dict(id=str(i), severity="could", status="fixed" if i < a else "skipped", note="n", claim="c") for i in range(b)],
            },
        )
        f(3, 5)
        self.ok("fix")
        f(2, 5)
        self.no("fix", "at least 3")
        f(6, 10)
        self.ok("fix")
        f(5, 10)
        self.no("fix", "at least 6")
        f(9, 15)
        self.ok("fix")
        self.conf(self.r, could_share=0.28)
        f(7, 25)
        self.ok("fix")
        f(6, 25)
        self.no("fix", "at least 7")

    def test_flavors_switch(self):
        d = self.home / ".triplepstack/flavors"
        d.mkdir(parents=True)
        (d / "nuxt.md").write_text("---\nmatch:\n  - nuxt.config.ts\n---\nmine\n")
        (d / "go.md").write_text("---\nmatch:\n  - go.mod\n---\n")
        self.assertIn("none known", self.flow("detect").stdout)
        (self.r / "nuxt.config.ts").write_text("")
        self.assertIn(str(d / "nuxt.md"), self.flow("detect").stdout)
        p = self.r / ".triplepstack/flavors"
        p.mkdir(parents=True)
        (p / "nuxt.md").write_text("---\nmatch:\n  - nuxt.config.ts\n---\nteam\n")
        out = self.flow("detect").stdout
        self.assertIn(os.path.realpath(p / "nuxt.md"), out.replace(str(self.r), os.path.realpath(self.r)))
        self.assertNotIn(str(d / "nuxt.md"), out)
        self.conf(self.r, stacks=["go"], host="gitlab")
        out = self.flow("detect").stdout
        self.assertIn("go.md", out)
        self.assertNotIn("nuxt.md", out)
        self.assertIn("gitlab.md", out)
        self.conf(self.r, stacks=["cobol-on-cogs"])
        self.assertIn("no stack flavor named", self.flow("detect").stderr)

    def test_base_choice(self):
        self.start()
        self.assertEqual(self.get("brief.json")["base"], "main")
        sh("git branch develop", self.r)
        self.conf(self.r, base="develop")
        self.start()
        self.assertEqual(self.get("brief.json")["base"], "develop")
        self.assertNotEqual(self.start("--base", "nope").returncode, 0)


class FlexReview(t.Review):
    test_all_reviewers = test_bad_replies_are_not_clean = test_no_change_and_missing = None
    test_prose_with_extra_braces_parses = test_record_review_and_mark_enforce_code_change_and_rereview = None
    test_prompt_excludes_lockfile_noise_and_includes_rejected_context = test_record_review_rejects_invalid_line_and_empty_file = None

    def test_review_alone_and_model(self):
        (self.r / "new.py").write_text("1\n")
        (self.r / ".triplepstack").mkdir(exist_ok=True)
        (self.r / ".triplepstack/settings.json").write_text('{"models":{"codex":"m-1"}}')
        self.assertEqual(self.flow("start", "--goal", "check it", "--mode", "review").returncode, 0)
        for n, has in (("codex", True), ("claude", False)):
            r = self.flow("review", n, env=self.fake(n))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual("m-1" in json.loads(Path(self.seen).read_text())["argv"], has)


if __name__ == "__main__":
    s = unittest.TestSuite()
    l = unittest.TestLoader()
    for c in (Flex, FlexReview):
        s.addTests(l.loadTestsFromTestCase(c))
    sys.exit(not unittest.TextTestRunner(verbosity=1).run(s).wasSuccessful())
