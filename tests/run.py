#!/usr/bin/env python3
"""Runs every test file. They share helpers, so each one runs on its own."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
failed = []
for path in sorted(HERE.glob("test_*.py")):
    print(f"== {path.name}", flush=True)
    if subprocess.run([sys.executable, "-B", str(path)], cwd=HERE).returncode:
        failed.append(path.name)
print("FAILED: " + ", ".join(failed) if failed else "all tests pass")
sys.exit(bool(failed))
