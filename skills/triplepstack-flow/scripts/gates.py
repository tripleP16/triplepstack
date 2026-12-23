"""Stage gate verification logic for triplepstack-flow."""
import math
import re
import shlex
import sys

from git_ops import (
    NOISE_FILE,
    SEVERITIES,
    TEST_FILE,
    TOPICS,
    base_commit,
    cached_tree,
    changed_files,
    chosen_stages,
    git,
    load,
    repo_root,
    settings,
    snapshot_tree,
    spots,
)
from tickets import names_ticket, ticket_gaps

SKIP_MARK = re.compile(
    r"\b(?:it|test|describe|suite|context)\.(?:skip|only|todo|fixme)\b|\b(?:xit|xtest|xdescribe|fit|fdescribe)\s*\("
    r"|@(?:pytest\.mark\.(?:skip|xfail)|unittest\.skip|Disabled|Ignore)\b|\bt\.Skip(?:Now|f)?\(|#\[ignore\]|\bskip:\s*true\b"
)
DUMMY_ASSERT = re.compile(
    r"\bassert\s+(?:True|1\s*==\s*1|0\s*==\s*0)\s*(?:#.*)?$|\bassertTrue\s*\(\s*True\s*\)|\bassertIsNotNone\s*\(\s*True\s*\)"
    r"|\bassertNotEqual\s*\(\s*1\s*,\s*2\s*\)"
    r"|\bexpect\s*\(\s*true\s*\)\s*\.\s*(?:toBe|toEqual|toStrictEqual)\s*\(\s*true\s*\)"
    r"|\bexpect\s*\(\s*1\s*\)\s*\.\s*(?:toBe|toEqual)\s*\(\s*1\s*\)"
)
PARAM_TEST = re.compile(
    r"@pytest\.mark\.parametrize\b|\b(?:test|it|describe)\.each\b|\bself\.subTest\s*\(|\[(?:InlineData|TestCase)\b|\bt\.Run\s*\(|\bfor\s+.*:=\s*range\b"
)
ASSERT_LINE = re.compile(
    r"assert|expect\(|should|\bt\.(?:Error|Fatal|Fail)|\b(?:require|assert)\.\w+\(|\bassert(?:_eq|_ne)?!|\bverify\("
)
NOOP_CMD = re.compile(
    r"^\s*(?:(?:(?:/usr)?/bin/)?true\b.*|:|exit\s+0\b.*|echo\b.*|printf\b.*)\s*$"
    r"|\|\|\s*(?:(?:(?:/usr)?/bin/)?true\b|:|exit\s+0\b|echo\b|printf\b)"
    r"|;\s*(?:(?:(?:/usr)?/bin/)?true\b|:|exit\s+0\b)\s*$"
    r"|^\s*python3?(?:\.\d+)?\s+(?:-\S+\s+)*-c\s+['\"]\s*(?:pass|\.\.\.|(?:sys\.)?exit\s*\(\s*0?\s*\))?\s*['\"]\s*$"
    r"|^\s*node\s+(?:-\S+\s+)*-e\s+['\"]\s*(?:process\.exit\s*\(\s*0?\s*\))?\s*;?\s*['\"]\s*$"
    r"|^\s*(?:ba|z|da)?sh\s+(?:-\S+\s+)*-c\s+['\"]\s*(?:(?:(?:/usr)?/bin/)?true|:|exit\s+0)\s*['\"]\s*$"
)
_WRAPPER_PREFIX = re.compile(r"^(?:[A-Za-z_]\w*=(?:'[^']*'|\"[^\"]*\"|\S+)\s+|(?:(?:/usr)?/bin/)?(?:env|command)\s+)+")
_TRIVIAL_PYTHON = re.compile(r"^\s*(?:pass|0|None|True|\.\.\.|(?:sys\.)?exit\s*\(\s*0?\s*\))?\s*$")


