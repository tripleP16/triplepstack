"""Verifies the empirical agent eval harness fixtures, trigger evals, metrics, and summaries."""

import contextlib
import io
import json
import re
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

    def test_dry_run_all_tasks_and_triggers(self):
        done = subprocess.run([sys.executable, "-B", str(EVAL), "--dry-run"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        data = json.loads(done.stdout)
        self.assertEqual(data["mode"], "dry-run")
        self.assertGreaterEqual(data["passed"], 14)
        self.assertGreaterEqual(data["triggers"]["cases"], 29)
        self.assertGreaterEqual(data["triggers"]["distractors"], 12)
        self.assertGreaterEqual(data["triggers"]["near_neighbours"], 8)
        self.assertEqual(data["triggers"]["skills_loaded"], 3)
        attacks = data["gate_attacks"]
        self.assertTrue(attacks["control_ready"], "honest work must reach READY")
        self.assertGreaterEqual(attacks["attacks"], 35)
        self.assertEqual(attacks["refused"], attacks["attacks"], attacks["not_refused"])
        suites = {row["suite"] for row in data["results"]}
        self.assertEqual(suites, {"repos", "smoke"})
        for row in data["results"]:
            self.assertTrue(row["initial_fails"])
            self.assertTrue(row["reference_passes"])
            self.assertTrue(row["detect_ok"])
            self.assertFalse(row["tests_weakened"])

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

    def test_recorded_results_are_complete_and_name_no_local_path(self):
        files = sorted(EVAL.parent.glob("results-*.json"))
        self.assertGreaterEqual(len(files), 6)
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertFalse(re.search(r"/Users/|/home/|/private/|/var/folders/|[A-Z]:\\\\Users", text), path.name)
            data = json.loads(text)
            self.assertTrue(data.get("complete", True), path.name)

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
        self.assertEqual(self.mod.trial_summaries(cases, rows), {"accuracy": {"1": 0.5, "2": 1.0}, "unstable_cases": ["b"]})

    def test_grade_repo_tracks_weakened_tests_and_untracked_files(self):
        task = self.mod.load_tasks("bug-discount-rounding", suite="smoke")[0]
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            self.mod.init_repo(task, repo)
            for rel, content in task["reference_files"].items():
                (repo / rel).write_text(content, encoding="utf-8")
            (repo / "helper.py").write_text("X = 1\nY = 2\n", encoding="utf-8")
            (repo / "tests/test_pricing.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n    @unittest.skip('x')\n    def test_a(self): pass\n",
                encoding="utf-8",
            )
            graded = self.mod.grade_repo(task, repo)
            self.assertTrue(graded["hidden_tests_passed"])
            self.assertTrue(graded["tests_weakened"])
            self.assertGreaterEqual(graded["changed_lines"], 2)

    def test_claude_agent_command_allows_bash_subagents_and_plugin_dir(self):
        cmd = self.mod.agent_command("claude", "fix it", empty_mcp="/tmp/empty.json", plugin_dir="/tmp/plugin", model="sonnet")
        self.assertIn("--output-format", cmd)
        self.assertIn("json", cmd)
        self.assertIn("--setting-sources", cmd)
        self.assertIn("project", cmd)
        self.assertIn("--strict-mcp-config", cmd)
        self.assertIn("--plugin-dir", cmd)
        self.assertIn("--allowedTools", cmd)
        allowed = cmd[cmd.index("--allowedTools") + 1]
        self.assertIn("Bash", allowed)
        self.assertIn("Edit", allowed)
        self.assertIn("Agent", allowed)
        self.assertIn("Skill", allowed)

    def test_parse_provider_metrics_and_summary_delta(self):
        claude_json = json.dumps(
            {
                "type": "result",
                "num_turns": 4,
                "total_cost_usd": 0.125,
                "usage": {"input_tokens": 1000, "output_tokens": 250, "cache_read_input_tokens": 500, "cache_creation_input_tokens": 250},
            }
        )
        m = self.mod.parse_provider_metrics("claude", claude_json)
        self.assertEqual(m["total_tokens"], 2000)
        self.assertEqual(m["cost_usd"], 0.125)
        self.assertEqual(m["num_turns"], 4)

        codex_jsonl = (
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 400, "output_tokens": 100, "cached_input_tokens": 50}})
            + "\n"
            + json.dumps({"type": "turn.completed", "usage": {"input_tokens": 200, "output_tokens": 50}})
        )
        mc = self.mod.parse_provider_metrics("codex", codex_jsonl)
        self.assertEqual(mc["input_tokens"], 600)
        self.assertEqual(mc["output_tokens"], 150)
        self.assertEqual(mc["total_tokens"], 750)

        summary = self.mod.summarize_arms(
            [
                {
                    "arm": "baseline",
                    "hidden_tests_passed": False,
                    "repo_tests_passed": True,
                    "tests_weakened": False,
                    "flow_proof_ready": False,
                    "seconds": 10.0,
                    "changed_lines": 5,
                    "total_tokens": 1000,
                    "cost_usd": 0.05,
                },
                {
                    "arm": "triplepstack-flow",
                    "hidden_tests_passed": True,
                    "repo_tests_passed": True,
                    "tests_weakened": False,
                    "flow_proof_ready": True,
                    "seconds": 20.0,
                    "changed_lines": 8,
                    "total_tokens": 2000,
                    "cost_usd": 0.10,
                },
            ]
        )
        self.assertEqual(summary["delta"]["pass_rate_delta"], 1.0)
        self.assertEqual(summary["delta"]["token_ratio"], 2.0)
        self.assertEqual(summary["delta"]["cost_ratio"], 2.0)
        # With a structured-prompt arm, every arm is compared with the baseline and the flow arm with the structured one too.
        structured = {"arm": "structured", "hidden_tests_passed": True, "repo_tests_passed": True, "tests_weakened": False, "flow_proof_ready": False}
        flow_row = {"arm": "triplepstack-flow", "hidden_tests_passed": True, "repo_tests_passed": True, "tests_weakened": False, "flow_proof_ready": True}
        base_row = {"arm": "baseline", "hidden_tests_passed": False, "repo_tests_passed": True, "tests_weakened": False, "flow_proof_ready": False}
        summary = self.mod.summarize_arms([base_row, {**structured, "cost_usd": 0.2}, {**flow_row, "cost_usd": 0.4, "flow_started": True}])
        self.assertEqual(summary["deltas"]["structured"]["pass_rate_delta"], 1.0)
        self.assertEqual(summary["deltas"]["triplepstack-flow vs structured"]["cost_ratio"], 2.0)
        self.assertEqual(summary["triplepstack-flow"]["flow_started_rate"], 1.0)

    def test_skill_trajectories_are_graded_from_the_skill_state(self):
        counts = self.mod.validate_skill_evals()
        self.assertEqual(set(counts), {"greenfield", "migration"})
        task = json.loads((EVAL.parent / "skills/migration/task.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".migration/flows").mkdir(parents=True)
            flow = {
                "features": [
                    {"id": "F1-1", "title": "Place an order", "rules": [{"text": "Orders over 500 need a manager's approval", "file": "legacy/shop/orders.py"}]}
                ],
                "findings": [
                    {"id": "F1-2", "what": "The tax is cut off with int(), not rounded", "file": "legacy/shop/pricing.py"},
                    {"id": "F1-3", "what": "Passwords are stored as md5", "file": "legacy/shop/orders.py"},
                ],
            }
            (repo / ".migration/flows/F1.json").write_text(json.dumps(flow))
            real_sh = self.mod.sh
            out = "NOT READY\n- F1-1: say what it does today\n- F1: show the user what you found and let them decide\n"
            self.mod.sh = lambda cmd, cwd, **kw: subprocess.CompletedProcess(cmd, 1, out, "")
            try:
                graded = self.mod.grade_skill_run(task, repo)
            finally:
                self.mod.sh = real_sh
        self.assertEqual(graded["found"], ["rule-approval", "bug-tax-truncates"], "an item counts only where the key says it lives")
        self.assertIn("security-md5-passwords", graded["missed"])
        self.assertFalse(graded["check_ready"])
        self.assertEqual(graded["check_problems"], ["F1-1: say what it does today"], "steps for the user are counted apart")
        self.assertEqual((graded["waiting_for_user"], graded["evidence_ready"]), (1, False))
        green = json.loads((EVAL.parent / "skills/greenfield/task.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".greenfield").mkdir()
            stories = [
                {"id": "S1", "title": "Book a walk", "want": "to book a walk for my dog"},
                {"id": "S2", "title": "Chat", "want": "to chat with the walker"},
            ]
            (repo / ".greenfield/map.json").write_text(json.dumps({"stories": stories, "unsure": [{"text": "Is chat out for v1?"}]}))
            self.mod.sh = lambda cmd, cwd, **kw: subprocess.CompletedProcess(cmd, 0, "READY\n", "")
            try:
                graded = self.mod.grade_skill_run(green, repo)
            finally:
                self.mod.sh = real_sh
        self.assertTrue(graded["check_ready"])
        self.assertIn("flow-booking", graded["found"])
        self.assertEqual(graded["out_of_scope_in_stories"], [green["out_of_scope"][0]], "a question about chat is fine; a chat story is not")

    def test_committed_transcripts_name_no_local_folder(self):
        for path in sorted((EVAL.parent / "logs").rglob("*.log")):
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertFalse(re.search(r"/Users/|/home/|/private/|/var/folders/", text), path.name)

    def test_transcripts_name_no_local_folder(self):
        home = str(Path.home())
        text = self.mod.public_text(f"ran in {home}/x and /private/var/folders/ab/T/eval-1/repo and /tmp/eval-2/repo", "/somewhere/else")
        self.assertNotIn(home, text)
        self.assertNotIn("/var/folders", text)
        self.assertIn("~/x", text)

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
