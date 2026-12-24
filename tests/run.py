#!/usr/bin/env python3
"""Runs every test file in parallel. They share helpers, so each one runs in its own subprocess; a large file is split
by test class, so its slow classes run side by side too."""

import ast
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPLIT_OVER = 40_000  # bytes: files larger than this run one process per test class


def test_classes(path):
    """Classes in the file that unittest would run: TestCase subclasses (directly or through another class here) with
    a test method of their own or inherited from one here. A class with none is left out: Python 3.12+ fails a run
    that finds no tests."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    nodes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    bases = {node.name: [getattr(b, "attr", getattr(b, "id", "")) for b in node.bases] for node in nodes}
    own = {node.name: any(isinstance(item, ast.FunctionDef) and item.name.startswith("test") for item in node.body) for node in nodes}
    cases, tested = set(), {name for name, has in own.items() if has}
    changed = True
    while changed:
        changed = False
        for name, parents in bases.items():
            if name not in cases and any(p == "TestCase" or p in cases for p in parents):
                cases.add(name)
                changed = True
            if name not in tested and any(p in tested for p in parents):
                tested.add(name)
                changed = True
    return [name for name in bases if name in cases and name in tested]


def jobs():
    for path in sorted(HERE.glob("test_*.py")):
        classes = test_classes(path) if path.stat().st_size > SPLIT_OVER else []
        if len(classes) > 1:
            for name in classes:
                yield f"{path.name}::{name}", [sys.executable, "-B", "-m", "unittest", f"{path.stem}.{name}"]
        else:
            yield path.name, [sys.executable, "-B", str(path)]


def run_one(job):
    label, cmd = job
    done = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    return label, done.returncode, done.stdout, done.stderr


def main():
    work = list(jobs())
    workers = min(len(work), max(1, os.cpu_count() or 4))
    failed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_one, work))
    for label, code, out, err in results:
        print(f"== {label}", flush=True)
        if out:
            print(out, end="" if out.endswith("\n") else "\n", flush=True)
        if err:
            print(err, end="" if err.endswith("\n") else "\n", file=sys.stderr, flush=True)
        if code:
            failed.append(label)
        elif "ResourceWarning" in err:  # unittest shows these; a leaked file, pipe or process fails the run
            failed.append(f"{label} (ResourceWarning)")
    print("FAILED: " + ", ".join(failed) if failed else "all tests pass")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
