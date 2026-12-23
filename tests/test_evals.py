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
        self.assertGreaterEqual(data["passed"], 3)
        for row in data["results"]:
            self.assertTrue(row["initial_fails"])
            self.assertTrue(row["reference_passes"])
            self.assertTrue(row["detect_ok"])


if __name__ == "__main__":
    unittest.main()
