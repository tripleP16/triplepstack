#!/usr/bin/env python3
"""Runs every test file in parallel. They share helpers, so each one runs in its own subprocess."""
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_one(path):
    done = subprocess.run([sys.executable, "-B", str(path)], cwd=HERE, capture_output=True, text=True)
    return path.name, done.returncode, done.stdout, done.stderr


def main():
    files = sorted(HERE.glob("test_*.py"))
    workers = min(len(files), max(1, os.cpu_count() or 4))
    failed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_one, files))
    for name, code, out, err in results:
        print(f"== {name}", flush=True)
        if out:
            print(out, end="" if out.endswith("\n") else "\n", flush=True)
        if err:
            print(err, end="" if err.endswith("\n") else "\n", file=sys.stderr, flush=True)
        if code:
            failed.append(name)
    print("FAILED: " + ", ".join(failed) if failed else "all tests pass")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
