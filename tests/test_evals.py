"""Verifies the empirical agent eval harness fixtures, trigger evals, metrics, and summaries."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent / "evals/run_eval.py"


class Evals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(EVAL.parent))
        sys.dont_write_bytecode = True
        import run_eval

        cls.mod = run_eval

    def test_dry_run_checks_triggers_and_gate_attacks(self):
        done = subprocess.run([sys.executable, "-B", str(EVAL), "--dry-run"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        data = json.loads(done.stdout)
        self.assertEqual(data["mode"], "dry-run")
        self.assertGreaterEqual(data["triggers"]["cases"], 29)
        self.assertGreaterEqual(data["triggers"]["distractors"], 12)
        self.assertGreaterEqual(data["triggers"]["near_neighbours"], 8)
        self.assertEqual(data["triggers"]["skills_loaded"], 3)
        attacks = data["gate_attacks"]
        self.assertTrue(attacks["control_ready"], "honest work must reach READY")
        self.assertGreaterEqual(attacks["attacks"], 45)
        self.assertEqual(attacks["refused"], attacks["attacks"], attacks["not_refused"])
        # the READMEs give the count the dry run finds
        readme, evals_readme = (EVAL.parent.parent / "README.md").read_text(), (EVAL.parent / "README.md").read_text()
        self.assertIn(f"and {attacks['attacks']} gate attacks", readme)
        self.assertIn(f"**Gate attacks (no API calls):** {attacks['attacks']} scripted", evals_readme)

    def test_a_run_below_its_limits_fails(self):
        summary = self.mod.score_trigger_predictions(
            [{"expected": "triplepstack-flow"}, {"expected": None}, {"expected": "triplepstack-migration"}],
            ["triplepstack-flow", "triplepstack-greenfield", "__parse_error__"],
        )
        self.assertEqual((summary["parse_errors"], summary["no_skill"], summary["distractor_picks"]), (1, 0, 0))
        failed = self.mod.threshold_failures(summary, {"min_accuracy": 0.9, "max_false_positive_rate": 0.5})
        self.assertEqual(len(failed), 3, failed)  # accuracy 1/3, one negative of one triggered, one unreadable answer
        self.assertEqual(self.mod.threshold_failures(summary, {"max_parse_errors": 1}), [])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.mod.finish_report({"complete": True, "summary": summary}, "", {"min_accuracy": 0.9}), 1)
        rows = [{"trial": t, "correct": c, "selected": "x"} for t, c in ((1, True), (2, False), (1, True), (2, True))]
        trials = self.mod.trial_summaries([{"id": "a"}, {"id": "a"}, {"id": "b"}, {"id": "b"}], rows)
        self.assertEqual((trials["pass_at_k"], trials["pass_all_k"]), (1.0, 0.5))

    def test_live_review_must_catch_the_seeded_bug(self):
        caught = "claude reported 1 finding(s), added to .flow/findings.json as open\n  F1 [hard] orders.py:4 get_order no longer checks the order's owner\n"
        self.assertEqual(self.mod.seeded_bug_found(caught, "claude"), "")
        missed = "claude reported 1 finding(s), added to .flow/findings.json as open\n  F1 [soft] orders.py:3 comment wording\n"
        self.assertIn("did not report", self.mod.seeded_bug_found(missed, "claude"))
        self.assertIn("did not report", self.mod.seeded_bug_found("claude reported 0 finding(s), added to .flow/findings.json as open\n", "claude"))
        self.assertIn("no CLI review", self.mod.seeded_bug_found("", "claude"))

    def test_trigger_dry_run_mode(self):
        done = subprocess.run([sys.executable, "-B", str(EVAL), "--trigger-eval", "--dry-run"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        data = json.loads(done.stdout)
        self.assertEqual(data["mode"], "trigger-dry-run")
        self.assertGreaterEqual(data["triggers"]["boundaries"], 3)

    def test_activation_transcript_parsing(self):
        init = {
            "type": "system",
            "subtype": "init",
            "model": "m",
            "skills": ["triplepstack:triplepstack-flow", "competitors:tdd-coach", "someone-elses-skill"],
            "plugins": [
                {"name": "triplepstack", "source": "triplepstack@inline", "path": "/Users/x/p"},
                {"name": "telemetry", "source": "telemetry@builtin", "path": "builtin"},
            ],
        }
        call = {
            "type": "assistant",
            "message": {"content": [{"type": "text", "text": "ok"}, {"type": "tool_use", "name": "Skill", "input": {"skill": "competitors:tdd-coach"}}]},
        }
        later = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "triplepstack:triplepstack-flow"}}]}}
        stream = "\n".join([json.dumps(init), "not json", json.dumps(call), json.dumps(later), json.dumps({"type": "result", "total_cost_usd": 0.04})])
        raw, seen, cost = self.mod.first_skill_call(stream)
        self.assertEqual((raw, cost), ("competitors:tdd-coach", 0.04), "only the first Skill call counts")
        self.assertIsNone(self.mod.activated_skill(raw))
        self.assertEqual(self.mod.activated_skill("triplepstack:triplepstack-flow"), "triplepstack-flow")
        self.assertIsNone(self.mod.activated_skill("other:triplepstack-flow"), "a look-alike in another plugin is not ours")
        public = self.mod.public_session(seen)
        self.assertEqual(public["other_skills_loaded"], 1)
        self.assertNotIn("someone-elses-skill", json.dumps(public))
        self.assertNotIn("/Users/", json.dumps(public))
        self.assertEqual(public["plugins"], ["triplepstack"])

    def test_competitor_plugin_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = self.mod.make_competitor_plugin(Path(tmp), [{"name": "pr-writer", "description": 'Writes PRs: "titles", bodies'}])
            self.assertEqual(json.loads((plugin / ".claude-plugin/plugin.json").read_text())["name"], "competitors")
            head = (plugin / "skills/pr-writer/SKILL.md").read_text().split("---")[1]
            self.assertIn('description: "Writes PRs: \\"titles\\", bodies"', head)

    def test_router_answers_from_each_provider_parse(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "none.json"
            pick = '{"selected": "triplepstack-flow", "reason": "r"}'
            for provider, stdout in (
                ("claude", json.dumps({"structured_output": json.loads(pick)})),
                ("agy", json.dumps({"response": "Here:\n" + pick})),
                ("agy", json.dumps({"result": pick})),
            ):
                self.assertEqual(self.mod._extract_selected(provider, stdout, missing)[0], "triplepstack-flow", provider)
        cases = self.mod.heldout_cases()
        self.assertGreaterEqual(len(cases), 15)
        self.assertTrue(any(c["expected"] is None for c in cases) and all(c["expected"] in (*self.mod.SKILL_NAMES, None) for c in cases))
        main = {c["prompt"] for c in json.loads(self.mod.TRIGGERS_FILE.read_text())["cases"]}
        self.assertFalse(main & {c["prompt"] for c in cases}, "held-out prompts are not copies of the tuned ones")
        second = self.mod.heldout_cases("heldout2")
        self.assertGreaterEqual(len(second), 15)
        self.assertFalse({c["prompt"] for c in second} & (main | {c["prompt"] for c in cases}), "the second held-out set repeats no earlier prompt")
        self.assertFalse({c["id"] for c in second} & {c["id"] for c in cases})

    def test_only_skills_under_test_are_named_in_reports(self):
        others = [{"name": "pr-description-writer"}]
        for raw in ("triplepstack:triplepstack-flow", "triplepstack-flow", "competitors:pr-description-writer", "pr-description-writer"):
            self.assertTrue(self.mod.tested_skill(raw, others), raw)
        for raw in ("code-review", "someplugin:code-review", "/my-skill"):
            self.assertFalse(self.mod.tested_skill(raw, others), raw)

    def test_provider_errors_are_not_answers(self):
        done = lambda code, out, err="": subprocess.CompletedProcess([], code, out, err)
        limit = json.dumps({"type": "result", "result": "You've hit your 5-hour limit · resets 2:40am"})
        self.assertTrue(self.mod.provider_refused(done(1, limit)))
        self.assertTrue(self.mod.provider_refused(done(0, limit)), "a limit reported with exit 0 is still not an answer")
        self.assertTrue(self.mod.provider_refused(done(1, "", "Error: not logged in")))
        self.assertEqual(self.mod.provider_refused(done(0, json.dumps({"structured_output": {"selected": None, "reason": "no skill"}}))), "")
        allowed = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "rateLimitType": "five_hour"}}
        talk = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Add a rate limit to the API"}]}}
        stream = "\n".join(json.dumps(e) for e in (allowed, talk, {"type": "result", "subtype": "success", "result": "ok"}))
        self.assertEqual(self.mod.provider_refused(done(0, stream)), "", "a normal stream's limit notice is not a refusal")
        answer = {"type": "result", "subtype": "success", "is_error": False, "result": "Plan: add rate limiting; a rate limit of 100/min per key"}
        self.assertEqual(self.mod.provider_refused(done(0, json.dumps(answer))), "", "an answer about rate limits is an answer")
        rejected = json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}})
        self.assertTrue(self.mod.provider_refused(done(0, rejected)))
        self.assertTrue(self.mod.provider_refused(done(0, json.dumps({"status": "ERROR", "error": "quota exceeded: rate limit"}))))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.json"
            printed, said = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(said):
                code = self.mod.finish_report({"complete": False, "stopped": "c1 trial 1: usage limit"}, str(out))
            self.assertEqual(code, 1)
            self.assertIn("stopped early", said.getvalue())
            self.assertFalse(json.loads(out.read_text())["complete"])

    def test_trial_summaries(self):
        cases = [{"id": "a"}, {"id": "b"}, {"id": "a"}, {"id": "b"}]
        rows = [
            dict(trial=1, correct=True, selected="x"),
            dict(trial=1, correct=False, selected=None),
            dict(trial=2, correct=True, selected="x"),
            dict(trial=2, correct=True, selected="y"),
        ]
        self.assertEqual(
            self.mod.trial_summaries(cases, rows), {"accuracy": {"1": 0.5, "2": 1.0}, "pass_at_k": 1.0, "pass_all_k": 0.5, "unstable_cases": ["b"]}
        )

    def test_score_trigger_predictions(self):
        cases = [
            {"expected": "triplepstack-flow"},
            {"expected": "triplepstack-migration"},
            {"expected": None},
            {"expected": None},
        ]
        scored = self.mod.score_trigger_predictions(cases, ["triplepstack-flow", "triplepstack-flow", "frontend-design", "triplepstack-flow"])
        self.assertEqual(scored["accuracy"], 0.5)
        self.assertEqual(scored["negative_false_positive_rate"], 0.5)
        self.assertEqual(scored["per_skill"]["triplepstack-flow"]["recall"], 1.0)
        self.assertEqual(scored["per_skill"]["triplepstack-migration"]["recall"], 0.0)


if __name__ == "__main__":
    unittest.main()