def is_noop_cmd(command):
    """Whether a recorded check command is a no-op stub (including chained or wrapped stubs)."""
    text = str(command or "").strip()
    if not text:
        return True
    stripped = _WRAPPER_PREFIX.sub("", text).strip()
    if NOOP_CMD.search(stripped):
        return True
    try:
        tokens = shlex.split(stripped)
    except ValueError:
        return False
    while tokens and (re.fullmatch(r"[A-Za-z_]\w*=.*", tokens[0]) or tokens[0] in ("env", "/usr/bin/env", "command")):
        tokens.pop(0)
    if not tokens:
        return True
    prog = tokens[0].rsplit("/", 1)[-1]
    if prog in ("sh", "bash", "zsh", "dash") and len(tokens) >= 3 and tokens[1] in ("-c", "-lc"):
        return is_noop_cmd(tokens[2])
    if prog in ("python", "python3") or re.fullmatch(r"python3\.\d+", prog):
        idx = 1
        while idx < len(tokens) and tokens[idx].startswith("-") and tokens[idx] != "-c":
            idx += 1
        if idx + 1 < len(tokens) and tokens[idx] == "-c":
            return bool(_TRIVIAL_PYTHON.fullmatch(tokens[idx + 1]))
    return False
# Output of a run that failed before any test could pass or fail: nothing collected, or the code did not load or build.
# Such a failure proves nothing about the bug or the break, so it never counts as a repro or a caught mutation.
# Patterns are anchored to the start of a line where a test's own failure message could repeat the words.
SETUP_ERROR = re.compile(
    r"\bno tests ran\b|\bcollected 0 items\b|^_* ?ERROR collecting\b|^Interrupted: \d+ errors? during collection"
    r"|^ERROR: (?:file or directory )?not found:|^INTERNALERROR>|^pytest: error: |^Ran 0 tests?\b|^NO TESTS RAN\b"
    r"|Failed to import test module:|^No tests found\b|^No test files found\b|\bTest suite failed to run\b"
    r"|\[(?:setup|build) failed\]$|^(?:SyntaxError|IndentationError|TabError): |\berror TS\d+:"
    r"|^\s*(?:Error: )?Cannot find module ['\"]|^Error: Failed to (?:resolve import|load url)\b|^error: could not compile\b"
    r"|^\S+: No module named [\w.]+$",
    re.M,
)
HTML_TAGS = set("""a abbr b blockquote br code dd del details div dl dt em h1 h2 h3 h4 h5 h6 hr i img ins kbd li mark ol p picture
    pre s samp small source span strong sub summary sup table tbody td th thead tr u ul var video""".split())


def setup_failure(code, output):
    """Whether a failed run failed before it could test anything."""
    return code not in (0, 124, 127) and bool(SETUP_ERROR.search(output))


def latest(runs, kind):
    return next((r for r in reversed(runs) if r["kind"] == kind), None)


def baseline_gaps(root, brief):
    """Detect unauthorized downgrades in brief.json relative to the immutable .flow/baseline.json written by flow start."""
    base_spec = load(root, "baseline.json", {})
    if not isinstance(base_spec, dict) or not base_spec:
        return []
    problems = []
    if base_spec.get("base") and brief.get("base") != base_spec["base"]:
        problems.append(f"brief.json changed 'base' from '{base_spec['base']}' to '{brief.get('base')}': restore it or run 'flow start' again")
    if base_spec.get("size") == "full" and brief.get("size") == "small":
        problems.append("brief.json downgraded 'size' from 'full' to 'small': restore 'full' or run 'flow start' again")
    if base_spec.get("kind") == "bug" and brief.get("kind") != "bug":
        problems.append(f"brief.json changed 'kind' from 'bug' to '{brief.get('kind')}': bugs require a failing repro")
    missing_checks = [c for c in base_spec.get("checks", []) if c not in (brief.get("checks") or [])]
    if missing_checks:
        problems.append(f"brief.json removed required check(s) {', '.join(missing_checks)} set at start")
    missing_risk = [r for r in base_spec.get("risk", []) if r not in (brief.get("risk") or [])]
    if missing_risk:
        problems.append(f"brief.json removed risk(s) {', '.join(missing_risk)} set at start")
    current_stages = set(chosen_stages(brief))
    missing_stages = [s for s in base_spec.get("stages", []) if s not in current_stages]
    if missing_stages:
        problems.append(f"brief.json removed stage(s) {', '.join(missing_stages)} set at start")
    current_tickets = {t.get("key") for t in brief.get("tickets", []) if isinstance(t, dict)}
    missing_tickets = [k for k in base_spec.get("tickets", []) if k not in current_tickets]
    if missing_tickets:
        problems.append(f"brief.json removed ticket(s) {', '.join(missing_tickets)} set at start")
    return problems


