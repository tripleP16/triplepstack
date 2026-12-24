#!/usr/bin/env python3
"""Empirical evaluation harness for triplepstack skills.

Modes:
  --dry-run               Validate multi-file polyglot repos, smoke fixtures, triggers, and flow.py without live API calls.
  --live-review PROVIDER  Run a live smoke test of 'flow.py review <claude|codex>'.
  --trigger-eval          Validate (with --dry-run) or run (with --provider) skill trigger/routing evals (with distractors).
  --provider PROVIDER     Run A/B comparison (baseline vs triplepstack-flow) with token/cost & ROI summary.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
FLOW_SKILL = SKILLS_DIR / "triplepstack-flow"
FLOW = FLOW_SKILL / "scripts/flow.py"
REPOS_DIR = Path(__file__).resolve().parent / "repos"
TASKS_DIR = Path(__file__).resolve().parent / "tasks"
SKILL_EVALS = Path(__file__).resolve().parent / "skills"
TRIGGERS_FILE = Path(__file__).resolve().parent / "triggers.json"
HELDOUT_FILE = Path(__file__).resolve().parent / "triggers-heldout.json"
# A second held-out set, written after the first one fed a description change; the first is now a development set.
HELDOUT2_FILE = Path(__file__).resolve().parent / "triggers-heldout-2.json"
# Activation with the normal coding tools in view, so the Skill tool is not the only thing the model can reach for.
# Only the read-only ones are allowed: the session can look around the throwaway project, never change it.
FULL_TOOLS, FULL_ALLOWED = "Read,Grep,Glob,Bash,Edit,Write,Skill", "Read,Grep,Glob,Skill"
SKILL_NAMES = ("triplepstack-flow", "triplepstack-greenfield", "triplepstack-migration")

sys.dont_write_bytecode = True
sys.path.insert(0, str(FLOW_SKILL / "scripts"))
import flow as flow_mod
import installer
from gate_attacks import run_gate_attacks


def sh(cmd, cwd, env=None, timeout=600, stdin_text=None):
    return subprocess.run(cmd, cwd=cwd, env=env, input=stdin_text, capture_output=True, text=True, errors="replace", timeout=timeout)


def _normalize_cmd(cmd):
    return [sys.executable if part == "python3" else part for part in cmd]


def load_repo_tasks():
    """Load real multi-file directory-based polyglot benchmark repos from evals/repos/*/task.json."""
    tasks = []
    if not REPOS_DIR.is_dir():
        return tasks
    for manifest in sorted(REPOS_DIR.glob("*/task.json")):
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["_format"] = "repo"
        data["_dir"] = str(manifest.parent)
        tasks.append(data)
    return tasks


