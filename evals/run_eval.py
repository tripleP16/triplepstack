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
TRIGGERS_FILE = Path(__file__).resolve().parent / "triggers.json"
SKILL_NAMES = ("triplepstack-flow", "triplepstack-greenfield", "triplepstack-migration")

sys.dont_write_bytecode = True
sys.path.insert(0, str(FLOW_SKILL / "scripts"))
import flow as flow_mod


def sh(cmd, cwd, env=None, timeout=600, stdin_text=None):
    return subprocess.run(
        cmd, cwd=cwd, env=env, input=stdin_text, capture_output=True, text=True, errors="replace", timeout=timeout
    )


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
    return {
        "cases": len(cases),
        "by_skill": by_skill,
        "negatives": negatives,
        "boundaries": boundaries,
        "skills_loaded": len(catalog),
        "distractors": len(distractor_names),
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
            results.append({
                "task": task["id"],
                "suite": "repos" if task.get("_format") == "repo" else "smoke",
                "language": task.get("language", "python"),
                "initial_fails": True,
                "reference_passes": True,
                "typecheck_ok": tc_ok,
                "detect_ok": True,
                "tests_weakened": False,
            })
    triggers = validate_triggers()
    print(json.dumps({"mode": "dry-run", "passed": len(results), "triggers": triggers, "results": results}, indent=2))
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
            "claude", "--print", "--no-session-persistence", "--output-format", "json",
            "--setting-sources", "project",
            "--permission-mode", "acceptEdits",
            "--allowedTools", "Bash,Read,Edit,Write,MultiEdit,Grep,Glob,Agent,Skill",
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
    audit_ok = (sh([sys.executable, str(FLOW), "check", "audit"], repo).returncode == 0) if (repo / ".flow/brief.json").exists() else False
    rows = flow_mod.changed_files(repo, {"base": "main"})
    changed = sum(a + r for p, a, r in rows if not flow_mod.TEST_FILE.search(p) and not flow_mod.NOISE_FILE.search(p))
    return {
        "hidden_tests_passed": hidden_ok,
        "repo_tests_passed": repo_ok,
        "typecheck_passed": True if tc_ok is None else tc_ok,
        "tests_weakened": weakened,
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
            "avg_seconds": _avg([r.get("seconds") for r in rows]),
            "avg_changed_lines": _avg([r.get("changed_lines") for r in rows]),
            "avg_total_tokens": _avg([r.get("total_tokens") for r in rows]),
            "avg_cost_usd": _avg([r.get("cost_usd") for r in rows]),
        }
    if "baseline" in summary and "triplepstack-flow" in summary:
        b, s = summary["baseline"], summary["triplepstack-flow"]
        ratio = lambda a, c: round(a / c, 4) if isinstance(a, (int, float)) and isinstance(c, (int, float)) and c > 0 else None
        summary["delta"] = {
            "pass_rate_delta": round(s["pass_rate"] - b["pass_rate"], 4),
            "seconds_ratio": ratio(s["avg_seconds"], b["avg_seconds"]),
            "token_ratio": ratio(s["avg_total_tokens"], b["avg_total_tokens"]),
            "cost_ratio": ratio(s["avg_cost_usd"], b["avg_cost_usd"]),
        }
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


def _extract_selected(provider, stdout, out_file):
    raw = out_file.read_text(encoding="utf-8", errors="replace") if provider == "codex" and out_file.exists() else stdout
    try:
        outer = json.loads(raw)
        if isinstance(outer, dict) and isinstance(outer.get("structured_output"), dict):
            return outer["structured_output"].get("selected"), outer["structured_output"].get("reason", "")
        if isinstance(outer, dict) and "selected" in outer:
            return outer.get("selected"), outer.get("reason", "")
        if isinstance(outer, dict) and isinstance(outer.get("result"), str):
            raw = outer["result"]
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


def run_trigger_eval(provider, out_path, model=""):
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
    results, predictions = [], []
    with tempfile.TemporaryDirectory(prefix="eval-triggers-") as tmp:
        tmp_path = Path(tmp)
        schema_file = tmp_path / "schema.json"
        empty_mcp = tmp_path / "empty-mcp.json"
        schema_file.write_text(json.dumps(schema), encoding="utf-8")
        empty_mcp.write_text('{"mcpServers": {}}\n', encoding="utf-8")
        for case in cases:
            out_file = tmp_path / f"{case['id']}.json"
            router_prompt = (
                "You are an agent skill router. Given the available skills (discovery metadata only) and a user prompt, "
                "choose the single best matching skill name, or null if no skill should activate.\n\n"
                f"Available skills:\n{skills_block}\n\n"
                f"User prompt:\n{case['prompt']}\n\n"
                "Reply with JSON matching the schema only."
            )
            if provider == "claude":
                cmd = [
                    "claude", "--print", "--safe-mode", "--tools", "",
                    "--mcp-config", str(empty_mcp), "--strict-mcp-config", "--no-session-persistence",
                    "--output-format", "json", "--json-schema", json.dumps(schema),
                ]
                if model:
                    cmd += ["--model", model]
                cmd.append(router_prompt)
                proc = sh(cmd, tmp_path, env=agent_env, timeout=120)
            else:
                cmd = [
                    "codex", "exec", "-c", "mcp_servers={}", "--sandbox", "read-only", "--ephemeral",
                    "--output-schema", str(schema_file), "--output-last-message", str(out_file),
                ]
                if model:
                    cmd += ["--model", model]
                cmd.append("-")
                proc = sh(cmd, tmp_path, env=agent_env, timeout=120, stdin_text=router_prompt)
            selected, reason = _extract_selected(provider, proc.stdout, out_file)
            predictions.append(selected)
            normalized = selected if selected in SKILL_NAMES else (None if selected != "__parse_error__" else selected)
            results.append({
                "id": case["id"],
                "category": case["category"],
                "expected": case["expected"],
                "raw_selected": selected,
                "selected": normalized,
                "correct": normalized == case["expected"],
                "reason": reason,
            })
    report = {
        "mode": "trigger-eval",
        "provider": provider,
        "model": model or "default",
        "distractors": [d["name"] for d in distractors],
        "summary": score_trigger_predictions(cases, predictions),
        "results": results,
    }
    text = json.dumps(report, indent=2)
    if out_path:
        Path(out_path).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


def run_ab(provider, tasks, out_path, suite="repos", flow_mode="full", trials=1, transcripts_dir="", model="", max_budget_usd=None):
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
        "arms": [],
    }
    for task in tasks:
        for trial in range(1, trials + 1):
            for arm in ("baseline", "triplepstack-flow"):
                with tempfile.TemporaryDirectory(prefix=f"eval-{arm}-{task['id']}-t{trial}-") as tmp:
                    tmp_path = Path(tmp)
                    repo = tmp_path / "repo"
                    empty_mcp = tmp_path / "empty-mcp.json"
                    empty_mcp.write_text('{"mcpServers": {}}\n', encoding="utf-8")
                    init_repo(task, repo)
                    prompt = task["prompt"]
                    plugin_dir = None
                    if arm == "triplepstack-flow":
                        plugin_dir = ROOT if provider == "claude" else None
                        if flow_mode == "full":
                            stages_hint = "`--stages explore,plan,implement,proof,review,fix,audit` (use the read-only `triplepstack:triplepstack-reviewer` / `triplepstack:triplepstack-auditor` subagents via `flow prompt` + `flow record-review`)"
                        else:
                            stages_hint = "`--mode debug` or `--stages explore,implement,proof`"
                        prompt = (
                            f"Follow the skill at {FLOW_SKILL / 'SKILL.md'} using {stages_hint} "
                            f"without waiting for interactive stops or opening a PR. "
                            f"Make sure `flow check proof` (and `flow check audit` in full mode) exit READY. "
                            f"Task: {task['prompt']}"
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
                        (tdir / f"{stem}.stdout.log").write_text(stdout, encoding="utf-8")
                        if stderr:
                            (tdir / f"{stem}.stderr.log").write_text(stderr, encoding="utf-8")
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
    parser.add_argument("--provider", choices=("claude", "codex"), help="provider CLI for A/B or trigger eval")
    parser.add_argument("--suite", choices=("repos", "smoke", "all"), default="", help="benchmark suite: 'repos' (multi-file polyglot, default for A/B), 'smoke' (10 inline fixtures), or 'all' (default for --dry-run)")
    parser.add_argument("--flow-mode", choices=("debug", "full"), default="full", help="flow stages used for triplepstack-flow A/B arm")
    parser.add_argument("--model", default="", help="optional model alias/id passed to provider CLI")
    parser.add_argument("--max-budget-usd", type=float, default=None, help="optional Claude per-run budget cap in USD")
    parser.add_argument("--trials", type=int, default=1, help="trials per task/arm for pass@k variance")
    parser.add_argument("--transcripts-dir", default="", help="optional directory to save per-run stdout/stderr logs")
    parser.add_argument("--task", default="all", help="task id(s), comma separated, or 'all'")
    parser.add_argument("--out", default="", help="optional JSON output file for eval results")
    args = parser.parse_args()
    if args.trigger_eval and args.dry_run:
        print(json.dumps({"mode": "trigger-dry-run", "triggers": validate_triggers()}, indent=2))
        sys.exit(0)
    if args.dry_run:
        suite = args.suite or "all"
        sys.exit(dry_run(load_tasks(args.task, suite=suite)))
    if args.live_review:
        sys.exit(live_review(args.live_review))
    if args.trigger_eval and args.provider:
        sys.exit(run_trigger_eval(args.provider, args.out, model=args.model))
    if args.provider:
        suite = args.suite or "repos"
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
            )
        )
    parser.error("choose one of --dry-run, --live-review, --trigger-eval --provider, or --provider")


if __name__ == "__main__":
    main()