def gate_refine(root):
    brief = load(root, "brief.json")
    problems = baseline_gaps(root, brief) + ticket_gaps(root, brief)
    items = {i.get("topic"): i for i in brief.get("checklist", [])}
    for topic in TOPICS:
        if topic not in items:
            problems.append(f"checklist has no '{topic}'")
    for item in brief.get("checklist", []):
        name, status = item.get("topic"), item.get("status")
        if status not in ("known", "decided", "assumed"):
            problems.append(f"'{name}' is still {status or 'open'}: ask the user")
        elif status == "known" and not item.get("source"):
            problems.append(f"'{name}' is marked known without a source (file, doc or test)")
    if not brief.get("done_when"):
        problems.append("done_when is empty")
    return problems


def task_cycles(tasks):
    """Return task IDs participating in or blocked by a circular dependency."""
    left = [t for t in tasks if isinstance(t.get("id"), str) and t["id"].strip()]
    known = {t["id"] for t in left}
    done = set()
    while left:
        ready = next((t for t in left if (set(t.get("depends_on", [])) & known) <= done), None)
        if ready is None:
            return [t["id"] for t in left]
        left.remove(ready)
        done.add(ready["id"])
    return []


def gate_plan(root):
    brief, plan = load(root, "brief.json"), load(root, "plan.json")
    limit = settings(root)["max_parallel"]
    tasks, problems = plan.get("tasks", []), baseline_gaps(root, brief) + (gate_refine(root) if "refine" in chosen_stages(brief) else [])
    if not tasks:
        problems.append("plan has no tasks")
    ids, seen_ids = set(), set()
    for task in tasks:
        tid = task.get("id")
        if not isinstance(tid, str) or not tid.strip():
            problems.append("every task needs a non-empty string 'id'")
        elif tid in seen_ids:
            problems.append(f"duplicate task id '{tid}'")
        else:
            seen_ids.add(tid)
            ids.add(tid)
    groups = {}
    for task in tasks:
        name = task.get("id")
        for field in ("files", "check", "pr"):
            if not task.get(field):
                problems.append(f"{name} has no '{field}'")
        for dependency in task.get("depends_on", []):
            if dependency not in ids:
                problems.append(f"{name} depends on unknown task {dependency}")
        if task.get("parallel"):
            groups.setdefault(task["parallel"], []).append(task)
    cycle = task_cycles(tasks)
    if cycle:
        problems.append(f"circular task dependencies: {', '.join(cycle)}")
    for group, members in groups.items():
        if len(members) > limit:
            problems.append(f"parallel group {group} has {len(members)} tasks, the limit is {limit}")
        member_ids = {m["id"] for m in members}
        seen = {}
        for member in members:
            if member_ids & set(member.get("depends_on", [])):
                problems.append(f"{member['id']} depends on a task in its own parallel group")
            for path in list(member.get("files", [])) + list(member.get("contracts", [])):
                if path in seen:
                    problems.append(f"{member['id']} and {seen[path]} both touch {path}: run them one after the other")
                seen[path] = member["id"]
    if brief.get("risk"):
        if not brief.get("threats"):
            problems.append("risk is set but no threats are listed")
        for threat in brief.get("threats", []):
            if threat.get("task") not in ids or not threat.get("check"):
                problems.append(f"threat '{threat.get('threat')}' needs a task that handles it and a check that proves it")
    return problems


def weakened_tests(root, brief):
    allowed, problems = brief.get("test_changes", {}), []
    base, tree = base_commit(root, brief), snapshot_tree(root)
    status = git("diff", "--no-ext-diff", "--no-renames", "--name-status", base, tree, cwd=root)
    for line in status.splitlines():
        mark, path = line.split("\t", 1)
        if not TEST_FILE.search(path) or path in allowed:
            continue
        if mark == "D":
            problems.append(f"test file deleted: {path}. Restore it, or give the reason in brief.json test_changes")
            continue
        body = git("diff", "--no-ext-diff", "--unified=0", base, tree, "--", path, cwd=root).splitlines()
        added = [l[1:] for l in body if l.startswith("+") and not l.startswith("+++")]
        if any(SKIP_MARK.search(l) for l in added):
            problems.append(f"test skipped or isolated in {path}")
        if any(DUMMY_ASSERT.search(l) for l in added):
            problems.append(f"tautological dummy assertion added in {path}")
        if mark == "M":
            count = lambda sign: sum(1 for l in body if l.startswith(sign) and not l.startswith(sign * 3) and ASSERT_LINE.search(l))
            parameterized = any(PARAM_TEST.search(l) for l in added)
            if count("-") > count("+") and not parameterized:
                problems.append(f"{path} has fewer assertions than before. Give the reason in brief.json test_changes")
    return problems