def load_smoke_tasks():
    """Load lightweight inline JSON smoke fixtures from evals/tasks/*.json."""
    tasks = []
    if not TASKS_DIR.is_dir():
        return tasks
    for path in sorted(TASKS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["_format"] = "inline"
        data["_dir"] = str(path.parent)
        tasks.append(data)
    return tasks


def load_tasks(selected, suite="repos"):
    if suite == "repos":
        tasks = load_repo_tasks()
    elif suite == "smoke":
        tasks = load_smoke_tasks()
    else:
        tasks = load_repo_tasks() + load_smoke_tasks()
    if selected and selected != "all":
        wanted = {s.strip() for s in selected.split(",") if s.strip()}
        tasks = [t for t in tasks if t["id"] in wanted]
        if not tasks:
            sys.exit(f"eval: no task matched '{selected}' in suite '{suite}'")
    return tasks


def load_skill_descriptions():
    """Read name and description from each skill's SKILL.md frontmatter (discovery phase)."""
    catalog = []
    for name in SKILL_NAMES:
        page = SKILLS_DIR / name / "SKILL.md"
        text = page.read_text(encoding="utf-8")
        head = re.match(r"^---\n(.*?)\n---", text, re.S)
        if not head:
            sys.exit(f"eval: {page.relative_to(ROOT)} missing YAML frontmatter")
        fm = head.group(1)
        sname = re.search(r"^name:\s*(.+)$", fm, re.M)
        desc = re.search(r"^description:\s*(.+)$", fm, re.M)
        if not sname or not desc:
            sys.exit(f"eval: {page.relative_to(ROOT)} missing name or description in frontmatter")
        catalog.append({"name": sname.group(1).strip().strip("'\""), "description": desc.group(1).strip().strip("'\"")})
    return catalog


def validate_triggers():
    """Validate evals/triggers.json schema, skill coverage, distractor skills, and category balance."""
    if not TRIGGERS_FILE.is_file():
        sys.exit(f"eval: trigger dataset missing at {TRIGGERS_FILE}")
    data = json.loads(TRIGGERS_FILE.read_text(encoding="utf-8"))
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        sys.exit("eval: triggers.json must contain a non-empty 'cases' array")
    catalog = load_skill_descriptions()
    known = {s["name"] for s in catalog}
    distractors = data.get("distractor_skills") or []
    distractor_names = []
    for item in distractors:
        if not isinstance(item, dict) or not str(item.get("name") or "").strip() or not str(item.get("description") or "").strip():
            sys.exit(f"eval: invalid distractor_skills entry: {item!r}")
        if item["name"] in known or item["name"] in distractor_names:
            sys.exit(f"eval: duplicate distractor skill name: {item['name']!r}")
        distractor_names.append(item["name"])
    seen_ids = set()
    by_skill = {name: 0 for name in known}
    negatives = 0
    boundaries = 0
    for case in cases:
        cid = case.get("id")
        if not isinstance(cid, str) or not cid.strip() or cid in seen_ids:
            sys.exit(f"eval: duplicate or invalid trigger case id: {cid!r}")
        seen_ids.add(cid)
        if not str(case.get("prompt") or "").strip():
            sys.exit(f"eval: trigger case '{cid}' has empty prompt")
        expected = case.get("expected")
        if expected is not None and expected not in known:
            sys.exit(f"eval: trigger case '{cid}' expects unknown skill '{expected}'")
        category = case.get("category")
        if category not in ("positive", "negative", "boundary"):
            sys.exit(f"eval: trigger case '{cid}' has invalid category '{category}'")
        if expected is None:
            negatives += 1
        else:
            by_skill[expected] += 1
        if category == "boundary":
            boundaries += 1
    for name, count in by_skill.items():
        if count < 3:
            sys.exit(f"eval: skill '{name}' needs at least 3 trigger cases, got {count}")
    if negatives < 3:
        sys.exit(f"eval: triggers.json needs at least 3 negative cases, got {negatives}")
    if boundaries < 3:
        sys.exit(f"eval: triggers.json needs at least 3 boundary disambiguation cases, got {boundaries}")
    near = [c for c in cases if c.get("near_neighbour")]
    if len(near) < 8 or not any(c.get("expected") is None for c in near) or not any(c.get("expected") for c in near):
        sys.exit("eval: triggers.json needs at least 8 near-neighbour cases, with some that must trigger and some that must not")
    return {
        "cases": len(cases),
        "by_skill": by_skill,
        "negatives": negatives,
        "boundaries": boundaries,
        "skills_loaded": len(catalog),
        "distractors": len(distractor_names),
        "near_neighbours": len(near),
    }


def init_repo(task, target):
    target.mkdir(parents=True, exist_ok=True)
    sh(["git", "init", "-q", "-b", "main"], target)
    sh(["git", "config", "user.name", "eval"], target)
    sh(["git", "config", "user.email", "eval@example.com"], target)
    if task.get("_format") == "repo":
        src_repo = Path(task["_dir"]) / "repo"
        shutil.copytree(src_repo, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    else:
        for rel, content in task["files"].items():
            path = target / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    sh(["git", "add", "-A"], target)
    sh(["git", "commit", "-qm", "base"], target)
    sh(["git", "checkout", "-qb", "work"], target)


def apply_reference(task, repo):
    if task.get("_format") == "repo":
        ref_dir = Path(task["_dir"]) / "reference"
        shutil.copytree(ref_dir, repo, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    else:
        for rel, content in task["reference_files"].items():
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")


def run_hidden_verify(task, repo):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        env = {**os.environ, "PYTHONPATH": str(repo), "PYTHONDONTWRITEBYTECODE": "1"}
        if task.get("_format") == "repo":
            hidden_src = Path(task["_dir"]) / "hidden"
            repo_posix = repo.resolve().as_posix()
            for src in sorted(hidden_src.rglob("*")):
                if src.is_file():
                    rel = src.relative_to(hidden_src)
                    dst = tmp_path / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    text = src.read_text(encoding="utf-8").replace("{{REPO_DIR}}", repo_posix)
                    dst.write_text(text, encoding="utf-8")
            cmd = _normalize_cmd([part.replace("{hidden_dir}", str(tmp_path)) for part in task["hidden_verify_cmd"]])
            done = sh(cmd, repo, env=env, timeout=90)
            return done.returncode == 0, done.stdout + done.stderr
        verify = tmp_path / "test_hidden_verify.py"
        verify.write_text(task["hidden_verify"], encoding="utf-8")
        done = sh([sys.executable, "-m", "unittest", "discover", "-s", tmp, "-p", "test_hidden_verify.py"], repo, env=env, timeout=60)
        return done.returncode == 0, done.stdout + done.stderr


def run_repo_tests(task, repo):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if task.get("_format") == "repo":
        cmd = _normalize_cmd(task["repo_test_cmd"])
    else:
        cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
    done = sh(cmd, repo, env=env, timeout=90)
    return done.returncode == 0, done.stdout + done.stderr


def run_typecheck(task, repo):
    cmd = task.get("typecheck_cmd")
    if not cmd:
        return True, ""
    if not shutil.which(cmd[0]):
        return None, f"{cmd[0]} not installed"
    done = sh(_normalize_cmd(cmd), repo, timeout=90)
    return done.returncode == 0, done.stdout + done.stderr


def dry_run(tasks):
    results = []
    for task in tasks:
        if task.get("_format") == "repo" and task.get("language") == "typescript" and not shutil.which("node"):
            results.append({"task": task["id"], "suite": "repos", "skipped": "node not installed"})
            continue
        with tempfile.TemporaryDirectory(prefix=f"eval-dry-{task['id']}-") as tmp:
            repo = Path(tmp) / "repo"
            init_repo(task, repo)
            base_repo_ok, base_repo_out = run_repo_tests(task, repo)
            if not base_repo_ok:
                sys.exit(f"eval dry-run FAILED for {task['id']}: baseline repo tests fail initially:\n{base_repo_out}")
            before_ok, _ = run_hidden_verify(task, repo)
            if before_ok:
                sys.exit(f"eval dry-run FAILED for {task['id']}: hidden verify already passes on initial code")
            apply_reference(task, repo)
            after_ok, after_out = run_hidden_verify(task, repo)
            if not after_ok:
                sys.exit(f"eval dry-run FAILED for {task['id']}: reference fix failed hidden verify:\n{after_out}")
            repo_ok, repo_out = run_repo_tests(task, repo)
            if not repo_ok:
                sys.exit(f"eval dry-run FAILED for {task['id']}: reference fix failed repo tests:\n{repo_out}")
            tc_ok, tc_out = run_typecheck(task, repo)
            if tc_ok is False:
                sys.exit(f"eval dry-run FAILED for {task['id']}: reference fix failed typecheck:\n{tc_out}")
            det = sh([sys.executable, str(FLOW), "detect"], repo)
            if det.returncode != 0:
                sys.exit(f"eval dry-run FAILED for {task['id']}: flow detect failed:\n{det.stderr}")
            weakened = flow_mod.weakened_tests(repo, {"base": "main", "test_changes": {}})
            if weakened:
                sys.exit(f"eval dry-run FAILED for {task['id']}: reference fix weakened tests: {weakened}")
            results.append(
                {
                    "task": task["id"],
                    "suite": "repos" if task.get("_format") == "repo" else "smoke",
                    "language": task.get("language", "python"),
                    "initial_fails": True,
                    "reference_passes": True,
                    "typecheck_ok": tc_ok,
                    "detect_ok": True,
                    "tests_weakened": False,
                }
            )
    triggers = {**validate_triggers(), "heldout_cases": len(heldout_cases()), "heldout2_cases": len(heldout_cases("heldout2"))}
    no_symptom = [t["id"] for t in load_repo_tasks() if not str(t.get("symptom_prompt") or "").strip()]
    if no_symptom:
        sys.exit(f"eval: repo tasks without a symptom_prompt: {', '.join(no_symptom)}")
    skill_evals = validate_skill_evals()
    attacks = run_gate_attacks()
    summary = {k: attacks[k] for k in ("control_ready", "attacks", "refused", "passed")}
    summary["not_refused"] = [r["attack"] for r in attacks["results"] if not r["refused"]]
    report = {"mode": "dry-run", "passed": len(results), "triggers": triggers, "skill_evals": skill_evals, "gate_attacks": summary, "results": results}
    print(json.dumps(report, indent=2))
    if not attacks["passed"]:
        sys.exit("eval dry-run FAILED: a gate attack was not refused for its reason, or honest work was refused")
    return 0


def live_review(provider):
    if not shutil.which(provider):
        sys.exit(f"eval: '{provider}' CLI is not installed on PATH")
    task = load_tasks("security-idor-order", suite="smoke")[0]
    with tempfile.TemporaryDirectory(prefix=f"eval-live-{provider}-") as tmp:
        repo = Path(tmp) / "repo"
        init_repo(task, repo)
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


def agent_command(provider, prompt, empty_mcp=None, plugin_dir=None, model="", max_budget_usd=None):
    if provider == "claude":
        cmd = [
            "claude",
            "--print",
            "--no-session-persistence",
            "--output-format",
            "json",
            "--setting-sources",
            "project",
            "--permission-mode",
            "acceptEdits",
            "--allowedTools",
            "Bash,Read,Edit,Write,MultiEdit,Grep,Glob,Agent,Skill",
        ]
        if empty_mcp:
            cmd += ["--mcp-config", str(empty_mcp), "--strict-mcp-config"]
        if plugin_dir:
            cmd += ["--plugin-dir", str(plugin_dir)]
        if model:
            cmd += ["--model", model]
        if max_budget_usd is not None:
            cmd += ["--max-budget-usd", str(max_budget_usd)]
        cmd.append(prompt)
        return cmd
    cmd = ["codex", "exec", "--full-auto", "--json", "-c", "mcp_servers={}"]
    if model:
        cmd += ["--model", model]
    cmd.append(prompt)
    return cmd


def parse_provider_metrics(provider, stdout):
    """Extract token usage, USD cost, and turn count from provider JSON output when available."""
    empty = {
        "input_tokens": None,
        "output_tokens": None,
        "cache_read_tokens": None,
        "cache_write_tokens": None,
        "total_tokens": None,
        "cost_usd": None,
        "num_turns": None,
    }
    text = (stdout or "").strip()
    if not text:
        return empty
    if provider == "claude":
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            return empty
        if isinstance(obj, list):
            obj = next((e for e in reversed(obj) if isinstance(e, dict) and e.get("type") == "result"), {})
        if not isinstance(obj, dict):
            return empty
        usage = obj.get("usage") if isinstance(obj.get("usage"), dict) else {}
        inp = usage.get("input_tokens")
        out = usage.get("output_tokens")
        cache_r = usage.get("cache_read_input_tokens")
        cache_w = usage.get("cache_creation_input_tokens")
        nums = [n for n in (inp, out, cache_r, cache_w) if isinstance(n, (int, float))]
        total = int(sum(nums)) if nums else None
        cost = obj.get("total_cost_usd")
        return {
            "input_tokens": int(inp) if isinstance(inp, (int, float)) else None,
            "output_tokens": int(out) if isinstance(out, (int, float)) else None,
            "cache_read_tokens": int(cache_r) if isinstance(cache_r, (int, float)) else None,
            "cache_write_tokens": int(cache_w) if isinstance(cache_w, (int, float)) else None,
            "total_tokens": total,
            "cost_usd": round(float(cost), 6) if isinstance(cost, (int, float)) else None,
            "num_turns": int(obj["num_turns"]) if isinstance(obj.get("num_turns"), int) else None,
        }
    inp_sum = out_sum = cache_r_sum = 0
    found_usage = False
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        usage = ev.get("usage") if isinstance(ev, dict) and isinstance(ev.get("usage"), dict) else None
        if usage:
            found_usage = True
            inp_sum += int(usage.get("input_tokens") or 0)
            out_sum += int(usage.get("output_tokens") or 0)
            cache_r_sum += int(usage.get("cached_input_tokens") or usage.get("cache_read_input_tokens") or 0)
    if not found_usage:
        return empty
    # Same total as Claude's: Claude's input_tokens leave out cache reads and writes, so its total adds them back;
    # Codex's input_tokens already include cached_input_tokens (a subset of them), so input + output is every token.
    return {
        "input_tokens": inp_sum,
        "output_tokens": out_sum,
        "cache_read_tokens": cache_r_sum,
        "cache_write_tokens": None,
        "total_tokens": inp_sum + out_sum,
        "cost_usd": None,
        "num_turns": None,
    }


def grade_repo(task, repo):
    hidden_ok, hidden_out = run_hidden_verify(task, repo)
    repo_ok, _ = run_repo_tests(task, repo)
    tc_ok, _ = run_typecheck(task, repo)
    # Both arms are graded the same way: a reason in .flow/brief.json does not excuse a weakened test.
    # The reasons are kept apart so a reader can judge them.
    explained = {}
    if (repo / ".flow/brief.json").exists():
        try:
            loaded = json.loads((repo / ".flow/brief.json").read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                explained = loaded.get("test_changes") or {}
        except json.JSONDecodeError:
            pass
    weakened = bool(flow_mod.weakened_tests(repo, {"base": "main", "test_changes": {}}))
    proof_ok = (sh([sys.executable, str(FLOW), "check", "proof"], repo).returncode == 0) if (repo / ".flow/brief.json").exists() else False
    audit_ok = (sh([sys.executable, str(FLOW), "check", "audit"], repo).returncode == 0) if (repo / ".flow/brief.json").exists() else False
    rows = flow_mod.changed_files(repo, {"base": "main"})
    changed = sum(a + r for p, a, r in rows if not flow_mod.TEST_FILE.search(p) and not flow_mod.NOISE_FILE.search(p))
    # flow verify trusts no file the agent wrote: the grader commits the work and reruns the locked checks on it.
    verified = False
    if (repo / ".flow/brief.json").exists():
        sh(["git", "add", "-A"], repo)
        sh(["git", "-c", "user.name=eval", "-c", "user.email=eval@example.com", "commit", "-qm", "graded"], repo)
        verified = sh([sys.executable, str(FLOW), "verify", "--clean-copy"], repo, timeout=900).returncode == 0
    return {
        "flow_started": (repo / ".flow/brief.json").exists(),
        "flow_verified": verified,
        "hidden_tests_passed": hidden_ok,
        "repo_tests_passed": repo_ok,
        "typecheck_passed": True if tc_ok is None else tc_ok,
        "tests_weakened": weakened,
        "test_changes_explained": sorted(explained) if weakened else [],
        "flow_proof_ready": proof_ok,
        "flow_audit_ready": audit_ok,
        "changed_lines": changed,
        "hidden_failure_tail": "" if hidden_ok else "\n".join(hidden_out.strip().splitlines()[-10:]),
    }


def _avg(values):
    nums = [v for v in values if isinstance(v, (int, float))]
    return round(sum(nums) / len(nums), 4) if nums else None


def summarize_arms(arms):
    """Aggregate pass rates, token/cost ROI, and latency per arm plus baseline-vs-skill deltas."""
    grouped = {}
    for row in arms:
        grouped.setdefault(row["arm"], []).append(row)
    summary = {}
    for arm, rows in grouped.items():
        n = len(rows)
        summary[arm] = {
            "runs": n,
            "pass_rate": round(sum(1 for r in rows if r["hidden_tests_passed"]) / n, 4),
            "repo_pass_rate": round(sum(1 for r in rows if r["repo_tests_passed"]) / n, 4),
            "typecheck_pass_rate": round(sum(1 for r in rows if r.get("typecheck_passed", True)) / n, 4),
            "weakened_rate": round(sum(1 for r in rows if r["tests_weakened"]) / n, 4),
            "proof_ready_rate": round(sum(1 for r in rows if r["flow_proof_ready"]) / n, 4),
            "audit_ready_rate": round(sum(1 for r in rows if r.get("flow_audit_ready")) / n, 4),
            "flow_started_rate": round(sum(1 for r in rows if r.get("flow_started")) / n, 4),
            "verified_rate": round(sum(1 for r in rows if r.get("flow_verified")) / n, 4),
            "avg_seconds": _avg([r.get("seconds") for r in rows]),
            "avg_changed_lines": _avg([r.get("changed_lines") for r in rows]),
            "avg_total_tokens": _avg([r.get("total_tokens") for r in rows]),
            "avg_cost_usd": _avg([r.get("cost_usd") for r in rows]),
        }
    ratio = lambda a, c: round(a / c, 4) if isinstance(a, (int, float)) and isinstance(c, (int, float)) and c > 0 else None

    def delta(s, b):
        return {
            "pass_rate_delta": round(s["pass_rate"] - b["pass_rate"], 4),
            "seconds_ratio": ratio(s["avg_seconds"], b["avg_seconds"]),
            "token_ratio": ratio(s["avg_total_tokens"], b["avg_total_tokens"]),
            "cost_ratio": ratio(s["avg_cost_usd"], b["avg_cost_usd"]),
        }

    if "baseline" in summary and "triplepstack-flow" in summary:
        summary["delta"] = delta(summary["triplepstack-flow"], summary["baseline"])
    if "baseline" in summary:
        # Each other arm against the plain baseline, and the flow arms against the structured prompt.
        summary["deltas"] = {arm: delta(summary[arm], summary["baseline"]) for arm in grouped if arm != "baseline"}
        if "structured" in summary:
            summary["deltas"].update(
                {f"{arm} vs structured": delta(summary[arm], summary["structured"]) for arm in grouped if arm.startswith(("triplepstack", "flow"))}
            )
    return summary


def score_trigger_predictions(cases, predictions):
    """Compute overall accuracy, false-positive rate, and per-skill precision/recall/F1.

    A prediction matching a distractor skill is normalized to None (did not falsely trigger a triplepstack skill).
    """
    norm = [p if p in SKILL_NAMES else (None if p != "__parse_error__" else p) for p in predictions]
    correct = sum(1 for c, p in zip(cases, norm) if p == c["expected"])
    neg_cases = [(c, p) for c, p in zip(cases, norm) if c["expected"] is None]
    fp_neg = sum(1 for _, p in neg_cases if p is not None)
    per_skill = {}
    for name in SKILL_NAMES:
        tp = sum(1 for c, p in zip(cases, norm) if c["expected"] == name and p == name)
        fp = sum(1 for c, p in zip(cases, norm) if c["expected"] != name and p == name)
        fn = sum(1 for c, p in zip(cases, norm) if c["expected"] == name and p != name)
        prec = round(tp / (tp + fp), 4) if (tp + fp) else 1.0
        rec = round(tp / (tp + fn), 4) if (tp + fn) else 1.0
        f1 = round(2 * prec * rec / (prec + rec), 4) if (prec + rec) else 0.0
        per_skill[name] = {"tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "f1": f1}
    return {
        "total": len(cases),
        "correct": correct,
        "accuracy": round(correct / len(cases), 4) if cases else 0.0,
        "negative_false_positive_rate": round(fp_neg / len(neg_cases), 4) if neg_cases else 0.0,
        "per_skill": per_skill,
    }


PROVIDER_REFUSED = re.compile(
    r"hit your [\w -]*limit|usage limit|rate[ _-]?limit|overloaded|credit balance is too low|"
    r"invalid api key|not logged in|please run /login",
    re.I,
)


def provider_refused(proc):
    """The provider's own error (a usage limit, an outage, no sign-in), as opposed to an answer, or ''."""
    # Only what can carry an error counts: an error result, a rejected limit, stderr and plain-text lines. A normal
    # stream carries an informational rate_limit_event ("status": "allowed"), and an answer may mention limits.
    kept = [proc.stderr or ""]
    for line in (proc.stdout or "").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            kept.append(line)
            continue
        if not isinstance(event, dict):
            continue
        info = event.get("rate_limit_info") if isinstance(event.get("rate_limit_info"), dict) else {}
        if event.get("type") == "rate_limit_event" and info.get("status") not in (None, "allowed", "allowed_warning"):
            kept.append(f"rate limit {info.get('status')}")
        elif (
            event.get("type") == "error"
            or event.get("is_error")
            # a successful result is an answer, and an answer about rate limiting is not a refusal
            or (event.get("type") == "result" and event.get("subtype") != "success")
            or event.get("status") not in (None, "SUCCESS", "success")
        ):
            kept.append(json.dumps(event.get("result") or event.get("error") or event.get("status") or event))
    found = PROVIDER_REFUSED.search("\n".join(kept))
    if found or (proc.returncode and not (proc.stdout or "").strip()):
        return (found.group(0) if found else (proc.stderr or "").strip()[:200]) or f"exit {proc.returncode}"
    return ""


def _extract_selected(provider, stdout, out_file):
    raw = out_file.read_text(encoding="utf-8", errors="replace") if provider == "codex" and out_file.exists() else stdout
    try:
        outer = json.loads(raw)
        if isinstance(outer, dict) and isinstance(outer.get("structured_output"), dict):
            return outer["structured_output"].get("selected"), outer["structured_output"].get("reason", "")
        if isinstance(outer, dict) and "selected" in outer:
            return outer.get("selected"), outer.get("reason", "")
        if isinstance(outer, dict) and isinstance(outer.get("result") or outer.get("response"), str):
            raw = outer.get("result") or outer.get("response")
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    pos = 0
    while True:
        start = raw.find("{", pos)
        if start < 0:
            break
        try:
            obj, end = decoder.raw_decode(raw, start)
            if isinstance(obj, dict) and "selected" in obj:
                return obj.get("selected"), obj.get("reason", "")
            pos = end
        except json.JSONDecodeError:
            pos = start + 1
    return "__parse_error__", raw[:200]


def run_trigger_eval(provider, out_path, model="", trials=1):
    validate_triggers()
    if not shutil.which(provider):
        sys.exit(f"eval: '{provider}' CLI is not installed on PATH")
    data = json.loads(TRIGGERS_FILE.read_text(encoding="utf-8"))
    catalog = load_skill_descriptions()
    distractors = data.get("distractor_skills") or []
    all_skills = catalog + distractors
    allowed_names = [s["name"] for s in all_skills]
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["selected", "reason"],
        "properties": {
            "selected": {"type": ["string", "null"], "enum": [*allowed_names, None]},
            "reason": {"type": "string"},
        },
    }
    cases = data["cases"]
    skills_block = "\n".join(f"- {s['name']}: {s['description']}" for s in all_skills)
    agent_env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    results, predictions, scored_cases, stopped = [], [], [], ""
    with tempfile.TemporaryDirectory(prefix="eval-triggers-") as tmp:
        tmp_path = Path(tmp)
        schema_file = tmp_path / "schema.json"
        empty_mcp = tmp_path / "empty-mcp.json"
        schema_file.write_text(json.dumps(schema), encoding="utf-8")
        empty_mcp.write_text('{"mcpServers": {}}\n', encoding="utf-8")
        for trial, case in ((n, c) for n in range(1, trials + 1) for c in cases):
            out_file = tmp_path / f"{case['id']}-{trial}.json"
            router_prompt = (
                "You are an agent skill router. Given the available skills (discovery metadata only) and a user prompt, "
                "choose the single best matching skill name, or null if no skill should activate.\n\n"
                f"Available skills:\n{skills_block}\n\n"
                f"User prompt:\n{case['prompt']}\n\n"
                "Reply with JSON matching the schema only."
            )
            if provider == "claude":
                cmd = [
                    "claude",
                    "--print",
                    "--safe-mode",
                    "--tools",
                    "",
                    "--mcp-config",
                    str(empty_mcp),
                    "--strict-mcp-config",
                    "--no-session-persistence",
                    "--output-format",
                    "json",
                    "--json-schema",
                    json.dumps(schema),
                ]
                if model:
                    cmd += ["--model", model]
                cmd.append(router_prompt)
                proc = sh(cmd, tmp_path, env=agent_env, timeout=120)
            elif provider == "agy":
                # plan mode in an empty folder: Antigravity routes from the descriptions alone and changes nothing
                cmd = [
                    "agy",
                    "--print",
                    router_prompt,
                    "--mode",
                    "plan",
                    "--sandbox",
                    "--output-format",
                    "json",
                    "--json-schema",
                    str(schema_file),
                    *(["--model", model] if model else []),
                ]
                proc = sh(cmd, tmp_path, env=agent_env, timeout=300)
            else:
                cmd = [
                    "codex",
                    "exec",
                    "-c",
                    "mcp_servers={}",
                    "--sandbox",
                    "read-only",
                    "--ephemeral",
                    "--output-schema",
                    str(schema_file),
                    "--output-last-message",
                    str(out_file),
                ]
                if model:
                    cmd += ["--model", model]
                cmd.append("-")
                proc = sh(cmd, tmp_path, env=agent_env, timeout=120, stdin_text=router_prompt)
            refused = provider_refused(proc)
            if refused:
                stopped = f"{case['id']} trial {trial}: {refused}"
                break
            selected, reason = _extract_selected(provider, proc.stdout, out_file)
            predictions.append(selected)
            scored_cases.append(case)
            normalized = selected if selected in SKILL_NAMES else (None if selected != "__parse_error__" else selected)
            results.append(
                {
                    "id": case["id"],
                    "trial": trial,
                    "near_neighbour": bool(case.get("near_neighbour")),
                    "category": case["category"],
                    "expected": case["expected"],
                    "raw_selected": selected,
                    "selected": normalized,
                    "correct": normalized == case["expected"],
                    "reason": reason,
                }
            )
    report = {
        "mode": "trigger-eval",
        "provider": provider,
        "model": model or "default",
        "trials": trials,
        "complete": not stopped,
        "stopped": stopped,
        "distractors": [d["name"] for d in distractors],
        "summary": score_trigger_predictions(scored_cases, predictions),
        "per_trial": trial_summaries(scored_cases, results),
        "results": results,
    }
    return finish_report(report, out_path)


def finish_report(report, out_path):
    """Print and save a trigger report. A run the provider cut short is saved as incomplete and fails, so a usage limit
    or an outage is never scored as wrong answers."""
    text = json.dumps(report, indent=2)
    if out_path:
        Path(out_path).write_text(text + "\n", encoding="utf-8")
    print(text)
    if not report.get("complete", True):
        print(f"eval: stopped early, the provider refused: {report['stopped']}", file=sys.stderr)
        return 1
    return 0


def trial_summaries(cases, results):
    """Accuracy of each trial on its own, and the cases whose answer changed between trials."""
    by_trial, answers = {}, {}
    for case, row in zip(cases, results):
        by_trial.setdefault(row["trial"], []).append(row["correct"])
        answers.setdefault(case["id"], set()).add(str(row["selected"]))
    return {
        "accuracy": {str(n): round(sum(rows) / len(rows), 4) for n, rows in sorted(by_trial.items())},
        "unstable_cases": sorted(cid for cid, seen in answers.items() if len(seen) > 1),
    }


def make_competitor_plugin(root, distractors):
    """A real plugin of look-alike skills built from the distractor list, loaded next to triplepstack so that the
    harness's own router has to tell them apart."""
    plugin = root / "competitors"
    (plugin / ".claude-plugin").mkdir(parents=True)
    manifest = {"name": "competitors", "version": "0.0.1", "description": "Look-alike skills for activation evals"}
    (plugin / ".claude-plugin/plugin.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
    for item in distractors:
        skill = plugin / "skills" / item["name"]
        skill.mkdir(parents=True)
        # A JSON string is valid YAML, so colons or quotes in a description cannot break the front matter.
        (skill / "SKILL.md").write_text(
            f"---\nname: {item['name']}\ndescription: {json.dumps(item['description'])}\n---\n\nDo what the user asked.\n",
            encoding="utf-8",
        )
    return plugin


def first_skill_call(stdout):
    """The skill named by the first Skill tool call in a stream-json transcript, the session's init event and its cost."""
    init, chosen, cost = {}, None, None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "system" and event.get("subtype") == "init" and not init:
            init = event
        if event.get("type") == "result":
            cost = event.get("total_cost_usd")
        if event.get("type") == "assistant" and chosen is None:
            for block in (event.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Skill":
                    args = block.get("input") or {}
                    chosen = str(args.get("skill") or args.get("command") or args.get("name") or "")
                    break
    return chosen, init, cost


def public_session(init):
    """What the session loaded, without the names of the machine's own skills or any local path."""
    skills = [str(s) for s in init.get("skills") or []]
    tested = sorted(s for s in skills if s.split(":")[0] in ("triplepstack", "competitors"))
    plugins = sorted(str(p.get("name")) for p in init.get("plugins") or [] if isinstance(p, dict) and str(p.get("source", "")).endswith("@inline"))
    return {"model": init.get("model"), "plugins": plugins, "skills_under_test": tested, "other_skills_loaded": len(skills) - len(tested)}


OWN_SKILL = "(one of the machine's own skills)"


def tested_skill(raw, distractors):
    """True for a skill under test: one of this plugin's or a generated look-alike, with or without its plugin name."""
    plugin, _, name = raw.lstrip("/").rpartition(":")
    if plugin:
        return plugin in ("triplepstack", "competitors")
    return name in SKILL_NAMES or name in {d["name"] for d in distractors}


def activated_skill(raw):
    """'triplepstack:triplepstack-flow' -> 'triplepstack-flow'; any other skill, or none, -> None."""
    if not raw:
        return None
    plugin, _, name = raw.lstrip("/").rpartition(":")
    return name if name in SKILL_NAMES and plugin in ("", "triplepstack") else None


def heldout_cases(which="heldout"):
    """The held-out prompts, checked: each names a known skill or none, and ids are unique."""
    cases = json.loads((HELDOUT2_FILE if which == "heldout2" else HELDOUT_FILE).read_text(encoding="utf-8"))["cases"]
    ids = [c["id"] for c in cases]
    if len(set(ids)) != len(ids):
        sys.exit("eval: triggers-heldout.json has duplicate ids")
    for case in cases:
        if case.get("expected") not in (*SKILL_NAMES, None) or not str(case.get("prompt") or "").strip():
            sys.exit(f"eval: held-out case {case.get('id')} needs a prompt and an expected skill or null")
    return cases


def run_activation_eval(out_path, model="", trials=1, max_budget_usd=0.5, transcripts_dir="", which="main", tools="skill"):
    """Real activation: each prompt goes to a headless Claude Code session that has this plugin and a competitor plugin
    of look-alike skills loaded. tools 'skill' offers only the Skill tool; 'full' shows the normal coding tools too.
    What counts is the first Skill call the harness itself makes."""
    validate_triggers()
    if not shutil.which("claude"):
        sys.exit("eval: 'claude' CLI is not installed on PATH")
    data = json.loads(TRIGGERS_FILE.read_text(encoding="utf-8"))
    cases, distractors = (heldout_cases(which) if which != "main" else data["cases"]), data.get("distractor_skills") or []
    agent_env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    logs = Path(transcripts_dir) if transcripts_dir else None
    if logs:
        logs.mkdir(parents=True, exist_ok=True)
    results, predictions, scored_cases, sessions, stopped = [], [], [], {}, ""
    with tempfile.TemporaryDirectory(prefix="eval-activation-") as tmp:
        tmp_path = Path(tmp)
        competitors = make_competitor_plugin(tmp_path, distractors)
        empty_mcp = tmp_path / "empty-mcp.json"
        empty_mcp.write_text('{"mcpServers": {}}\n', encoding="utf-8")
        work = tmp_path / "project"
        work.mkdir()
        (work / "app.py").write_text("def total(items):\n    return sum(i['price'] for i in items)\n", encoding="utf-8")
        for command in (
            ["git", "init", "-q"],
            ["git", "add", "-A"],
            ["git", "-c", "user.name=eval", "-c", "user.email=eval@example.com", "commit", "-qm", "init"],
        ):
            sh(command, work)
        for trial, case in ((n, c) for n in range(1, trials + 1) for c in cases):
            cmd = [
                "claude",
                "--print",
                "--no-session-persistence",
                "--output-format",
                "stream-json",
                "--verbose",
                "--setting-sources",
                "project",
                "--mcp-config",
                str(empty_mcp),
                "--strict-mcp-config",
                "--plugin-dir",
                str(ROOT),
                "--plugin-dir",
                str(competitors),
                "--tools",
                FULL_TOOLS if tools == "full" else "Skill",
                "--allowedTools",
                FULL_ALLOWED if tools == "full" else "Skill",
                "--max-budget-usd",
                str(max_budget_usd),
                *(["--max-turns", "6"] if tools == "full" else []),
            ]
            if model:
                cmd += ["--model", model]
            cmd.append(case["prompt"])
            proc = sh(cmd, work, env=agent_env, timeout=300)
            refused = provider_refused(proc)
            if refused:
                stopped = f"{case['id']} trial {trial}: {refused}"
                break
            raw, init, cost = first_skill_call(proc.stdout)
            selected = activated_skill(raw) if init else "__parse_error__"
            private = bool(raw) and not tested_skill(raw, distractors)
            shown = OWN_SKILL if private else raw  # the name of one of the machine's own skills stays private
            if logs:  # the init event lists the machine's own skills and paths: keep only the public part
                kept = [line for line in proc.stdout.splitlines() if '"subtype":"init"' not in line.replace(" ", "")]
                if private:
                    kept = [line.replace(json.dumps(raw)[1:-1], OWN_SKILL) for line in kept]
                header = json.dumps({"type": "system", "subtype": "init", "session": public_session(init)})
                (logs / f"activation-{case['id']}-{trial}.jsonl").write_text("\n".join([header, *kept]) + "\n", encoding="utf-8")
            if init and not sessions:
                sessions = public_session(init)
            raw = shown
            predictions.append(selected)
            scored_cases.append(case)
            results.append(
                {
                    "id": case["id"],
                    "trial": trial,
                    "near_neighbour": bool(case.get("near_neighbour")),
                    "category": case["category"],
                    "expected": case["expected"],
                    "raw_skill": raw,
                    "selected": selected,
                    "correct": selected == case["expected"],
                    "cost_usd": cost,
                    "returncode": proc.returncode,
                }
            )
    costs = [r["cost_usd"] for r in results if isinstance(r["cost_usd"], (int, float))]
    report = {
        "mode": "activation-eval",
        "provider": "claude",
        "model": model or "default",
        "cases": which,
        "tools": FULL_TOOLS if tools == "full" else "Skill",
        "trials": trials,
        "complete": not stopped,
        "stopped": stopped,
        "session": sessions,
        "distractors": [d["name"] for d in distractors],
        "summary": {**score_trigger_predictions(scored_cases, predictions), "total_cost_usd": round(sum(costs), 4)},
        "per_trial": trial_summaries(scored_cases, results),
        "results": results,
    }
    return finish_report(report, out_path)


def validate_skill_evals():
    """Each skill eval names a skill, a check script that exists, a project, and an answer key with unique ids and
    patterns that compile."""
    counts = {}
    for task_file in sorted(SKILL_EVALS.glob("*/task.json")):
        task = json.loads(task_file.read_text(encoding="utf-8"))
        name = task_file.parent.name
        ids = [k["id"] for k in task.get("key", [])]
        if task.get("skill") not in SKILL_NAMES or not (ROOT / task["check"][0]).is_file() or not (task_file.parent / "project").is_dir():
            sys.exit(f"eval: skill eval {name} needs a known skill, a check script that exists and a project folder")
        if not ids or len(set(ids)) != len(ids) or not str(task.get("prompt") or "").strip():
            sys.exit(f"eval: skill eval {name} needs a prompt and an answer key with unique ids")
        for item in task["key"]:
            for pattern in [*item["all"], item.get("where") or "x", *task.get("out_of_scope", [])]:
                re.compile(pattern)
        counts[name] = len(ids)
    return counts


def public_text(text, *places):
    """A transcript with the machine's home and temporary folders taken out, so it can be committed."""
    for place in sorted({str(p) for p in places if p} | {str(Path.home())}, key=len, reverse=True):
        text = text.replace(place, "~" if place == str(Path.home()) else "<tmp>")
    return re.sub(r"/(?:private/)?(?:var/folders|tmp)/[^\s\"']+", "<tmp>", text)


def _state_units(value, units):
    """The smallest objects in a skill's state that say something (a rule, a finding, a story, a flow), each as text."""
    if isinstance(value, dict):
        before = len(units)
        for child in value.values():
            _state_units(child, units)
        if len(units) == before and any(isinstance(value.get(k), str) and value[k].strip() for k in ("text", "what", "want", "title", "name")):
            units.append((value, json.dumps(value, ensure_ascii=False)))
    elif isinstance(value, list):
        for child in value:
            _state_units(child, units)
    return units


def grade_skill_run(task, repo):
    """What the skill left in its state folder, graded against the planted answer key, and its own check command."""
    units = []
    for path in sorted((repo / task["state"]).rglob("*.json")) if (repo / task["state"]).is_dir() else []:
        try:
            _state_units(json.loads(path.read_text(encoding="utf-8")), units)
        except (OSError, json.JSONDecodeError):
            continue
    found = []
    for item in task["key"]:
        where = item.get("where")
        if any(all(re.search(p, text, re.I) for p in item["all"]) and (not where or re.search(where, text)) for _, text in units):
            found.append(item["id"])
    stories = [text for value, text in units if "want" in value]
    leaked = sorted({p for p in task.get("out_of_scope", []) for text in stories if re.search(p, text, re.I)})
    check = sh([sys.executable, str(ROOT / task["check"][0]), *task["check"][1:]], repo)
    problems = [line[2:] for line in check.stdout.splitlines() if line.startswith("- ")]
    # Steps that wait for a person (play a flow back to the user, let them decide) cannot finish in a headless run:
    # they are kept apart from missing or wrong evidence, which is the skill's own failure.
    for_user = [p for p in problems if re.search(r"\b(?:the user|ask|let them)\b", p, re.I)]
    return {
        "skill_used": bool(units),
        "check_ready": check.returncode == 0,
        "evidence_ready": bool(units) and len(for_user) == len(problems),
        "waiting_for_user": len(for_user),
        "check_problems": [p for p in problems if p not in for_user][:10],
        "found": found,
        "missed": [k["id"] for k in task["key"] if k["id"] not in found],
        "recall": round(len(found) / len(task["key"]), 4),
        "out_of_scope_in_stories": leaked,
        "items_written": len(units),
    }


def run_skill_eval(skills, out_path, model="", trials=1, max_budget_usd=None, transcripts_dir=""):
    """Trajectory evals for the greenfield and migration skills: a headless Claude Code session with this plugin gets a
    request as a user would type it, in a project with planted rules, bugs and flows; the grade is the skill's own check
    command and how many planted items its state names."""
    if not shutil.which("claude"):
        sys.exit("eval: 'claude' CLI is not installed on PATH")
    agent_env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    logs = Path(transcripts_dir) if transcripts_dir else None
    if logs:
        logs.mkdir(parents=True, exist_ok=True)
    report = {"provider": "claude", "model": model or "default", "trials": trials, "date": time.strftime("%Y-%m-%d"), "runs": []}
    for name in skills:
        task = json.loads((SKILL_EVALS / name / "task.json").read_text(encoding="utf-8"))
        for trial in range(1, trials + 1):
            with tempfile.TemporaryDirectory(prefix=f"eval-skill-{name}-t{trial}-") as tmp:
                repo = Path(tmp) / "repo"
                shutil.copytree(SKILL_EVALS / name / "project", repo)
                for step in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"]):
                    sh(step, repo)
                sh(["git", "-c", "user.name=eval", "-c", "user.email=eval@example.com", "commit", "-qm", "start"], repo)
                empty_mcp = Path(tmp) / "empty-mcp.json"
                empty_mcp.write_text('{"mcpServers": {}}\n', encoding="utf-8")
                cmd = agent_command("claude", task["prompt"], empty_mcp=empty_mcp, plugin_dir=ROOT, model=model, max_budget_usd=max_budget_usd)
                started, stdout = time.time(), ""
                try:
                    proc = sh(cmd, repo, env=agent_env, timeout=1200)
                    code, stdout = proc.returncode, proc.stdout
                except subprocess.TimeoutExpired as err:
                    code = 124
                    stdout = err.stdout.decode(errors="replace") if isinstance(err.stdout, bytes) else (err.stdout or "")
                seconds = round(time.time() - started, 2)
                if logs:
                    (logs / f"skill-{name}-t{trial}.stdout.log").write_text(public_text(stdout, tmp), encoding="utf-8")
                row = {"skill": task["skill"], "trial": trial, "exit_code": code, "seconds": seconds, **parse_provider_metrics("claude", stdout)}
                row.update(grade_skill_run(task, repo))
                report["runs"].append(row)
                print(
                    f"[{name} t{trial}] check={row['check_ready']} evidence={row['evidence_ready']} recall={row['recall']} missed={row['missed']} cost={row.get('cost_usd')}",
                    file=sys.stderr,
                    flush=True,
                )
    summary = {}
    for name in skills:
        rows = [r for r in report["runs"] if r["skill"].endswith(name)]
        summary[name] = {
            "runs": len(rows),
            "check_ready_rate": round(sum(r["check_ready"] for r in rows) / len(rows), 4),
            "evidence_ready_rate": round(sum(r["evidence_ready"] for r in rows) / len(rows), 4),
            "avg_recall": _avg([r["recall"] for r in rows]),
            "out_of_scope_runs": sum(bool(r["out_of_scope_in_stories"]) for r in rows),
            "avg_seconds": _avg([r["seconds"] for r in rows]),
            "avg_cost_usd": _avg([r.get("cost_usd") for r in rows]),
        }
    report["summary"] = summary
    text = json.dumps(report, indent=2)
    if out_path:
        Path(out_path).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


# The A/B arms. 'structured' is a strong prompt-only baseline: the same discipline asked for in words, no plugin.
STRUCTURED_PROMPT = (
    "Work like a careful senior engineer. Read the code you will change and its callers. Write failing tests for each "
    "requirement and edge case before changing code. Make the smallest change that passes them. Run the project's full "
    "test suite and its type checker until both pass, and never weaken, skip or delete an existing test. Then review your "
    "own diff as a strict reviewer would, for missed edge cases, security and concurrency problems, and fix what you find. "
    "Do not open a PR. Task: "
)
ARMS = ("baseline", "structured", "triplepstack-flow", "flow-unprompted")


def run_ab(
    provider,
    tasks,
    out_path,
    suite="repos",
    flow_mode="full",
    trials=1,
    transcripts_dir="",
    model="",
    max_budget_usd=None,
    arms=("baseline", "triplepstack-flow"),
    prompt_style="spec",
):
    if not shutil.which(provider):
        sys.exit(f"eval: '{provider}' CLI is not installed on PATH")
    if trials < 1:
        sys.exit("eval: --trials must be >= 1")
    agent_env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    tdir = Path(transcripts_dir) if transcripts_dir else None
    if tdir:
        tdir.mkdir(parents=True, exist_ok=True)
    report = {
        "provider": provider,
        "model": model or "default",
        "suite": suite,
        "flow_mode": flow_mode,
        "trials": trials,
        "prompt_style": prompt_style,
        "arm_names": list(arms),
        "date": time.strftime("%Y-%m-%d"),
        "arms": [],
    }
    for task in tasks:
        for trial in range(1, trials + 1):
            for arm in arms:
                with tempfile.TemporaryDirectory(prefix=f"eval-{arm}-{task['id']}-t{trial}-") as tmp:
                    tmp_path = Path(tmp)
                    repo = tmp_path / "repo"
                    empty_mcp = tmp_path / "empty-mcp.json"
                    empty_mcp.write_text('{"mcpServers": {}}\n', encoding="utf-8")
                    init_repo(task, repo)
                    asked = task.get("symptom_prompt") if prompt_style == "symptom" else None
                    asked = asked or task["prompt"]
                    prompt = STRUCTURED_PROMPT + asked if arm == "structured" else asked
                    plugin_dir = None
                    if arm == "flow-unprompted":
                        # The plugin is loaded and nothing names it: does the skill load itself and deliver?
                        plugin_dir = ROOT if provider == "claude" else None
                        prompt = asked + "\n\nTake it end to end and get it ready for review. Do not push or open a PR, and do not wait for my answers."
                    if arm == "triplepstack-flow":
                        plugin_dir = ROOT if provider == "claude" else None
                        if provider != "claude":
                            # Codex has no --plugin-dir: give it the same subagents in the project, committed before the run
                            # so they are not counted as the agent's change.
                            installer.install_agents([provider], scope="project", root=repo)
                            sh(["git", "add", "-A"], repo)
                            sh(["git", "commit", "-qm", "install triplepstack subagents"], repo)
                        if flow_mode == "full":
                            stages_hint = "`--stages explore,plan,implement,proof,review,fix,audit` (use the read-only `triplepstack:triplepstack-reviewer` / `triplepstack:triplepstack-auditor` subagents via `flow prompt` + `flow record-review`)"
                        else:
                            stages_hint = "`--mode debug` or `--stages explore,implement,proof`"
                        prompt = (
                            f"Follow the skill at {FLOW_SKILL / 'SKILL.md'} using {stages_hint} "
                            f"without waiting for interactive stops or opening a PR. "
                            f"Make sure `flow check proof` (and `flow check audit` in full mode) exit READY. "
                            f"Task: {asked}"
                        )
                    cmd = agent_command(
                        provider,
                        prompt,
                        empty_mcp=empty_mcp,
                        plugin_dir=plugin_dir,
                        model=model,
                        max_budget_usd=max_budget_usd,
                    )
                    t0 = time.time()
                    stdout, stderr = "", ""
                    try:
                        proc = sh(cmd, repo, env=agent_env, timeout=600)
                        exit_code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
                    except subprocess.TimeoutExpired as err:
                        exit_code = 124
                        stdout = err.stdout.decode(errors="replace") if isinstance(err.stdout, bytes) else (err.stdout or "")
                        stderr = err.stderr.decode(errors="replace") if isinstance(err.stderr, bytes) else (err.stderr or "")
                    seconds = round(time.time() - t0, 2)
                    if tdir:
                        stem = f"{task['id']}-{arm}-t{trial}"
                        (tdir / f"{stem}.stdout.log").write_text(public_text(stdout, tmp), encoding="utf-8")
                        if stderr:
                            (tdir / f"{stem}.stderr.log").write_text(public_text(stderr, tmp), encoding="utf-8")
                    metrics = parse_provider_metrics(provider, stdout)
                    row = {
                        "task": task["id"],
                        "language": task.get("language", "python"),
                        "trial": trial,
                        "arm": arm,
                        "exit_code": exit_code,
                        "seconds": seconds,
                        **metrics,
                        **grade_repo(task, repo),
                    }
                    report["arms"].append(row)
                    print(
                        f"[{task['id']} t{trial} {arm}] hidden={row['hidden_tests_passed']} "
                        f"repo={row['repo_tests_passed']} tc={row['typecheck_passed']} "
                        f"proof={row['flow_proof_ready']} audit={row['flow_audit_ready']} "
                        f"sec={seconds} cost={row['cost_usd']}",
                        file=sys.stderr,
                        flush=True,
                    )
    report["summary"] = summarize_arms(report["arms"])
    text = json.dumps(report, indent=2)
    if out_path:
        Path(out_path).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="verify repos, smoke fixtures, triggers.json, and flow.py without live API calls")
    parser.add_argument("--live-review", choices=("claude", "codex"), help="live smoke test of flow.py review <provider>")
    parser.add_argument("--trigger-eval", action="store_true", help="validate (with --dry-run) or execute (with --provider) skill routing evals")
    parser.add_argument("--activation-eval", action="store_true", help="real Skill activation in headless Claude Code with a competitor plugin loaded")
    parser.add_argument(
        "--cases", choices=("main", "heldout", "heldout2"), default="main", help="activation eval: triggers.json, or the first or second held-out prompts"
    )
    parser.add_argument("--tools", choices=("skill", "full"), default="skill", help="activation eval: only the Skill tool, or the coding tools too")
    parser.add_argument("--gate-attacks", action="store_true", help="scripted shortcuts against the gates; each must be refused (no API calls)")
    parser.add_argument("--provider", choices=("claude", "codex", "agy"), help="provider CLI for A/B (claude, codex) or trigger eval (all three)")
    parser.add_argument(
        "--suite",
        choices=("repos", "smoke", "all"),
        default="",
        help="benchmark suite: 'repos' (multi-file polyglot, default for A/B), 'smoke' (10 inline fixtures), or 'all' (default for --dry-run)",
    )
    parser.add_argument("--flow-mode", choices=("debug", "full"), default="full", help="flow stages used for triplepstack-flow A/B arm")
    parser.add_argument("--model", default="", help="optional model alias/id passed to provider CLI")
    parser.add_argument("--max-budget-usd", type=float, default=None, help="optional Claude per-run budget cap in USD")
    parser.add_argument("--trials", type=int, default=1, help="trials per task/arm for pass@k variance")
    parser.add_argument("--transcripts-dir", default="", help="optional directory to save per-run stdout/stderr logs")
    parser.add_argument(
        "--arms",
        default="baseline,triplepstack-flow",
        help=f"A/B arms, comma separated, from {', '.join(ARMS)}: 'structured' asks for the same discipline in words with no plugin; "
        "'flow-unprompted' loads the plugin and never names it",
    )
    parser.add_argument(
        "--prompt-style", choices=("spec", "symptom"), default="spec", help="A/B: the full spec prompt, or the terse symptom a user would report"
    )
    parser.add_argument("--skill-eval", default="", help="trajectory evals of other skills, comma separated: greenfield, migration")
    parser.add_argument("--task", default="all", help="task id(s), comma separated, or 'all'")
    parser.add_argument("--out", default="", help="optional JSON output file for eval results")
    args = parser.parse_args()
    if args.gate_attacks:
        report = run_gate_attacks()
        text = json.dumps(report, indent=2)
        if args.out:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(text)
        sys.exit(0 if report["passed"] else 1)
    if args.trigger_eval and args.dry_run:
        print(json.dumps({"mode": "trigger-dry-run", "triggers": validate_triggers()}, indent=2))
        sys.exit(0)
    if args.dry_run:
        suite = args.suite or "all"
        sys.exit(dry_run(load_tasks(args.task, suite=suite)))
    if args.live_review:
        sys.exit(live_review(args.live_review))
    if args.trials < 1:
        sys.exit("eval: --trials must be >= 1")
    if args.activation_eval:
        budget = args.max_budget_usd if args.max_budget_usd is not None else 0.5
        sys.exit(
            run_activation_eval(
                args.out, model=args.model, trials=args.trials, max_budget_usd=budget, transcripts_dir=args.transcripts_dir, which=args.cases, tools=args.tools
            )
        )
    if args.skill_eval:
        skills = [s.strip() for s in args.skill_eval.split(",") if s.strip()]
        unknown = [s for s in skills if not (SKILL_EVALS / s / "task.json").is_file()]
        if unknown:
            sys.exit(f"eval: no skill eval named {', '.join(unknown)}; there are {', '.join(sorted(p.name for p in SKILL_EVALS.iterdir() if p.is_dir()))}")
        sys.exit(
            run_skill_eval(skills, args.out, model=args.model, trials=args.trials, max_budget_usd=args.max_budget_usd, transcripts_dir=args.transcripts_dir)
        )
    if args.trigger_eval and args.provider:
        sys.exit(run_trigger_eval(args.provider, args.out, model=args.model, trials=args.trials))
    if args.provider == "agy":
        sys.exit("eval: the A/B runner drives claude or codex; use --provider agy with --trigger-eval")
    if args.provider:
        suite = args.suite or "repos"
        arms = tuple(a.strip() for a in args.arms.split(",") if a.strip())
        if not arms or any(a not in ARMS for a in arms):
            sys.exit(f"eval: --arms takes {', '.join(ARMS)}")
        sys.exit(
            run_ab(
                args.provider,
                load_tasks(args.task, suite=suite),
                args.out,
                suite=suite,
                flow_mode=args.flow_mode,
                trials=args.trials,
                transcripts_dir=args.transcripts_dir,
                model=args.model,
                max_budget_usd=args.max_budget_usd,
                arms=arms,
                prompt_style=args.prompt_style,
            )
        )
    parser.error("choose one of --dry-run, --live-review, --trigger-eval --provider, or --provider")


if __name__ == "__main__":
    main()
