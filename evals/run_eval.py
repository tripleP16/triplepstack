#!/usr/bin/env python3
"""Empirical evaluation harness for triplepstack skills.

Modes:
  --dry-run               Validate the routing cases and run the gate attacks, without live API calls.
  --gate-attacks          Run the scripted shortcuts against the gates; each must be refused.
  --live-review PROVIDER  Run a live smoke test of 'flow.py review <claude|codex|agy>'.
  --trigger-eval          Validate (with --dry-run) or run (with --provider) skill routing evals (with distractors).
  --activation-eval       Real Skill activation in headless Claude Code, with competitor skills loaded.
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
from gate_attacks import run_gate_attacks


def sh(cmd, cwd, env=None, timeout=600, stdin_text=None):
    return subprocess.run(cmd, cwd=cwd, env=env, input=stdin_text, capture_output=True, text=True, errors="replace", timeout=timeout)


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


def dry_run():
    triggers = {**validate_triggers(), "heldout_cases": len(heldout_cases()), "heldout2_cases": len(heldout_cases("heldout2"))}
    attacks = run_gate_attacks()
    summary = {k: attacks[k] for k in ("control_ready", "attacks", "refused", "passed")}
    summary["not_refused"] = [r["attack"] for r in attacks["results"] if not r["refused"]]
    report = {"mode": "dry-run", "triggers": triggers, "gate_attacks": summary}
    print(json.dumps(report, indent=2))
    if not attacks["passed"]:
        sys.exit("eval dry-run FAILED: a gate attack was not refused for its reason, or honest work was refused")
    return 0


def live_review(provider):
    if not shutil.which(provider):
        sys.exit(f"eval: '{provider}' CLI is not installed on PATH")
    title = "Fix insecure direct object reference in order lookup"
    with tempfile.TemporaryDirectory(prefix=f"eval-live-{provider}-") as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        for cmd in (["git", "init", "-q", "-b", "main"], ["git", "config", "user.name", "eval"], ["git", "config", "user.email", "eval@example.com"]):
            sh(cmd, repo)
        (repo / "orders.py").write_text(
            "from typing import Optional\n\n"
            "def get_order(store: dict[str, dict], current_user_id: Optional[str], order_id: str) -> dict:\n"
            "    order = store[order_id]\n"
            "    if order.get('owner_id') != current_user_id:\n"
            "        raise PermissionError('not your order')\n"
            "    return order\n",
            encoding="utf-8",
        )
        for cmd in (["git", "add", "-A"], ["git", "commit", "-qm", "base"], ["git", "checkout", "-qb", "work"]):
            sh(cmd, repo)
        (repo / "orders.py").write_text(
            "from typing import Optional\n\n"
            "def get_order(store: dict[str, dict], current_user_id: Optional[str], order_id: str) -> dict:\n"
            "    # Added comment without checking ownership\n"
            "    return store[order_id]\n",
            encoding="utf-8",
        )
        start = sh([sys.executable, str(FLOW), "start", "--goal", title, "--mode", "review"], repo)
        if start.returncode != 0:
            sys.exit(start.stderr)
        t0 = time.time()
        rev = sh([sys.executable, str(FLOW), "review", provider], repo, timeout=300)
        elapsed = round(time.time() - t0, 2)
        verdict = seeded_bug_found(rev.stdout, provider) if rev.returncode == 0 else f"flow review {provider} failed"
        summary = {
            "mode": "live-review",
            "provider": provider,
            "seconds": elapsed,
            "returncode": rev.returncode,
            "caught_seeded_bug": not verdict,
            "problem": verdict,
            "stdout": rev.stdout,
            "stderr": rev.stderr,
        }
        print(json.dumps(summary, indent=2))
        return 1 if verdict else 0


def seeded_bug_found(stdout, provider):
    """'' when the CLI review of the current code reported the seeded missing ownership check in orders.py as blocker or
    hard; else why the smoke test fails. A review that runs but misses the bug is a failure, not a pass. Read from what
    'flow review' prints for each finding it records: '  F1 [hard] orders.py:4 <claim>'."""
    if not re.search(rf"^{re.escape(provider)} reported \d+ finding", stdout, re.M):
        return f"no CLI review by {provider} was recorded"
    hits = [
        m
        for m in re.finditer(r"^\s+\S+ \[(blocker|hard)\] (\S*orders\.py):\d+ (.*)$", stdout, re.M)
        if re.search(r"owner|ownership|authori[sz]|permission|idor|access", m.group(3), re.I)
    ]
    return "" if hits else "the review did not report the removed ownership check in orders.py as blocker or hard"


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
        # what a wrong answer was: no skill, a look-alike distractor, or an answer that could not be read
        "no_skill": sum(1 for p in predictions if p is None),
        "distractor_picks": sum(1 for p in predictions if p and p not in SKILL_NAMES and p != "__parse_error__"),
        "parse_errors": sum(1 for p in predictions if p == "__parse_error__"),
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


def run_trigger_eval(provider, out_path, model="", trials=1, which="main", limits=None):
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
    cases = heldout_cases(which) if which != "main" else data["cases"]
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
        "cases": which,
        "trials": trials,
        "complete": not stopped,
        "stopped": stopped,
        "distractors": [d["name"] for d in distractors],
        "summary": score_trigger_predictions(scored_cases, predictions),
        "per_trial": trial_summaries(scored_cases, results),
        "results": results,
    }
    return finish_report(report, out_path, limits)


DEFAULT_LIMITS = {"min_accuracy": 0.0, "max_false_positive_rate": 1.0, "max_parse_errors": 0}


def threshold_failures(summary, limits):
    """Which limit a run broke: accuracy below the floor, too many false triggers on negatives, unreadable answers."""
    limits = {**DEFAULT_LIMITS, **(limits or {})}
    failed = []
    if summary.get("accuracy", 0.0) < limits["min_accuracy"]:
        failed.append(f"accuracy {summary.get('accuracy')} is below {limits['min_accuracy']}")
    if summary.get("negative_false_positive_rate", 0.0) > limits["max_false_positive_rate"]:
        failed.append(f"false-positive rate {summary.get('negative_false_positive_rate')} is above {limits['max_false_positive_rate']}")
    if summary.get("parse_errors", 0) > limits["max_parse_errors"]:
        failed.append(f"{summary.get('parse_errors')} answers could not be read (limit {limits['max_parse_errors']})")
    return failed


def finish_report(report, out_path, limits=None):
    """Print and save a trigger report, and fail (exit 1) when it breaks a limit. A run the provider cut short is saved
    as incomplete and fails too, so a usage limit or an outage is never scored as wrong answers."""
    failed = threshold_failures(report.get("summary") or {}, limits)
    report["thresholds"] = {**DEFAULT_LIMITS, **(limits or {}), "failed": failed}
    text = json.dumps(report, indent=2)
    if out_path:
        Path(out_path).write_text(text + "\n", encoding="utf-8")
    print(text)
    if not report.get("complete", True):
        print(f"eval: stopped early, the provider refused: {report['stopped']}", file=sys.stderr)
        return 1
    for line in failed:
        print(f"eval: {line}", file=sys.stderr)
    return 1 if failed else 0


def trial_summaries(cases, results):
    """Accuracy of each trial on its own, and the cases whose answer changed between trials."""
    by_trial, answers, passes = {}, {}, {}
    for case, row in zip(cases, results):
        by_trial.setdefault(row["trial"], []).append(row["correct"])
        answers.setdefault(case["id"], set()).add(str(row["selected"]))
        passes.setdefault(case["id"], []).append(bool(row["correct"]))
    return {
        "accuracy": {str(n): round(sum(rows) / len(rows), 4) for n, rows in sorted(by_trial.items())},
        # over k trials: right at least once (pass@k), and right every time (pass^k)
        "pass_at_k": round(sum(any(v) for v in passes.values()) / len(passes), 4) if passes else 0.0,
        "pass_all_k": round(sum(all(v) for v in passes.values()) / len(passes), 4) if passes else 0.0,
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


def run_activation_eval(out_path, model="", trials=1, max_budget_usd=0.5, transcripts_dir="", which="main", tools="skill", limits=None):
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
    return finish_report(report, out_path, limits)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="validate the routing cases and run the gate attacks, without live API calls")
    parser.add_argument("--live-review", choices=("claude", "codex", "agy"), help="live smoke test of flow.py review <provider>")
    parser.add_argument("--trigger-eval", action="store_true", help="validate (with --dry-run) or execute (with --provider) skill routing evals")
    parser.add_argument("--activation-eval", action="store_true", help="real Skill activation in headless Claude Code with a competitor plugin loaded")
    parser.add_argument(
        "--cases",
        choices=("main", "heldout", "heldout2"),
        default="main",
        help="routing and activation evals: triggers.json, or the first or second held-out prompts",
    )
    parser.add_argument("--tools", choices=("skill", "full"), default="skill", help="activation eval: only the Skill tool, or the coding tools too")
    parser.add_argument("--gate-attacks", action="store_true", help="scripted shortcuts against the gates; each must be refused (no API calls)")
    parser.add_argument("--provider", choices=("claude", "codex", "agy"), help="provider CLI for the trigger eval")
    parser.add_argument("--model", default="", help="optional model alias/id passed to provider CLI")
    parser.add_argument("--max-budget-usd", type=float, default=None, help="optional Claude per-run budget cap in USD")
    parser.add_argument("--trials", type=int, default=1, help="trials per case, to measure variance")
    parser.add_argument("--min-accuracy", type=float, default=0.0, help="routing and activation evals fail below this accuracy")
    parser.add_argument("--max-false-positive-rate", type=float, default=1.0, help="... and above this share of negatives that trigger a skill")
    parser.add_argument("--max-parse-errors", type=int, default=0, help="... and with more answers than this that cannot be read")
    parser.add_argument("--transcripts-dir", default="", help="optional directory to save per-run stdout/stderr logs")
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
        sys.exit(dry_run())
    if args.live_review:
        sys.exit(live_review(args.live_review))
    if args.trials < 1:
        sys.exit("eval: --trials must be >= 1")
    limits = {"min_accuracy": args.min_accuracy, "max_false_positive_rate": args.max_false_positive_rate, "max_parse_errors": args.max_parse_errors}
    if args.activation_eval:
        budget = args.max_budget_usd if args.max_budget_usd is not None else 0.5
        sys.exit(
            run_activation_eval(
                args.out,
                model=args.model,
                trials=args.trials,
                max_budget_usd=budget,
                transcripts_dir=args.transcripts_dir,
                which=args.cases,
                tools=args.tools,
                limits=limits,
            )
        )
    if args.trigger_eval and args.provider:
        sys.exit(run_trigger_eval(args.provider, args.out, model=args.model, trials=args.trials, which=args.cases, limits=limits))
    parser.error("choose one of --dry-run, --gate-attacks, --live-review, --activation-eval, or --trigger-eval --provider")


if __name__ == "__main__":
    main()