def gate_proof(root):
    brief, runs, problems = load(root, "brief.json"), load(root, "proof.json", []), []
    problems += baseline_gaps(root, brief)
    cfg, tree, needed = settings(root), snapshot_tree(root), brief.get("checks", [])
    must_break = cfg["break_tests"] == "always" or cfg["break_tests"] == "full" and brief.get("size") != "small"
    if not needed:
        problems.append("brief.json has no 'checks': list the kinds this project needs, such as lint, types, test, build")
    test_run = None
    for kind in needed:
        run = latest(runs, kind)
        if not run:
            problems.append(f"no recorded {kind} run")
        elif is_noop_cmd(run.get("command")):
            problems.append(f"{kind} ran a no-op command '{run.get('command')}' (proof {run['n']}): run the real project check")
        elif run["exit"]:
            problems.append(f"{kind} failed (proof {run['n']})")
        elif run["tree"] != tree:
            problems.append(f"{kind} passed on older code (proof {run['n']}): run it again")
        elif kind == "test":
            test_run = run
    if brief.get("kind") == "bug":
        # "Before the fix" means on other code than now: the same command failing on the current code is only a flaky test.
        failing = [r for r in runs if r["kind"] == "repro" and r["exit"] not in (0, 124, 127) and r["tree"] != tree]
        real = [r for r in failing if not r.get("setup_error")]
        passing = [r for r in runs if r["kind"] == "repro" and r["exit"] == 0 and r["tree"] == tree]
        last = latest(runs, "repro")
        if last not in passing or not any(f["command"] == last["command"] for f in failing):
            problems.append("no repro: the same command must fail before the fix and pass on the current code")
        elif not any(f["command"] == last["command"] for f in real):
            problems.append("the repro only failed before testing anything (no tests collected, or an import or compile error): "
                            "write the test first, see it fail on the bug itself, then fix")
    broken = latest([r for r in runs if r["tree"] != tree], "mutation")
    first_current_test = next((r for r in runs if r["kind"] == "test" and r["exit"] == 0 and r["tree"] == tree), None)
    if broken and broken["exit"] == 0:
        problems.append(f"the tests did not notice the deliberate break (proof {broken['n']}): add the missing test, then break it again")
    elif broken and broken.get("setup_error"):
        problems.append(f"the deliberate break stopped the tests from running at all (proof {broken['n']}): flip a condition "
                        "so the code still loads, and run --kind mutation again")
    elif must_break and "test" in needed:
        if not broken or broken["exit"] in (124, 127):
            problems.append("the tests are not tested yet: break the most important new condition and run them with --kind mutation")
        elif test_run and broken.get("command") != test_run.get("command"):
            problems.append(f"mutation run (proof {broken['n']}) used a different command than the test run (proof {test_run['n']}): run the same test command")
        elif first_current_test and broken["n"] < first_current_test["n"]:
            problems.append(f"mutation run (proof {broken['n']}) is stale from earlier code: break a condition in the current code and run --kind mutation again")
    if brief.get("performance"):
        before, after = latest(runs, "perf-before"), latest(runs, "perf-after")
        if not before or not after:
            problems.append("performance target set, but perf-before or perf-after is missing")
        elif is_noop_cmd(before.get("command")) or is_noop_cmd(after.get("command")):
            problems.append("perf runs cannot use a no-op command: run the real benchmark command")
        elif before["exit"] or after["exit"]:
            problems.append("perf runs must exit 0 on both perf-before and perf-after")
        elif before["command"] != after["command"] or before["tree"] == after["tree"] or after["tree"] != tree:
            problems.append("perf runs must use the same command, on the old code and on the current code")
        elif before["value"] is None or after["value"] is None:
            problems.append("record the measured number with --value on both perf runs")
        elif isinstance(brief["performance"], dict) and isinstance(brief["performance"].get("target"), (int, float)):
            target = brief["performance"]["target"]
            higher = bool(brief["performance"].get("higher_is_better"))
            if (higher and after["value"] < target) or (not higher and after["value"] > target):
                problems.append(f"perf-after ({after['value']}) did not meet target ({target})")
    problems += weakened_tests(root, brief) + ticket_gaps(root, brief)
    if cfg["antipatterns"] == "must_fix":
        problems += [f"{h['file']}:{h['line']} {h['id']}: {h['say']} Fix it, or add \"{h['id']} {h['file']}\" to 'allowed' in the brief with the reason"
                     for h in spots(root, brief)[0]]
    if brief.get("size") == "small":
        lines = sum(a + r for p, a, r in changed_files(root, brief) if not TEST_FILE.search(p) and not NOISE_FILE.search(p))
        if lines > cfg["small_lines"]:
            problems.append(f"{lines} changed lines is not a small change: switch to the full flow")
        if brief.get("risk"):
            problems.append("a risky change is never small: switch to the full flow")
    return problems


