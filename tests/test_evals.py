"""Verifies the empirical agent eval harness fixtures, trigger evals, metrics, and summaries."""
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

    def test_dry_run_all_tasks_and_triggers(self):
        done = subprocess.run([sys.executable, "-B", str(EVAL), "--dry-run"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        data = json.loads(done.stdout)
        self.assertEqual(data["mode"], "dry-run")
        self.assertGreaterEqual(data["passed"], 14)
        self.assertGreaterEqual(data["triggers"]["cases"], 29)
        self.assertGreaterEqual(data["triggers"]["distractors"], 6)
        self.assertEqual(data["triggers"]["skills_loaded"], 3)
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
        claude_json = json.dumps({
            "type": "result",
            "num_turns": 4,
            "total_cost_usd": 0.125,
            "usage": {"input_tokens": 1000, "output_tokens": 250, "cache_read_input_tokens": 500, "cache_creation_input_tokens": 250},
        })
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

        summary = self.mod.summarize_arms([
            {"arm": "baseline", "hidden_tests_passed": False, "repo_tests_passed": True, "tests_weakened": False, "flow_proof_ready": False, "seconds": 10.0, "changed_lines": 5, "total_tokens": 1000, "cost_usd": 0.05},
            {"arm": "triplepstack-flow", "hidden_tests_passed": True, "repo_tests_passed": True, "tests_weakened": False, "flow_proof_ready": True, "seconds": 20.0, "changed_lines": 8, "total_tokens": 2000, "cost_usd": 0.10},
        ])
        self.assertEqual(summary["delta"]["pass_rate_delta"], 1.0)
        self.assertEqual(summary["delta"]["token_ratio"], 2.0)
        self.assertEqual(summary["delta"]["cost_ratio"], 2.0)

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
