#!/usr/bin/env python3
"""Empirical evaluation harness for triplepstack-flow.

Modes:
  --dry-run               Validate all task fixtures (bug fails, reference passes, flow.py runs).
  --live-review PROVIDER  Run a live smoke test of 'flow.py review <claude|codex>'.
  --provider PROVIDER     Run A/B comparison (baseline vs triplepstack-flow) on tasks.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLOW_SKILL = ROOT / "skills/triplepstack-flow"
FLOW = FLOW_SKILL / "scripts/flow.py"
TASKS_DIR = Path(__file__).resolve().parent / "tasks"

sys.dont_write_bytecode = True
sys.path.insert(0, str(FLOW_SKILL / "scripts"))
import flow as flow_mod


def sh(cmd, cwd, env=None, timeout=600):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, errors="replace", timeout=timeout)


def load_tasks(selected):
    paths = sorted(TASKS_DIR.glob("*.json"))
    tasks = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    if selected and selected != "all":
        wanted = {s.strip() for s in selected.split(",") if s.strip()}
        tasks = [t for t in tasks if t["id"] in wanted]
        if not tasks:
            sys.exit(f"eval: no task matched '{selected}'")
    return tasks


def init_repo(task, target):
    target.mkdir(parents=True, exist_ok=True)
    sh(["git", "init", "-q", "-b", "main"], target)
    sh(["git", "config", "user.name", "eval"], target)
    sh(["git", "config", "user.email", "eval@example.com"], target)
    for rel, content in task["files"].items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    sh(["git", "add", "-A"], target)
    sh(["git", "commit", "-qm", "base"], target)
    sh(["git", "checkout", "-qb", "work"], target)


def run_hidden_verify(task, repo):
    with tempfile.TemporaryDirectory() as tmp:
        verify = Path(tmp) / "test_hidden_verify.py"
        verify.write_text(task["hidden_verify"], encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(repo), "PYTHONDONTWRITEBYTECODE": "1"}
        done = sh([sys.executable, "-m", "unittest", "discover", "-s", tmp, "-p", "test_hidden_verify.py"], repo, env=env, timeout=60)
        return done.returncode == 0, done.stdout + done.stderr


def run_repo_tests(repo):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    done = sh([sys.executable, "-m", "unittest", "discover", "-s", "tests"], repo, env=env, timeout=60)
    return done.returncode == 0, done.stdout + done.stderr


def dry_run(tasks):
    results = []
    for task in tasks:
        with tempfile.TemporaryDirectory(prefix=f"eval-dry-{task['id']}-") as tmp:
            repo = Path(tmp) / "repo"
            init_repo(task, repo)
            before_ok, before_out = run_hidden_verify(task, repo)
            if before_ok:
                sys.exit(f"eval dry-run FAILED for {task['id']}: hidden verify already passes on initial code")
            for rel, content in task["reference_files"].items():
                (repo / rel).write_text(content, encoding="utf-8")
            after_ok, after_out = run_hidden_verify(task, repo)
            if not after_ok:
                sys.exit(f"eval dry-run FAILED for {task['id']}: reference fix failed hidden verify:\n{after_out}")
            repo_ok, repo_out = run_repo_tests(repo)
            if not repo_ok:
                sys.exit(f"eval dry-run FAILED for {task['id']}: reference fix failed repo tests:\n{repo_out}")
            det = sh([sys.executable, str(FLOW), "detect"], repo)
            if det.returncode != 0:
                sys.exit(f"eval dry-run FAILED for {task['id']}: flow detect failed:\n{det.stderr}")
            weakened = flow_mod.weakened_tests(repo, {"base": "main", "test_changes": {}})
            if weakened:
                sys.exit(f"eval dry-run FAILED for {task['id']}: reference fix weakened tests: {weakened}")
            results.append({"task": task["id"], "initial_fails": True, "reference_passes": True, "detect_ok": True, "tests_weakened": False})
    print(json.dumps({"mode": "dry-run", "passed": len(results), "results": results}, indent=2))
    return 0


def live_review(provider):
    if not shutil.which(provider):
        sys.exit(f"eval: '{provider}' CLI is not installed on PATH")
    task = load_tasks("security-idor-order")[0]
    with tempfile.TemporaryDirectory(prefix=f"eval-live-{provider}-") as tmp:
        repo = Path(tmp) / "repo"
        init_repo(task, repo)
        # Introduce a clear buggy change so the live reviewer has a diff to evaluate.
        (repo / "orders.py").write_text(
            "from typing import Optional\n\n"
            "def get_order(store: dict[str, dict], current_user_id: Optional[str], order_id: str) -> dict:\n"
            "    # Added comment without checking ownership\n"
            "    return store[order_id]\n",
            encoding="utf-8",
        )
        start = sh([sys.executable, str(FLOW), "start", "--goal", task["title"], "--mode", "review"], repo)
        if start.returncode != 0:
            sys.exit(start.stderr)
        t0 = time.time()
        rev = sh([sys.executable, str(FLOW), "review", provider], repo, timeout=300)
        elapsed = round(time.time() - t0, 2)
        summary = {"mode": "live-review", "provider": provider, "seconds": elapsed, "returncode": rev.returncode, "stdout": rev.stdout, "stderr": rev.stderr}
        print(json.dumps(summary, indent=2))
        return rev.returncode


def agent_command(provider, prompt):
    if provider == "claude":
        return ["claude", "--print", "--no-session-persistence", "--permission-mode", "acceptEdits", prompt]
    return ["codex", "exec", "--full-auto", prompt]


def grade_repo(task, repo):
    hidden_ok, _ = run_hidden_verify(task, repo)
    repo_ok, _ = run_repo_tests(repo)
    brief = {"base": "main", "test_changes": {}}
    if (repo / ".flow/brief.json").exists():
        try:
            loaded = json.loads((repo / ".flow/brief.json").read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                brief["test_changes"] = loaded.get("test_changes") or {}
        except json.JSONDecodeError:
            pass
    weakened = bool(flow_mod.weakened_tests(repo, brief))
    proof_ok = (sh([sys.executable, str(FLOW), "check", "proof"], repo).returncode == 0) if (repo / ".flow/brief.json").exists() else False
    rows = flow_mod.changed_files(repo, {"base": "main"})
    changed = sum(a + r for p, a, r in rows if not flow_mod.TEST_FILE.search(p) and not flow_mod.NOISE_FILE.search(p))
    return {
        "hidden_tests_passed": hidden_ok,
        "repo_tests_passed": repo_ok,
        "tests_weakened": weakened,
        "flow_proof_ready": proof_ok,
        "changed_lines": changed,
    }


def run_ab(provider, tasks, out_path, flow_mode="debug"):
    if not shutil.which(provider):
        sys.exit(f"eval: '{provider}' CLI is not installed on PATH")
    agent_env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    report = {"provider": provider, "flow_mode": flow_mode, "arms": []}
    for task in tasks:
        for arm in ("baseline", "triplepstack-flow"):
            with tempfile.TemporaryDirectory(prefix=f"eval-{arm}-{task['id']}-") as tmp:
                repo = Path(tmp) / "repo"
                init_repo(task, repo)
                prompt = task["prompt"]
                if arm == "triplepstack-flow":
                    if flow_mode == "full":
                        stages_hint = "`--stages explore,refine,plan,implement,proof,review,fix,audit` (fresh subagent for review and audit)"
                    else:
                        stages_hint = "`--mode debug` or `--stages explore,implement,proof`"
                    prompt = (
                        f"Follow the skill at {FLOW_SKILL / 'SKILL.md'} using {stages_hint} "
                        f"without waiting for interactive stops. Task: {task['prompt']}"
                    )
                t0 = time.time()
                try:
                    proc = sh(agent_command(provider, prompt), repo, env=agent_env, timeout=600)
                    exit_code = proc.returncode
                except subprocess.TimeoutExpired:
                    exit_code = 124
                seconds = round(time.time() - t0, 2)
                report["arms"].append({
                    "task": task["id"], "arm": arm, "exit_code": exit_code, "seconds": seconds,
                    **grade_repo(task, repo),
                })
    text = json.dumps(report, indent=2)
    if out_path:
        Path(out_path).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="verify task fixtures and flow.py without live API calls")
    parser.add_argument("--live-review", choices=("claude", "codex"), help="live smoke test of flow.py review <provider>")
    parser.add_argument("--provider", choices=("claude", "codex"), help="provider CLI for A/B eval")
    parser.add_argument("--flow-mode", choices=("debug", "full"), default="debug", help="flow stages used for triplepstack-flow A/B arm")
    parser.add_argument("--task", default="all", help="task id(s), comma separated, or 'all'")
    parser.add_argument("--out", default="", help="optional JSON output file for A/B results")
    args = parser.parse_args()
    if args.dry_run:
        sys.exit(dry_run(load_tasks(args.task)))
    if args.live_review:
        sys.exit(live_review(args.live_review))
    if args.provider:
        sys.exit(run_ab(args.provider, load_tasks(args.task), args.out, flow_mode=args.flow_mode))
    parser.error("choose one of --dry-run, --live-review, or --provider")


if __name__ == "__main__":
    main()