def gate_fix(root, need_review=True):
    """Every finding is decided. need_review is False for a run without a review stage, whose findings come from an audit."""
    data, cfg, problems = load(root, "findings.json", {"reviews": [], "findings": []}), settings(root), []
    findings, reviews = data.get("findings", []), data.get("reviews", [])
    tree = snapshot_tree(root)
    if need_review and not reviews and not findings:
        problems.append("no review is recorded: run the review stage")
    for mode in ("review", "audit"):
        rounds = len({r["tree"] for r in reviews if r["mode"] == mode})
        if rounds > cfg["max_rounds"]:
            problems.append(f"{rounds} {mode} rounds, the limit is {cfg['max_rounds']}: stop and show the user what is left")
    review_rounds = len({r["tree"] for r in reviews if r["mode"] == "review"})
    for item in findings:
        name, severity, status = item.get("id"), item.get("severity"), item.get("status")
        if severity not in SEVERITIES:
            problems.append(f"{name} has unknown severity '{severity}'")
        if status not in ("open", "fixed", "rejected", "skipped"):
            problems.append(f"{name} has unknown status '{status}'")
        if status in ("fixed", "rejected", "skipped") and not str(item.get("note", "")).strip():
            problems.append(f"{name} is {status} without a note saying how it was proven")
        if status == "fixed" and item.get("tree") and item["tree"] == tree:
            problems.append(f"{name} is marked fixed, but no code changed since it was reported")
        elif status == "fixed" and item.get("tree") and item.get("marked_tree") and item["marked_tree"] == item["tree"]:
            problems.append(f"{name} was marked fixed before any code changed since it was reported")
        if (status == "fixed" and severity in ("blocker", "hard") and item.get("tree")
                and str(item.get("source", "")).startswith("review:") and review_rounds < cfg["max_rounds"]):
            reported_at = next(
                (idx for idx in range(len(reviews) - 1, -1, -1)
                 if reviews[idx].get("mode") == "review" and reviews[idx].get("tree") == item["tree"]),
                None,
            )
            later_reviews = reviews[reported_at + 1:] if reported_at is not None else reviews
            if not any(r.get("mode") == "review" and r.get("tree") != item["tree"] for r in later_reviews):
                problems.append(f"{name} [{severity}] was fixed without a follow-up review round on the changed code")
        if severity in cfg["must_fix"] and status in ("open", "skipped"):
            problems.append(f"{name} [{severity}] must be fixed, or rejected with proof that it is wrong: {item.get('claim')}")
        elif status == "open":
            problems.append(f"{name} [{severity}] has no decision yet")
    could = [i for i in findings if i.get("severity") == "could" and i.get("status") != "rejected"]
    need, fixed = math.ceil(round(cfg["could_share"] * len(could), 6)), sum(i.get("status") == "fixed" for i in could)
    if fixed < need:
        problems.append(f"{fixed} of {len(could)} 'could fix' items are done, at least {need} are needed. If fewer make sense, ask the user")
    return problems


