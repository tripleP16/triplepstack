"""Verifies the empirical agent eval harness fixtures pass dry-run validation."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent / "evals/run_eval.py"


class Evals(unittest.TestCase):
    def test_dry_run_all_tasks(self):
        done = subprocess.run([sys.executable, "-B", str(EVAL), "--dry-run"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        data = json.loads(done.stdout)
        self.assertEqual(data["mode"], "dry-run")
        self.assertGreaterEqual(data["passed"], 8)
        for row in data["results"]:
            self.assertTrue(row["initial_fails"])
            self.assertTrue(row["reference_passes"])
            self.assertTrue(row["detect_ok"])
            self.assertFalse(row["tests_weakened"])

    def test_grade_repo_tracks_weakened_tests_and_untracked_files(self):
        import tempfile
        sys.path.insert(0, str(EVAL.parent))
        sys.dont_write_bytecode = True
        import run_eval

        task = run_eval.load_tasks("bug-discount-rounding")[0]
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            run_eval.init_repo(task, repo)
            for rel, content in task["reference_files"].items():
                (repo / rel).write_text(content, encoding="utf-8")
            (repo / "helper.py").write_text("X = 1\nY = 2\n", encoding="utf-8")
            (repo / "tests/test_pricing.py").write_text("import unittest\nclass T(unittest.TestCase):\n    @unittest.skip('x')\n    def test_a(self): pass\n", encoding="utf-8")
            graded = run_eval.grade_repo(task, repo)
            self.assertTrue(graded["hidden_tests_passed"])
            self.assertTrue(graded["tests_weakened"])
            self.assertGreaterEqual(graded["changed_lines"], 2)


if __name__ == "__main__":
    unittest.main()