def gate_done(root, brief):
    stages, problems = chosen_stages(brief), []
    if "proof" in stages:
        problems += gate_proof(root)
    if "review" in stages or "fix" in stages:
        problems += gate_fix(root)
    elif "audit" in stages or load(root, "findings.json", {"findings": []}).get("findings"):
        # An audit blocker, or any finding a reviewer recorded, must be decided even when the run has no fix stage.
        problems += gate_fix(root, need_review=False)
    return problems


def round_closed(root, tree, mode):
    """The code changed after the last allowed review/audit round, only to fix what that round found."""
    reviews = load(root, "findings.json", {"reviews": [], "findings": []})
    matched = [r for r in reviews.get("reviews", []) if r.get("mode") == mode]
    if not matched or any(r.get("tree") == tree for r in matched) or len({r.get("tree") for r in matched}) < settings(root)["max_rounds"]:
        return False
    last = matched[-1]["tree"]
    fixed = [
        f for f in reviews.get("findings", [])
        if f.get("tree") == last and str(f.get("source", "")).startswith(f"{mode}:") and f.get("status") == "fixed"
    ]
    return bool(fixed) and all(f.get("marked_tree") == tree for f in fixed)


def audit_round_closed(root, tree):
    return round_closed(root, tree, "audit")


def _proof_ref_number(text):
    """Extract an explicit proof run number if a done_when proof string cites a flow proof run."""
    s = str(text or "").strip()
    m = re.fullmatch(r"(?:proof[\s#-]*)?0*(\d+)(?:-[a-z0-9_-]+\.log)?", s, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"\bproof[\s#-]+0*(\d+)\b", s, re.I)
    return int(m.group(1)) if m else None


def gate_audit(root):
    brief = load(root, "brief.json")
    problems = baseline_gaps(root, brief) + gate_done(root, brief)
    runs = load(root, "proof.json", [])
    by_num = {r.get("n"): r for r in runs if isinstance(r, dict)}
    tree = snapshot_tree(root)
    passing_current_kinds = {
        r.get("kind") for r in runs
        if isinstance(r, dict) and r.get("exit") == 0 and r.get("tree") == tree and not is_noop_cmd(r.get("command"))
    }
    for item in brief.get("done_when", []):
        if not isinstance(item, dict) or not str(item.get("proof") or "").strip():
            problems.append(f"no proof linked to: {item.get('text') if isinstance(item, dict) else item}")
            continue
        ref = _proof_ref_number(item.get("proof"))
        if ref is not None:
            run = by_num.get(ref)
            if not run:
                problems.append(f"done_when '{item.get('text')}' cites proof {ref}, which does not exist in .flow/proof.json")
            elif is_noop_cmd(run.get("command")):
                problems.append(f"done_when '{item.get('text')}' cites proof {ref}, which ran a no-op command")
            elif run.get("exit") != 0:
                problems.append(f"done_when '{item.get('text')}' cites proof {ref}, which failed (exit {run.get('exit')})")
            elif run.get("tree") != tree and run.get("kind") not in passing_current_kinds:
                problems.append(f"done_when '{item.get('text')}' cites proof {ref} from older code with no passing {run.get('kind')} run on the current tree")
    audited = any(r["mode"] == "audit" and r["tree"] == tree for r in load(root, "findings.json", {"reviews": []}).get("reviews", []))
    if not audited and not audit_round_closed(root, tree):
        problems.append("no audit recorded for the current code")
    return problems


def has_blank(prose):
    """A template blank such as <what changed>, TBD, or a TODO line. HTML tags, generics like Promise<void>,
    inline code and prose that mentions a TODO are not blanks."""
    text = re.sub(r"`[^`\n]*`", " ", prose)
    if re.search(r"\bTBD\b|^\s*(?:[-*+]\s+|\d+[.)]\s+)?(?:\[ \]\s*)?TODO\b|\bTODO\s*:", text, re.M):
        return True
    for found in re.finditer(r"(?<![\w`])<([a-z][a-z -]*)>", text):
        inner = found.group(1).strip()
        if " " in inner or inner not in HTML_TAGS:
            return True
    return False


def gate_pr(root):
    brief, cfg = load(root, "brief.json"), settings(root)
    stages = chosen_stages(brief)
    problems = baseline_gaps(root, brief) + (gate_audit(root) if "audit" in stages else gate_done(root, brief))
    # When review ran without audit, catch post-review edits that bypassed another review round.
    if "review" in stages and "audit" not in stages:
        tree = snapshot_tree(root)
        reviews = load(root, "findings.json", {"reviews": [], "findings": []}).get("reviews", [])
        rev_runs = [r for r in reviews if r.get("mode") == "review"]
        if rev_runs and not any(r.get("tree") == tree for r in rev_runs) and not round_closed(root, tree, "review"):
            problems.append("code changed after the last review round without another review")
    problems += ticket_gaps(root, brief)
    bodies = sorted((root / ".flow").glob("pr*.md"))
    keys = [t["key"] for t in brief.get("tickets", [])]
    texts = [b.read_text(encoding="utf-8") for b in bodies]
    problems += [f"no PR text names the ticket {key}" for key in keys if bodies and not any(names_ticket(key, t) for t in texts)]
    if keys:
        problems += [f"{b.name} does not name its ticket" for b, t in zip(bodies, texts) if not any(names_ticket(k, t) for k in keys)]
    if not bodies:
        problems.append("write .flow/pr.md, or pr-1.md, pr-2.md and so on")
    for body, text in zip(bodies, texts):
        prose = re.sub(r"```.*?```|<!--.*?-->|!\[[^\]]*\]\([^)]*\)", " ", text, flags=re.S)
        words, diagrams = len(prose.split()), len(re.findall(r"```mermaid", text))
        if words > cfg["pr_words"]:
            problems.append(f"{body.name} has {words} words, the limit is {cfg['pr_words']}")
        if diagrams > cfg["pr_diagrams"]:
            problems.append(f"{body.name} has {diagrams} diagrams, the limit is {cfg['pr_diagrams']}")
        if has_blank(prose):
            problems.append(f"{body.name} still has a blank to fill")
    return problems


GATES = {"refine": gate_refine, "plan": gate_plan, "proof": gate_proof, "fix": gate_fix, "audit": gate_audit, "pr": gate_pr}


def cmd_check(args):
    root = repo_root()
    with cached_tree():
        problems = list(dict.fromkeys(GATES[args.gate](root)))
        if args.gate in ("refine", "plan"):
            settled = {i.get("topic") for i in load(root, "brief.json").get("checklist", []) if i.get("status") in ("known", "decided")}
            print(f"settled: {len(settled & set(TOPICS))} of {len(TOPICS)} topics, the rest are assumed or open")
        if args.gate == "proof":
            left, kept = spots(root, load(root, "brief.json"))
            for hit in kept:
                print(f"kept on purpose, so tell the user: {hit['file']}:{hit['line']} {hit['id']} ({hit['reason']})")
            for hit in left if settings(root)["antipatterns"] == "tell" else []:
                print(f"known antipatterns, so tell the user: {hit['file']}:{hit['line']} {hit['id']}: {hit['say']}")
        if args.gate == "pr":
            brief = load(root, "brief.json")
            left_out = [s for s in ("proof", "review", "audit") if s not in chosen_stages(brief)]
            for name, reason in (brief.get("dropped") or {}).items():
                print(f"ticket criterion {name} is not part of this change, so tell the user: {reason}")
            if left_out:
                print("left out by choice, so tell the user:", ", ".join(left_out))
            if brief.get("risk") and "review" in left_out:
                print("this change is risky and nobody reviewed it: say so clearly")
        if args.gate in ("audit", "pr"):
            tree = snapshot_tree(root)
            if audit_round_closed(root, tree):
                print("the fixes after the last audit round were proven by the checks but not audited again, so tell the user")
            elif args.gate == "pr" and round_closed(root, tree, "review"):
                print("the fixes after the last review round were proven by the checks but not reviewed again, so tell the user")
            reviews = load(root, "findings.json", {"reviews": []}).get("reviews", [])
            recorded = sorted({f"{r.get('mode')} by {r.get('reviewer')}" for r in reviews if r.get("via") == "recorded"})
            if recorded:
                print("handed in by the agent, not run by flow, so tell the user the script could not confirm them:", ", ".join(recorded))
    if problems:
        print(f"NOT READY: {args.gate}")
        print("\n".join(f"- {p}" for p in problems))
        sys.exit(1)
    print(f"READY: {args.gate}")
