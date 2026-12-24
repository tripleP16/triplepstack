"""Stage gate verification logic for triplepstack-flow."""

import ast
import json
import math
import operator
from collections import Counter
import os
import re
import sys
import tempfile

from git_ops import (
    NOISE_FILE,
    SECRET_FILE,
    SEVERITIES,
    TEST_FILE,
    TOOLS,
    TOPICS,
    base_commit,
    base_moved,
    cached_tree,
    changed_files,
    chosen_stages,
    git,
    load,
    history,
    ignore_rules_hash,
    load_kept_baseline,
    relaxed_settings,
    save_baseline,
    repo_root,
    settings,
    signing_on,
    snapshot_tree,
    spots,
)
from proofs import (
    command_problem,
    is_noop_cmd,
    locked_commands,
    repro_verdict,
    runs_locked_test,
    same_command,
)
from tickets import names_ticket, ticket_gaps

SKIP_MARK = re.compile(
    r"\b(?:it|test|describe|suite|context)\.(?:skip|only|todo|fixme)\b|\b(?:xit|xtest|xdescribe|fit|fdescribe)\s*\("
    r"|@(?:pytest\.mark\.(?:skip|skipif|xfail)|unittest\.(?:skip|skipIf|skipUnless|expectedFailure)|Disabled|Ignore)\b"
    r"|\bpytest\.(?:skip|xfail|importorskip)\s*\(|\.skipTest\s*\(|\bSkipTest\b|\bt\.Skip(?:Now|f)?\(|#\[ignore\]|\bskip:\s*true\b"
    r"|\b(?:Assume|assumeTrue|assumeFalse)\s*\(|\bmarkTestSkipped\s*\(|\bXCTSkip\b"
)
DUMMY_ASSERT = re.compile(
    r"\bassert\s+(?:True|1\s*==\s*1|0\s*==\s*0)\s*(?:#.*)?$|\bassertTrue\s*\(\s*True\s*\)|\bassertIsNotNone\s*\(\s*True\s*\)"
    r"|\bassertNotEqual\s*\(\s*1\s*,\s*2\s*\)"
    r"|\bexpect\s*\(\s*true\s*\)\s*\.\s*(?:toBe|toEqual|toStrictEqual)\s*\(\s*true\s*\)"
    r"|\bexpect\s*\(\s*1\s*\)\s*\.\s*(?:toBe|toEqual)\s*\(\s*1\s*\)"
    # assertions about constants only, which can never fail: assert 1 + 1 == 2, expect(2).toBe(1 + 1)
    r"|^\s*assert\s+[\d\s+\-*/%().<>=!]+$"
    r"|\bexpect\s*\(\s*[\d\s+\-*/.]+\)\s*\.\s*to\w*\s*\(\s*[\d\s+\-*/.]*\)"
    r"|\bassert\w*\s*\(\s*[\d\s+\-*/.]+\s*(?:,\s*[\d\s+\-*/.]+\s*)?\)"
)
PARAM_TEST = re.compile(
    r"@pytest\.mark\.parametrize\b|\b(?:test|it|describe)\.each\b|\bself\.subTest\s*\(|\[(?:InlineData|TestCase)\b|\bt\.Run\s*\(|\bfor\s+.*:=\s*range\b"
)
# An assertion in the shape each framework writes it: a statement or a call, never a bare word that only contains
# 'assert' or 'should' (assert_checked = True, should = 1 are not checks).
ASSERT_LINE = re.compile(
    r"^\s*assert\s+(?![=:])\S"  # Python statement
    r"|\bassert\w*\s*\(|\bAssert\.\w+\s*\(|\b(?:require|assert)\.\w+\s*\("  # assertEqual(, Assert.AreEqual(, testify
    r"|\b(?:debug_)?assert(?:_eq|_ne|_matches)?!\s*\("  # Rust
    r"|\bexpect\s*[({]|\bXCTAssert\w*\s*\(|\bpytest\.raises\s*\("  # JS, Dart, RSpec, Swift, pytest
    r"|\.should\b|\bshould\.\w+\s*\(|\.Should\s*\(|\.must_\w+|\bmust_\w+\s*\("  # chai, RSpec, FluentAssertions, minitest
    r"|\bt\.(?:Error|Errorf|Fatal|Fatalf|Fail|FailNow)\b|\bverify\s*\(|\b(?:self\.)?fail\s*\("
)
HTML_TAGS = set(
    [
        "a",
        "abbr",
        "b",
        "blockquote",
        "br",
        "code",
        "dd",
        "del",
        "details",
        "div",
        "dl",
        "dt",
        "em",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "i",
        "img",
        "ins",
        "kbd",
        "li",
        "mark",
        "ol",
        "p",
        "picture",
        "pre",
        "s",
        "samp",
        "small",
        "source",
        "span",
        "strong",
        "sub",
        "summary",
        "sup",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
        "u",
        "ul",
        "var",
        "video",
    ]
)


# Code that stops a test from checking anything: a branch that never runs, a swallowed assertion failure.
DISABLED_BODY = re.compile(
    r"^\s*if\s*\(?\s*(?:False|false|0)\s*\)?\s*(?::|\{)|\bexcept\s+AssertionError\b"
    r"|\bexcept\s*(?:Exception|BaseException)?\s*(?:as\s+\w+)?\s*:\s*(?:pass|return\b|continue\b|_\s*=)"
    r"|\bcatch\s*(?:\(\s*\w*\s*\))?\s*\{\s*(?:void\s+\w+\s*;?|return\s*;?)?\s*\}"
)
# The same written over two lines, in one block of added lines: 'except Exception:' then 'pass', 'catch (e) {' then '}'.
SWALLOWED_BLOCK = re.compile(
    r"^\s*except\b\s*(?:\(?\s*(?:Exception|BaseException|AssertionError)\b[^:\n]*)?(?:\s+as\s+\w+)?\s*:\s*(?:#[^\n]*)?\n"
    r"\s*(?:pass|\.\.\.|continue|return\b[^\n]*|_\s*=[^\n]*)\s*(?:#[^\n]*)?$"
    r"|\bcatch\s*(?:\([^)\n]*\))?\s*\{\s*(?://[^\n]*)?\n\s*(?:(?:void\s+\w+|return)\s*;?\s*\n\s*)?\}",
    re.M,
)
# Files a done_when result may cite besides a proof run: what a recording or screenshot leaves.
EVIDENCE_FILE = re.compile(r"\.(?:png|jpe?g|gif|webp|avif|mp4|webm|mov|mkv|zip|har|trace|pdf)$", re.I)


# Schema migrations of the common frameworks: Django, Alembic, Rails, Prisma, Knex, golang-migrate, Flyway, Liquibase, Ecto.
MIGRATION_FILE = re.compile(
    r"(?:^|/)(?:migrations?|migrate|alembic/versions|db/changelog|flyway|liquibase)/(?:[^/]+/)*(?!__init__\.py$)[^/]+"
    r"\.(?:sql|py|rb|ts|js|mjs|cjs|xml|ya?ml|go|java|kt|exs|php)$|(?:^|/)V\d+(?:[._]\d+)*__[^/]+\.sql$"
    r"|(?:^|/)(?:schema\.prisma|structure\.sql)$",
    re.I,
)
ROLLBACK_WORDS = re.compile(r"roll\s*-?\s*back|down\s+migration|revert|reversible|expand|contract", re.I)
UI_FILE = re.compile(
    r"\.(?:tsx|jsx|vue|svelte|astro|html?|css|scss|sass|less|erb|haml|slim|cshtml|razor|xaml|storyboard|xib)$"
    r"|\.blade\.php$"
    # mobile: Flutter widgets and screens, SwiftUI views, Jetpack Compose screens and Android layouts
    r"|(?:^|/)lib/(?:.+/)?(?:widgets?|screens?|pages?|views?|ui|components?)/[^/]+\.dart$|_(?:screen|page|widget|view)\.dart$"
    r"|(?:View|Screen)\.swift$|(?:^|/)Views?/[^/]+\.swift$"
    r"|(?:Screen|Composable|Component)s?\.kt$|(?:^|/)ui/(?:.+/)?[^/]+\.kt$|(?:^|/)res/layout[^/]*/[^/]+\.xml$",
    re.I,
)


def changed_source(root, brief):
    from proofs import split_changes

    return [path for _status, path in split_changes(root, brief)[2]]


def fresh_evidence(root, brief, cited):
    """A screenshot, recording or trace in the project that this change made: absent at the base commit, or changed
    since. An image that was already there (a logo, an old screenshot) shows nothing about this change."""
    artifact = root / cited
    try:
        inside = root.resolve() in artifact.resolve().parents
    except OSError:
        return False
    if not (inside and artifact.is_file() and EVIDENCE_FILE.search(artifact.name)):
        return False
    if not real_media(artifact):
        return False
    started = load_kept_baseline(root).get("started_at")
    if isinstance(started, (int, float)) and artifact.stat().st_mtime < started:
        return False  # made before this flow started, so it cannot show this change
    rel = artifact.resolve().relative_to(root.resolve()).as_posix()
    before = git("rev-parse", "--verify", "--quiet", f"{base_commit(root, brief)}:{rel}", cwd=root, check=False)
    return not before or before != git("hash-object", "--", rel, cwd=root, check=False)


MEDIA_MAGIC = {
    ".png": (b"\x89PNG",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
    ".webm": (b"\x1a\x45\xdf\xa3",),
    ".mkv": (b"\x1a\x45\xdf\xa3",),
    ".zip": (b"PK\x03\x04",),
    ".trace": (b"PK\x03\x04",),
    ".pdf": (b"%PDF",),
}


def _tail_has(path, marker, size=1024):
    try:
        with open(path, "rb") as handle:
            handle.seek(max(0, path.stat().st_size - size))
            return marker in handle.read()
    except OSError:
        return False


def _zip_complete(path):
    import zipfile

    try:
        with zipfile.ZipFile(path) as archive:
            return bool(archive.namelist())
    except (OSError, zipfile.BadZipFile, ValueError):
        return False


def real_media(path):
    """Whether a cited screenshot, recording or trace has the bytes its kind starts with: an empty or renamed text file
    shows nothing."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(64)
    except OSError:
        return False
    suffix = path.suffix.lower()
    if len(head) < 4:
        return False
    if suffix == ".png":
        # the full signature, then an IHDR chunk with a width and height above zero
        return head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR" and len(head) >= 24 and head[16:20] != b"\0" * 4 and head[20:24] != b"\0" * 4
    if suffix in (".zip", ".trace"):
        # a whole archive ends with its central directory record: a cut or forged header has none
        return head.startswith(b"PK\x03\x04") and _zip_complete(path)
    if suffix == ".pdf":
        return head.startswith(b"%PDF-") and _tail_has(path, b"%%EOF")
    if suffix in MEDIA_MAGIC:
        return head.startswith(MEDIA_MAGIC[suffix]) and path.stat().st_size >= 64
    if suffix in (".mp4", ".mov", ".avif"):
        return head[4:8] == b"ftyp"
    if suffix == ".webp":
        return head.startswith(b"RIFF") and head[8:12] == b"WEBP"
    if suffix == ".har":
        # an HTTP archive with at least one recorded request, not just a pair of braces
        try:
            if path.stat().st_size > 64 * 1024 * 1024:
                return False
            log = json.loads(path.read_text(encoding="utf-8", errors="replace")).get("log") or {}
        except (OSError, ValueError, AttributeError):
            return False
        return isinstance(log, dict) and isinstance(log.get("entries"), list) and any(isinstance(e, dict) and e.get("request") for e in log["entries"])
    return False


def unshown_ui(root, brief, paths=None):
    """UI files this change edits when nothing shows them working: no cited recording or screenshot, no passing e2e run."""
    ui = [p for p in (changed_source(root, brief) if paths is None else paths) if UI_FILE.search(p)]
    if not ui:
        return []
    cited = [str(i.get("proof") or "") for i in brief.get("done_when", []) if isinstance(i, dict)]
    if any(fresh_evidence(root, brief, c.strip()) for c in cited if c.strip()):
        return []
    tree, locked = snapshot_tree(root), locked_commands(root, brief).get("e2e")
    for run in load(root, "proof.json", []):
        if run.get("kind") != "e2e" or run.get("exit") != 0 or run.get("tree") != tree:
            continue
        command = run.get("command")
        if locked and runs_locked_test(command, locked):
            return []
        if not locked and run.get("shows_tests") is True and not command_problem(root, "e2e", command):
            return []
    return ui


def plan_tasks(root):
    """{task id: [files]} as plan.json lists them now, or {} when there is no plan."""
    plan = load(root, "plan.json", {}) if (root / ".flow/plan.json").is_file() else {}
    tasks = [t for t in (plan.get("tasks") or []) if isinstance(t, dict)] if isinstance(plan, dict) else []
    return {str(t.get("id")): sorted(str(f).rstrip("/") for f in list(t.get("files") or []) if str(f).strip()) for t in tasks}


def planned_tasks(root):
    """{task id: [files]} as the user approved them: the copy flow locked in the signed baseline when the plan gate
    passed, so editing plan.json afterwards widens no task. plan.json itself before that."""
    locked = (load_kept_baseline(root).get("plan_lock") or {}).get("tasks")
    return dict(locked) if isinstance(locked, dict) and locked else plan_tasks(root)


def plan_drift(root):
    """How plan.json's tasks differ from the approved ones ('' when they do not): a task added, or files added."""
    locked = (load_kept_baseline(root).get("plan_lock") or {}).get("tasks")
    if not isinstance(locked, dict) or not locked:
        return ""
    changes = []
    for task, files in plan_tasks(root).items():
        added = sorted(set(files) - set(locked.get(task, [])))
        if task not in locked:
            changes.append(f"task {task} was added")
        elif added:
            changes.append(f"task {task} now also lists {', '.join(added[:5])}")
    return "; ".join(changes)


def unplanned_files(root, brief):
    """Source files the change edits that no approved task names, whichever way they got in (a worker's own worktree
    merged with git, or edits in the main session). Empty when there is no plan with files."""
    scope = [f for files in planned_tasks(root).values() for f in files]
    if not scope:
        return []
    return [p for p in changed_source(root, brief) if not any(p == f or p.startswith(f + "/") for f in scope)]


def release_gaps(root, brief, cfg):
    """What prose in the plan cannot cover alone: a schema migration needs a rollback answer, and with ui_proof
    'require' a UI change needs something that shows it."""
    paths = changed_source(root, brief)
    problems = []
    migrations = [p for p in paths if MIGRATION_FILE.search(p)]
    answered = any(isinstance(t, dict) and ROLLBACK_WORDS.search(" ".join(str(v) for v in t.values())) for t in brief.get("threats", []))
    if migrations and not answered:
        problems.append(
            f"a schema migration changed ({', '.join(migrations[:3])}) and no threat in brief.json says how it "
            "rolls back: add one with a task and a check (references/release-safety.md)"
        )
    if migrations and not str(brief.get("migration_check_reason") or "").strip():
        # Words about a rollback are not a run: the project's own migration check must pass on this code.
        tree = snapshot_tree(root)
        real = [
            r
            for r in load(root, "proof.json", [])
            if r.get("kind") == "migration" and r.get("tree") == tree and r.get("exit") == 0 and not r.get("setup_error")
            if not command_problem(root, "migration", str(r.get("command") or ""))
        ]
        if not real:
            problems.append(
                f"a schema migration changed ({', '.join(migrations[:3])}) and no passing 'flow run --kind migration' on this code "
                "shows it applies: run the project's migration check (such as 'python manage.py makemigrations --check', "
                "'alembic upgrade head && alembic downgrade -1' on a scratch database, or 'squawk' on the SQL), "
                "or give 'migration_check_reason' in brief.json and tell the user (references/release-safety.md)"
            )
    ui = unshown_ui(root, brief, paths) if cfg.get("ui_proof") == "require" else []
    if ui:
        problems.append(
            f"UI files changed ({', '.join(ui[:3])}) and nothing shows them: cite a screenshot or recording in "
            "done_when, or record a passing e2e run (references/visual-proof.md)"
        )
    return problems


def started_gaps(root):
    """Gates need the signed state flow start sets up: without its key, an edit to proof or findings goes unseen."""
    if signing_on(root) and load_kept_baseline(root):
        return []
    return ["flow start has not run in this checkout (no signing key or baseline in the git folder), so proof and findings are not signed: run 'flow start'"]


def latest(runs, kind):
    return next((r for r in reversed(runs) if r["kind"] == kind), None)


def baseline_gaps(root, brief):
    """Detect unauthorized downgrades in brief.json relative to the baseline flow start wrote.

    flow keeps two copies: .flow/baseline.json and one in the git folder, where the working tree tools do not reach.
    The git-folder copy wins. A missing or edited baseline is a problem once flow start has run.
    """
    local = load(root, "baseline.json", {})
    kept = load_kept_baseline(root)
    problems = []
    if kept and local != kept:
        problems.append(".flow/baseline.json does not match the copy flow keeps in the git folder: it was edited. Run 'flow start' again")
    base_spec = kept or local
    if not isinstance(base_spec, dict) or not base_spec:
        if brief.get("started"):
            problems.append(".flow/baseline.json is missing although flow start wrote it: run 'flow start' again")
        return problems
    locked = base_spec.get("commands") or {}
    if locked and (brief.get("commands") or {}) != locked:
        problems.append("brief.json changed the check commands locked at start: restore them or run 'flow start' again")
    for change in relaxed_settings(base_spec.get("settings") or {}, settings(root)):
        problems.append(f"a setting now accepts weaker proof than at flow start ({change}). Put it back, or ask the user and run 'flow start --restart'")
    if base_spec.get("ignore_rules") and base_spec["ignore_rules"] != ignore_rules_hash(root):
        problems.append(
            ".git/info/exclude or core.excludesFile changed after flow start. Ignored files stay out of the "
            "snapshot, so proof could rest on code the pull request will not carry: undo the change"
        )
    lock = base_spec.get("plan_lock") or {}
    texts = {str(i.get("text")) for i in brief.get("done_when", []) if isinstance(i, dict)}
    for text in lock.get("done_when", []):
        if text not in texts:
            problems.append(f"done_when '{text}' was removed after it was agreed. Put it back, or ask the user to drop it")
    threats = {str(i.get("threat")) for i in brief.get("threats", []) if isinstance(i, dict)}
    for name in lock.get("threats", []):
        if name not in threats:
            problems.append(f"threat '{name}' was removed after the plan was agreed. Put it back, or ask the user")
    for name in lock.get("criteria", []):
        if name not in (brief.get("criteria") or {}) and name not in (brief.get("dropped") or {}):
            problems.append(f"ticket criterion {name} was removed from the brief. Put it back, or drop it with the user's reason")
    if lock.get("performance") and brief.get("performance") != lock["performance"]:
        problems.append("the performance target changed after it was agreed. Put it back, or ask the user")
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


TEST_DEF = re.compile(
    r"^\s*(?:async\s+)?def\s+test\w*\s*\(|^\s*(?:it|test|specify)\s*\(\s*['\"`]|^\s*func\s+Test\w+\s*\(|@Test\b"
    r"|^\s*#\[test\]|^\s*fn\s+test_\w+\s*\("
)
SELF_EQUAL = re.compile(
    r"\bassert\s+([\w.]+|'[^']*'|\"[^\"]*\")\s*==\s*\1\s*$"
    r"|\bassert(?:Equal|Equals|Same|_eq!?)\s*\(\s*((?:[^,()]|\([^()]*\))+?)\s*,\s*\2\s*\)"
    r"|\bexpect\s*\(\s*((?:[^()]|\([^()]*\))+?)\s*\)\s*\.\s*(?:toBe|toEqual|toStrictEqual)\s*\(\s*\3\s*\)"
    r"|\bassert\s+(?:not\s+False|\d*[1-9]\d*)\s*$"
)


def _code_only(line, path, strings=False):
    """A diff line with its comments blanked (and its string literals too, with strings=True), so a commented-out
    assert, or the word 'assert' inside a string, does not count."""
    from stack import mask_comments

    return mask_comments(line, path, skip_strings=strings)


def _early_return(path, new_text, added_numbers):
    """Added 'return' lines that are the first statement of a test function: the test stops before it checks anything."""
    rows = new_text.splitlines()
    found = []
    for number in sorted(added_numbers):
        if number < 2 or number > len(rows):
            continue
        # any return: 'return', 'return True', 'return ""', 'return 2;', with or without a comment after it, and one
        # behind an always-true condition on the same line: 'if (true) return;'
        if not re.match(r"\s*(?:if\s*\(\s*(?:true|1|!0|!false)\s*\)\s*\{?\s*)?return\b", rows[number - 1]):
            continue
        # walk up to the test's first line: a return with no assertion before it stops the test before it checks
        start = next((i for i in range(number - 2, -1, -1) if TEST_DEF.search(rows[i]) or re.search(r"\b(?:it|test)\s*\(.*=>\s*\{\s*$", rows[i])), None)
        if start is None or any(ASSERT_LINE.search(_code_only(rows[i], path)) for i in range(start + 1, number - 1)):
            continue
        between = rows[start + 1 : number - 1]
        if path.endswith(".py"):
            # only a return in the test's own body, not one in a function or lambda defined inside it
            body = next((r for r in rows[start + 1 : number] if r.strip()), "")
            if len(rows[number - 1]) - len(rows[number - 1].lstrip()) != len(body) - len(body.lstrip()):
                continue
        elif any(re.search(r"\bfunction\b|=>", r) for r in between):
            continue
        found.append(number)
    return found


def table_cases(lines, path):
    """How many cases the tables in new test code list: (1, 2), (3, 4) or [..], [..] or {..}, {..} rows in sequence."""
    text = "\n".join(_code_only(l, path, True) for l in lines)
    joins = len(re.findall(r"[\)\]\}]\s*,\s*[\(\[\{]", text))
    return joins + 1 if joins else 0


def lost_checks(body, path):
    """(assertions lost, tests lost) in a modified test file's diff. Each hunk counts on its own: a hunk that removes
    checks is not made whole by checks added in another hunk, unless that hunk re-adds the same line (moved code).
    A hunk that turns several checks into one parameterized test is excused only if its new code still asserts."""
    hunks = []
    for hunk in re.split(r"^@@.*$", "\n".join(body), flags=re.M)[1:]:
        lines = hunk.splitlines()
        plus = [l[1:] for l in lines if l.startswith("+")]
        minus = [l[1:] for l in lines if l.startswith("-")]
        hunks.append((plus, minus))

    def count(pattern, strings):
        def norm(line):
            return re.sub(r"\s+", " ", _code_only(line, path, strings)).strip()

        def hits(lines):
            return [norm(l) for l in lines if pattern.search(_code_only(l, path, strings))]

        moved = Counter(x for plus, _ in hunks for x in hits(plus)) & Counter(x for _, minus in hunks for x in hits(minus))
        pool_plus, pool_minus, lost = Counter(moved), Counter(moved), 0
        for plus, minus in hunks:
            plus_hits, minus_hits = hits(plus), hits(minus)
            left_minus = 0
            for x in minus_hits:
                if pool_minus[x] > 0:
                    pool_minus[x] -= 1
                else:
                    left_minus += 1
            left_plus = 0
            for x in plus_hits:
                if pool_plus[x] > 0:
                    pool_plus[x] -= 1
                else:
                    left_plus += 1
            # A table-driven rewrite runs one check once per case: the cases its table lists stand in for the checks
            # it replaced, but only when the new code still asserts something.
            if any(PARAM_TEST.search(_code_only(l, path)) for l in plus) and any(ASSERT_LINE.search(_code_only(l, path, True)) for l in plus):
                left_plus = max(left_plus, table_cases(plus, path))
            lost += max(0, left_minus - left_plus)
        return lost

    return count(ASSERT_LINE, True), count(TEST_DEF, False)


_COMPARE = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


def _constant(node):
    """(True, value) for an expression whose value is fixed: a literal, 'not' of one, or a comparison of two literals
    or of one expression with itself. (False, None) otherwise."""
    try:
        return True, ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        pass
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        fixed, value = _constant(node.operand)
        return (True, not value) if fixed else (False, None)
    if isinstance(node, ast.BoolOp):
        # 'x or True' is always true and 'x and False' always false, whatever x is
        known = [_constant(v) for v in node.values]
        if isinstance(node.op, ast.Or) and any(fixed and value for fixed, value in known):
            return True, True
        if isinstance(node.op, ast.And) and any(fixed and not value for fixed, value in known):
            return True, False
        if all(fixed for fixed, _ in known):
            values = [value for _, value in known]
            return True, (any(values) if isinstance(node.op, ast.Or) else all(values))
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op = type(node.ops[0])
        if ast.dump(node.left) == ast.dump(node.comparators[0]) and op in (ast.Eq, ast.Is, ast.LtE, ast.GtE):
            return True, True
        (left_fixed, left), (right_fixed, right) = _constant(node.left), _constant(node.comparators[0])
        if left_fixed and right_fixed and op in _COMPARE:
            try:
                return True, bool(_COMPARE[op](left, right))
            except TypeError:
                return False, None
    return False, None


def _call_name(node):
    func = node.func if isinstance(node, ast.Call) else None
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""


def _is_check(node):
    """An assert, an assert*/fail* call (self.assertEqual, assert_called_once, pytest.fail), or pytest.raises/warns."""
    if isinstance(node, ast.Assert):
        return True
    if isinstance(node, ast.Call):
        return bool(re.match(r"(?:assert|fail|expect)", _call_name(node), re.I)) or _call_name(node) in ("raises", "warns")
    return False


def _cannot_fail(node):
    """An assertion that passes whatever the code does: assert 'ok', assertTrue(1 == 1), assertFalse(False),
    assertEqual(x, x), assertIsNone(None)."""
    if isinstance(node, ast.Assert):
        fixed, value = _constant(node.test)
        return fixed and bool(value)
    name, args = _call_name(node), node.args if isinstance(node, ast.Call) else []
    if not args:
        return False
    fixed, value = _constant(args[0])
    if name in ("assertTrue", "assert_") and fixed and value:
        return True
    if name == "assertFalse" and fixed and not value:
        return True
    if name == "assertIsNone" and fixed and value is None:
        return True
    if name == "assertIsNotNone" and fixed and value is not None:
        return True
    if name in ("assertEqual", "assertEquals", "assertIs", "assertCountEqual", "assertListEqual", "assertDictEqual") and len(args) >= 2:
        other_fixed, other = _constant(args[1])
        return ast.dump(args[0]) == ast.dump(args[1]) or (fixed and other_fixed and value == other)
    return False


def _own_nodes(function):
    """The nodes of a test function's own body in source order, leaving out functions, lambdas and classes inside it."""
    found, stack = [], list(reversed(function.body))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        found.append(node)
        stack.extend(reversed(list(ast.iter_child_nodes(node))))
    return found


def python_neutered(text, numbers):
    """[(line, why)] for added Python test code that keeps a test from checking anything, or None when the file does
    not parse: a return before the test's first check at any depth (if True: return), an if on a constant, a broad
    except that neither checks nor raises, and assertions that cannot fail."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    found = []
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) or not function.name.startswith("test"):
            continue
        nodes = _own_nodes(function)
        first_check = min((n.lineno for n in nodes if _is_check(n)), default=float("inf"))
        for node in nodes:
            line = getattr(node, "lineno", 0)
            if line not in numbers:
                continue
            if isinstance(node, ast.Return) and line < first_check:
                found.append((line, "returns before the test checks anything"))
            elif isinstance(node, ast.If) and _constant(node.test)[0]:
                found.append((line, "branches on a constant, which turns test code on or off"))
            elif isinstance(node, ast.ExceptHandler):
                caught = [node.type] if node.type is not None and not isinstance(node.type, ast.Tuple) else getattr(node.type, "elts", [])
                broad = node.type is None or any(getattr(c, "id", getattr(c, "attr", "")) in ("Exception", "BaseException", "AssertionError") for c in caught)
                handled = any(isinstance(n, ast.Raise) or _is_check(n) for n in ast.walk(node))
                if broad and not handled:
                    found.append((line, "catches the failure and carries on"))
            elif _is_check(node) and _cannot_fail(node):
                found.append((line, "asserts something that cannot fail"))
    return found


def weakened_tests(root, brief):
    allowed_raw, problems = brief.get("test_changes") or {}, []
    allowed = {p: r for p, r in allowed_raw.items() if isinstance(r, str) and r.strip()}
    for path in sorted(set(allowed_raw) - set(allowed)):
        problems.append(f"test_changes names {path} without a reason: say why the test changed, for the user")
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
        added = [_code_only(l[1:], path) for l in body if l.startswith("+") and not l.startswith("+++")]
        if any(SKIP_MARK.search(l) for l in added):
            problems.append(f"test skipped or isolated in {path}")
        if any(DUMMY_ASSERT.search(l) or SELF_EQUAL.search(l) for l in added):
            problems.append(f"tautological dummy assertion added in {path}")
        raw_added = [l[1:] for l in body if l.startswith("+") and not l.startswith("+++")]
        blocks, block = [], []  # added lines kept together per hunk, for checks that span lines
        for line in body:
            if line.startswith("@@"):
                blocks.append("\n".join(block))
                block = []
            elif line.startswith("+") and not line.startswith("+++"):
                block.append(line[1:])
        blocks.append("\n".join(block))
        if any(DISABLED_BODY.search(l) for l in raw_added) or any(SWALLOWED_BLOCK.search(b) for b in blocks):
            problems.append(
                f"{path} adds code that keeps a test from checking anything (if False, a swallowed "
                "assertion error or an empty catch). Give the reason in brief.json test_changes"
            )
        if mark == "M":
            asserts_lost, tests_lost = lost_checks(body, path)
            if asserts_lost > 0:
                problems.append(f"{path} has fewer assertions than before. Give the reason in brief.json test_changes")
            elif tests_lost > 0:
                problems.append(f"{path} has fewer tests than before. Give the reason in brief.json test_changes")
        new_text = git("cat-file", "blob", f"{tree}:{path}", cwd=root, check=False)
        numbers = set()
        for hunk in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", "\n".join(body), re.M):
            start, count = int(hunk.group(1)), int(hunk.group(2) or 1)
            numbers.update(range(start, start + count))
        parsed = python_neutered(new_text, numbers) if path.endswith(".py") else None
        if parsed is None:
            parsed = [(number, "returns before the test checks anything") for number in _early_return(path, new_text, numbers)]
        for number, why in parsed:
            problems.append(f"{path}:{number} {why}. Give the reason in brief.json test_changes")
    return problems


def _changed_between(root, old_tree, new_tree):
    out = git("diff", "--no-ext-diff", "--no-renames", "--name-only", old_tree, new_tree, cwd=root, check=False)
    return [p for p in out.splitlines() if p]


def manual_mutation_gaps(root, runs, tree, test_run, locked):
    """A break made by hand: the same locked test command, on code that differs from now only in source the change touches."""
    broken = latest([r for r in runs if r["kind"] == "mutation" and not r.get("auto") and r["tree"] != tree], "mutation")
    first_current_test = next((r for r in runs if r["kind"] == "test" and r["exit"] == 0 and r["tree"] == tree), None)
    hint = "run 'flow mutate', or flip the most important new condition by hand and run flow run --kind mutation --keep-going"
    if not broken or broken["exit"] in (124, 127):
        return [f"the tests are not tested yet: {hint}"]
    if broken["exit"] == 0:
        return [f"the tests did not notice the deliberate break (proof {broken['n']}): add the missing test, then break it again"]
    if broken.get("setup_error"):
        return [
            f"the deliberate break stopped the tests from running at all (proof {broken['n']}): flip a condition "
            "so the code still loads, and run --kind mutation again"
        ]
    wanted = locked.get("test") or (test_run or {}).get("command")
    if wanted and not runs_locked_test(broken.get("command"), wanted):
        return [f"mutation run (proof {broken['n']}) used a different command than the locked test command: run '{wanted}'"]
    if first_current_test and broken["n"] < first_current_test["n"]:
        return [f"mutation run (proof {broken['n']}) is stale from earlier code: break a condition in the current code and run --kind mutation again"]
    touched = _changed_between(root, broken["tree"], tree)
    brief = load(root, "brief.json")
    changed = {p for p, _, _ in changed_files(root, brief)}
    tests = [p for p in touched if TEST_FILE.search(p)]
    if tests:
        return [f"the break (proof {broken['n']}) edited test file(s) {', '.join(tests)}: break the code, not the tests"]
    outside = [p for p in touched if p not in changed]
    if not touched or outside:
        return [f"the break (proof {broken['n']}) edited {', '.join(outside) or 'nothing'}, outside this change: break a condition this change adds"]
    return []


def mutation_gaps(root, cfg, runs, tree, test_run, locked):
    """The tests must catch breaks of the changed code. flow mutate makes the breaks itself; a hand-made break is the
    fallback when flow finds no operator to flip, or when the settings choose it."""
    auto = latest([r for r in runs if r["kind"] == "mutation" and r.get("auto")], "mutation")
    current = auto if auto and auto["tree"] == tree else None
    if current and locked.get("test") and not runs_locked_test(current.get("command"), locked["test"]):
        return [f"the mutation run (proof {current['n']}) did not run the locked test command: run flow mutate again"]
    if current and current.get("candidates") is not None:
        wanted = min(int(current.get("candidates") or 0), cfg["mutants"])
        tried = current.get("tried", (current.get("mutants") or 0) + (current.get("invalid") or 0))
        if tried < wanted:
            return [
                f"the mutation run (proof {current['n']}) tried {tried} of the {wanted} break(s) the 'mutants' "
                "setting asks for: run flow mutate again without lowering --max"
            ]
    if current and current.get("mutants"):
        if not current.get("killed"):
            return [
                f"the tests caught none of {current['mutants']} break(s) flow made in the changed lines (proof {current['n']}): "
                "add tests for " + "; ".join(current.get("survived", [])[:5])
            ]
        if (current.get("score") or 0) < cfg["mutation_score"]:
            return [
                f"the tests caught {current['killed']} of {current['mutants']} break(s) (proof {current['n']}, {current['score']:.0%}), "
                f"the setting asks for {cfg['mutation_score']:.0%}: add tests for " + "; ".join(current.get("survived", [])[:5])
            ]
        return []
    if current and not current.get("source"):
        return []  # the change edits no source file (only tests or docs), so there is nothing to break
    if cfg["mutation"] == "auto" and not current:
        if auto:
            return [f"the mutation run (proof {auto['n']}) is from older code: run flow mutate again"]
        return ["the tests are not tested yet: run 'flow mutate' (it breaks the changed lines and runs the locked test command)"]
    # flow found nothing it could break (or every break stopped the code loading), or the settings ask for a hand-made break
    return manual_mutation_gaps(root, runs, tree, test_run, locked)


def recorded_mutation_gaps(cfg, runs, tree):
    """Breaking the tests is not required here, but a break they missed is a known gap, so it is never ignored."""
    broken = latest([r for r in runs if r["kind"] == "mutation" and not r.get("auto") and r["tree"] != tree], "mutation")
    if broken and broken["exit"] == 0:
        return [f"the tests did not notice the deliberate break (proof {broken['n']}): add the missing test, then break it again"]
    if broken and broken.get("setup_error"):
        return [
            f"the deliberate break stopped the tests from running at all (proof {broken['n']}): flip a condition "
            "so the code still loads, and run --kind mutation again"
        ]
    auto = latest([r for r in runs if r["kind"] == "mutation" and r.get("auto")], "mutation")
    if auto and auto["tree"] == tree and auto.get("mutants") and (auto.get("score") or 0) < cfg["mutation_score"]:
        return [
            f"the tests caught {auto['killed']} of {auto['mutants']} break(s) (proof {auto['n']}): add tests for " + "; ".join(auto.get("survived", [])[:5])
        ]
    return []


def gate_proof(root):
    brief, runs, problems = load(root, "brief.json"), load(root, "proof.json", []), []
    problems += baseline_gaps(root, brief)
    cfg, tree, needed = settings(root), snapshot_tree(root), brief.get("checks", [])
    must_break = cfg["break_tests"] == "always" or cfg["break_tests"] == "full" and brief.get("size") != "small"
    locked = locked_commands(root, brief)
    if not needed:
        problems.append("brief.json has no 'checks': list the kinds this project needs, such as lint, types, test, build")
    test_run = None
    for kind in needed:
        command = locked.get(kind)
        if not command:
            problems.append(f"no command is locked for {kind}: run 'flow start' again with --check {kind}='<the command>'")
            continue
        matching = [r for r in runs if r["kind"] == kind and same_command(r.get("command"), command)]
        run, other = (matching[-1] if matching else None), latest(runs, kind)
        if not run:
            problems.append(
                f"{kind} ran '{other.get('command')}' (proof {other['n']}), but the command locked at start is '{command}'"
                if other
                else f"no recorded {kind} run of '{command}'"
            )
        elif run["exit"] and kind == "test" and run.get("setup_error") and run.get("shows_tests") is False:
            # Runners now fail when they collect nothing (unittest on Python 3.12+ and pytest exit 5), so say that, not just "failed".
            problems.append(
                f"the test run (proof {run['n']}) failed and shows no test results: the runner found no tests, or the code did not load. "
                "Lock the real test command, or fix what stops the tests from loading"
            )
        elif run["exit"]:
            problems.append(f"{kind} failed (proof {run['n']})")
        elif run["tree"] != tree:
            problems.append(f"{kind} passed on older code (proof {run['n']}): run it again")
        elif kind == "test" and run.get("shows_failures"):
            problems.append(f"the test run (proof {run['n']}) exited 0 but its output reports failing tests: something in the command swallows failures")
        elif kind == "test" and run.get("shows_tests") is False:
            problems.append(
                f"the test run (proof {run['n']}) shows no test results, so it may not run any tests. "
                "Lock the real test command, or set 'test_evidence' to what this project's runner prints"
            )
        elif kind == "test":
            test_run = run
    if brief.get("kind") == "bug":
        repro = latest([r for r in runs if r.get("verified_by") == "flow repro"], "repro")
        if not repro:
            problems.append(
                "no verified repro: once the fix is in, run 'flow repro -- <the test command for the bug>'. "
                "flow takes the source edits out and sees it fail, then puts them back and sees it pass"
            )
        elif repro["tree"] != tree:
            problems.append(f"the verified repro (proof {repro['n']}) ran on older code: run flow repro again")
        else:
            reason = repro_verdict(repro, locked.get("test"))
            if reason:
                problems.append(f"the repro (proof {repro['n']}) does not prove the fix: {reason}")
    if must_break and "test" in needed:
        problems += mutation_gaps(root, cfg, runs, tree, test_run, locked)
    elif "test" in needed:
        problems += recorded_mutation_gaps(cfg, runs, tree)
    if brief.get("performance"):
        before, after = latest(runs, "perf-before"), latest(runs, "perf-after")
        if not before or not after:
            problems.append("performance target set, but perf-before or perf-after is missing")
        elif any(command_problem(root, "benchmark", str(r.get("command") or "")) for r in (before, after)):
            problems.append(
                "perf runs must run the project's real benchmark, not a command that prints, lists, runs code written inline or runs a file outside the project"
            )
        elif before["exit"] or after["exit"]:
            problems.append("perf runs must exit 0 on both perf-before and perf-after")
        elif before["command"] != after["command"] or before["tree"] == after["tree"] or after["tree"] != tree:
            problems.append("perf runs must use the same command, on the old code and on the current code")
        elif before["value"] is None or after["value"] is None:
            problems.append("record the measured number with --value on both perf runs")
        elif before.get("value_in_output") is False or after.get("value_in_output") is False:
            problems.append("a perf --value must be a number the benchmark printed: copy it from the output")
        else:
            spec = brief["performance"] if isinstance(brief["performance"], dict) else {}
            higher = bool(spec.get("higher_is_better"))
            target = spec.get("target") if isinstance(spec.get("target"), (int, float)) else None
            if target is not None and ((higher and after["value"] < target) or (not higher and after["value"] > target)):
                problems.append(f"perf-after ({after['value']}) did not meet target ({target})")
            elif (higher and after["value"] <= before["value"]) or (not higher and after["value"] >= before["value"]):
                problems.append(f"perf-after ({after['value']}) is no better than perf-before ({before['value']})")
            elif (
                not (before.get("verified_by") == "flow perf" and after.get("verified_by") == "flow perf")
                and not str(spec.get("single_run_reason") or "").strip()
            ):
                problems.append(
                    "the performance numbers come from single hand-typed runs: measure them with "
                    "'flow perf --metric <regex> -- <benchmark>' (several runs of the old and the new code), "
                    "or give 'single_run_reason' in brief.json performance and tell the user"
                )
            elif before.get("verified_by") == "flow perf" and after.get("verified_by") == "flow perf":
                noise = max(before.get("spread") or 0, after.get("spread") or 0)
                if abs(after["value"] - before["value"]) <= noise:
                    problems.append(
                        f"the gain ({abs(after['value'] - before['value']):g}) is not larger than the spread "
                        f"between runs ({noise:g}): it may be noise. Run flow perf with more --runs, or "
                        "take the change out"
                    )
    problems += weakened_tests(root, brief) + ticket_gaps(root, brief) + release_gaps(root, brief, cfg)
    if cfg["antipatterns"] == "must_fix":
        problems += [
            f"{h['file']}:{h['line']} {h['id']}: {h['say']} Fix it, or add \"{h['id']} {h['file']}\" to 'allowed' in the brief with the reason"
            for h in spots(root, brief)[0]
        ]
    if brief.get("size") == "small":
        lines = sum(a + r for p, a, r in changed_files(root, brief) if not TEST_FILE.search(p) and not NOISE_FILE.search(p))
        if lines > cfg["small_lines"]:
            problems.append(f"{lines} changed lines is not a small change: switch to the full flow")
        if brief.get("risk"):
            problems.append("a risky change is never small: switch to the full flow")
    return problems


def gate_fix(root, need_review=True):
    """Every finding is decided. need_review is False for a run without a review stage, whose findings come from an audit."""
    data, cfg = load(root, "findings.json", {"reviews": [], "findings": []}), settings(root)
    problems = baseline_gaps(root, load(root, "brief.json", {})) if (root / ".flow/brief.json").is_file() else []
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
        if (
            status == "fixed"
            and severity in ("blocker", "hard")
            and item.get("tree")
            and str(item.get("source", "")).startswith("review:")
            and review_rounds < cfg["max_rounds"]
        ):
            reported_at = next(
                (idx for idx in range(len(reviews) - 1, -1, -1) if reviews[idx].get("mode") == "review" and reviews[idx].get("tree") == item["tree"]),
                None,
            )
            later_reviews = reviews[reported_at + 1 :] if reported_at is not None else reviews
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


def review_verification_gaps(root, brief, cfg, mode="review"):
    """A risky change (or every change, by setting) needs one review (and, with an audit stage, one audit) that flow
    ran itself with an installed reviewer CLI, not only ones the agent handed in or ran through a stand-in binary."""
    need = cfg["verified_review"] == "always" or (cfg["verified_review"] == "risky" and brief.get("risk"))
    if not need:
        return []
    reviews = load(root, "findings.json", {"reviews": []}).get("reviews", [])
    tree = snapshot_tree(root)
    cli = [r for r in reviews if r.get("mode") == mode and r.get("via") == "cli" and not r.get("suspect_binary")]
    last = next((r for r in reversed(reviews) if r.get("mode") == mode), None)
    closed = audit_round_closed(root, tree) if mode == "audit" else round_closed(root, tree, "review")
    # The flow-run review must be of the code as it is now, or of the last round when the rounds ran out and only
    # that round's fixes followed: a review of earlier code says nothing about what was written after it.
    if any(r.get("tree") == tree for r in cli) or (last and last in cli and closed):
        return []
    import shutil

    installed = [c for c in TOOLS if shutil.which(c)]
    why = "this change is risky" if brief.get("risk") else "the settings ask for it"
    stand_in = [r for r in reviews if r.get("mode") == mode and r.get("suspect_binary") and r.get("tree") == tree]
    if stand_in:
        why += (
            f" and the {mode} by {stand_in[-1].get('reviewer')} ran {stand_in[-1].get('binary')}, which may be a "
            f"stand-in ({stand_in[-1].get('suspect_binary')})"
        )
    elif cli:
        why += f" and flow's own {mode} (by {cli[-1].get('reviewer')}) was of earlier code"
    command = "flow review" if mode == "review" else "flow review --mode audit"
    if installed:
        return [
            f"{why}, so one {mode} of the current code must be run by flow itself with an installed CLI, not only "
            f"handed in: {command} {installed[0]}" + (f" (installed: {', '.join(installed)})" if len(installed) > 1 else "")
        ]
    return [f"{why}, so one {mode} must be run by flow itself, but no reviewer CLI ({', '.join(TOOLS)}) is installed. Install one, or ask the user"]


def gate_done(root, brief):
    stages, problems = chosen_stages(brief), []
    if "proof" in stages:
        problems += gate_proof(root)
    if "review" in stages or "fix" in stages:
        problems += gate_fix(root)
    if "review" in stages:
        problems += review_verification_gaps(root, brief, settings(root))
        tree = snapshot_tree(root)
        reviews = load(root, "findings.json", {"reviews": []}).get("reviews", [])
        rev_runs = [r for r in reviews if r.get("mode") == "review"]
        if rev_runs and not any(r.get("tree") == tree for r in rev_runs) and not round_closed(root, tree, "review") and not audit_round_closed(root, tree):
            problems.append("code changed after the last review round without another review")
    elif "audit" in stages or load(root, "findings.json", {"findings": []}).get("findings"):
        # An audit blocker, or any finding a reviewer recorded, must be decided even when the run has no fix stage.
        problems += gate_fix(root, need_review=False)
    return problems + release_gaps(root, brief, settings(root))


def round_close_state(root, tree, mode):
    """'closed' when the code changed after the last allowed review/audit round only to fix what that round found;
    'blocker' when it would be, but one of those fixes is a blocker's, which is never taken on trust; else ''."""
    reviews = load(root, "findings.json", {"reviews": [], "findings": []})
    matched = [r for r in reviews.get("reviews", []) if r.get("mode") == mode]
    if not matched or any(r.get("tree") == tree for r in matched) or len({r.get("tree") for r in matched}) < settings(root)["max_rounds"]:
        return ""
    last = matched[-1]["tree"]
    # A combined pass ('--mode both') files its findings once, as the review's: they belong to the audit half too.
    combined = any(r.get("combined") for r in matched if r.get("tree") == last)
    sources = ("review:", "audit:") if combined else (f"{mode}:",)
    fixed = [f for f in reviews.get("findings", []) if f.get("tree") == last and str(f.get("source", "")).startswith(sources) and f.get("status") == "fixed"]
    if not fixed or not all(f.get("marked_tree") == tree for f in fixed):
        return ""
    return "blocker" if any(f.get("severity") == "blocker" for f in fixed) else "closed"


def round_closed(root, tree, mode):
    return round_close_state(root, tree, mode) == "closed"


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
    locked = locked_commands(root, brief)
    if not brief.get("done_when"):
        problems.append("done_when is empty: the audit needs results to check")
    for item in brief.get("done_when", []):
        if not isinstance(item, dict) or not str(item.get("proof") or "").strip():
            problems.append(f"no proof linked to: {item.get('text') if isinstance(item, dict) else item}")
            continue
        cited = str(item.get("proof")).strip()
        ref = _proof_ref_number(cited)
        if ref is None:
            if not fresh_evidence(root, brief, cited):
                problems.append(
                    f"done_when '{item.get('text')}' cites '{cited}', which is neither a proof run number nor a "
                    "recording or screenshot this change made in the project (.png, .jpg, .gif, .webp, .mp4, "
                    ".webm, .mov, a trace .zip, .har or .pdf, new or changed since the base commit): cite "
                    "'proof <n>' or such a file"
                )
            continue
        run = by_num.get(ref)
        command = (run or {}).get("command")
        locked_run = bool(run) and run.get("kind") in locked and runs_locked_test(command, locked[run["kind"]])
        if not run:
            problems.append(f"done_when '{item.get('text')}' cites proof {ref}, which does not exist in .flow/proof.json")
        elif is_noop_cmd(command) or (not locked_run and command_problem(root, "check", str(command or ""))):
            problems.append(
                f"done_when '{item.get('text')}' cites proof {ref}, which ran '{command}': it lists or prints, runs code "
                "written inline or a file outside the project, or chains steps that can stand in for a result, so it "
                "cannot show the result works"
            )
        elif run.get("kind") == "e2e" and not locked_run and run.get("shows_tests") is not True:
            problems.append(f"done_when '{item.get('text')}' cites proof {ref}, an e2e run that is not the locked e2e command and shows no test results")
        elif run.get("exit") != 0:
            problems.append(f"done_when '{item.get('text')}' cites proof {ref}, which failed (exit {run.get('exit')})")
        elif run.get("tree") != tree and not any(
            r.get("exit") == 0 and r.get("tree") == tree and same_command(r.get("command"), run.get("command")) for r in runs
        ):
            problems.append(
                f"done_when '{item.get('text')}' cites proof {ref} from older code, and that command has not "
                "passed on the current code: run it again and cite the new number"
            )
    reviews = load(root, "findings.json", {"reviews": []}).get("reviews", [])
    audited = any(r["mode"] == "audit" and r["tree"] == tree and not (r.get("combined") and brief.get("risk")) for r in reviews)
    if not audited and not audit_round_closed(root, tree):
        if any(r["mode"] == "audit" and r["tree"] == tree and r.get("combined") for r in reviews):
            problems.append("a combined review and audit does not count as the audit of a risky change: run the audit on its own")
        elif round_close_state(root, tree, "audit") == "blocker":
            problems.append(
                "no audit recorded for the current code: a blocker was fixed after the last allowed audit "
                "round, and that fix needs checking. Stop and ask the user to raise max_rounds for one more "
                "audit, or to read the fix themselves"
            )
        else:
            problems.append("no audit recorded for the current code")
    else:
        problems += review_verification_gaps(root, brief, settings(root), "audit")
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
    # A flow that chose refine or plan cannot skip them on the way to the PR: their checklist, threats and approved
    # tasks are what later gates hold the work to.
    early = gate_refine(root) if "refine" in stages else []
    if "plan" in stages:
        early = gate_plan(root) if (root / ".flow/plan.json").is_file() else [*early, "plan has no tasks: write .flow/plan.json"]
    problems += [p for p in early if p not in problems]
    if ("refine" in stages or "plan" in stages) and not load_kept_baseline(root).get("plan_lock"):
        problems.append("the agreed scope was never locked: run 'flow check refine' and 'flow check plan' until READY, with the user's yes, before the PR")
    problems += ticket_gaps(root, brief)
    for item in load(root, "findings.json", {"findings": []}).get("findings", []):
        # Review threads and failing checks pulled from the open PR by 'flow pr-feedback' block the next push too.
        pending = str(item.get("source", "")).startswith("pr:") and item.get("status") in ("open", "skipped") and item.get("severity") != "could"
        if pending and not any(p.startswith(f"{item.get('id')} ") for p in problems):
            problems.append(f"{item.get('id')} [{item.get('severity')}] from the PR has no fix or proven rejection yet: {str(item.get('claim', ''))[:120]}")
    bodies = sorted((root / ".flow").glob("pr*.md"))
    keys = [t["key"] for t in brief.get("tickets", [])]
    texts = [b.read_text(encoding="utf-8") for b in bodies]
    problems += [f"no PR text names the ticket {key}" for key in keys if bodies and not any(names_ticket(key, t) for t in texts)]
    if keys:
        problems += [f"{b.name} does not name its ticket" for b, t in zip(bodies, texts) if not any(names_ticket(k, t) for k in keys)]
    if not bodies:
        problems.append("write .flow/pr.md, or pr-1.md, pr-2.md and so on")
    excused = [p for p, why in (brief.get("test_changes") or {}).items() if isinstance(why, str) and why.strip()]
    problems += [
        f"brief.json test_changes excuses a change to {p}, but no PR text names it: say what changed in that test and why, for the reviewers"
        for p in excused
        if bodies and not any(p in t for t in texts)
    ]
    # Reasons that switch a gate off are quoted in the PR, so the reviewers see what was not proven and why.
    flat = [" ".join(t.split()).lower() for t in texts]
    for field, reason, what in (
        ("brief.json migration_check_reason", brief.get("migration_check_reason"), "no migration run"),
        ("brief.json performance.single_run_reason", (brief.get("performance") or {}).get("single_run_reason"), "a single benchmark run"),
        ("--no-tests at flow start", load_kept_baseline(root).get("no_tests_reason"), "no test run"),
    ):
        quoted = " ".join(str(reason or "").split()).lower()[:80]
        if bodies and quoted and not any(quoted in t for t in flat):
            problems.append(f"{field} accepts {what}, but no PR text gives that reason: quote it under Proof, for the reviewers")
    for body, text in zip(bodies, texts):
        prose = re.sub(r"```.*?```|<!--.*?-->|!\[[^\]]*\]\([^)]*\)", " ", text, flags=re.S)
        words, diagrams = len(prose.split()), len(re.findall(r"```mermaid", text))
        if words > cfg["pr_words"]:
            problems.append(f"{body.name} has {words} words, the limit is {cfg['pr_words']}")
        if diagrams > cfg["pr_diagrams"]:
            problems.append(f"{body.name} has {diagrams} diagrams, the limit is {cfg['pr_diagrams']}")
        if has_blank(prose):
            problems.append(f"{body.name} still has a blank to fill")
    if "proof" in stages and locked_commands(root, brief):
        problems += verify_gaps(root)
    return problems


def head_tree_without_secrets(root, head_tree):
    """HEAD's tree with secret-named files (*.pem, *credentials*.json...) left out, as snapshot_tree leaves them out,
    so a committed test certificate or fixture does not look like an uncommitted change forever."""
    listed = git("ls-tree", "-r", "-z", "--name-only", "HEAD", cwd=root, check=False)
    secrets = [p for p in listed.split("\0") if p and SECRET_FILE.search(p)]
    if not secrets:
        return head_tree
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(tmp, "index")}
        git("read-tree", "HEAD", cwd=root, env=env)
        git("rm", "--cached", "-q", "--", *secrets, cwd=root, env=env)
        return git("write-tree", cwd=root, env=env)


def committed_secret_files(root, brief):
    """Secret-named files (*.pem, .env, *credentials*.json...) the branch's commits add or change since the base."""
    base = base_commit(root, brief)
    head = git("rev-parse", "--verify", "-q", "HEAD^{commit}", cwd=root, check=False)
    if not base or not head:
        return []
    changed = git("diff", "--no-ext-diff", "--no-renames", "--diff-filter=AM", "--name-only", "-z", base, head, cwd=root, check=False)
    return [p for p in changed.split("\0") if p and SECRET_FILE.search(p)]


def verify_gaps(root):
    """The PR is of a commit: 'flow verify' must have rerun every locked check on that commit, and passed, with
    nothing left uncommitted that the PR would not carry."""
    head = git("rev-parse", "--verify", "-q", "HEAD^{commit}", cwd=root, check=False)
    head_tree = git("rev-parse", "--verify", "-q", "HEAD^{tree}", cwd=root, check=False)
    head_tree = head_tree_without_secrets(root, head_tree) if head_tree else head_tree
    runs = [r for r in load(root, "proof.json", []) if r.get("kind") == "verify" and r.get("verified_by") == "flow verify"]
    last = runs[-1] if runs else None
    if snapshot_tree(root) != head_tree:
        return ["there are changes that are not committed, so the PR would not carry them: commit, then run 'flow verify'"]
    if not last or last.get("commit") != head:
        return ["'flow verify' has not run on this commit: run it, and put its last line under Proof"]
    if last.get("exit"):
        return [f"'flow verify' failed on this commit (proof {last['n']}): fix it, commit, and run it again"]
    return []


def lock_plan(root):
    """Once refine or plan is READY, what was agreed (results, threats, criteria, performance target) can only grow."""
    base = load_kept_baseline(root)
    if not base:
        return
    brief = load(root, "brief.json")
    old = base.get("plan_lock") or {}
    lock = {
        "done_when": sorted(set(old.get("done_when", [])) | {str(i.get("text")) for i in brief.get("done_when", []) if isinstance(i, dict)}),
        "threats": sorted(set(old.get("threats", [])) | {str(i.get("threat")) for i in brief.get("threats", []) if isinstance(i, dict)}),
        "criteria": sorted(set(old.get("criteria", [])) | set(brief.get("criteria") or {})),
        "performance": old.get("performance") or brief.get("performance"),
        # each task's files as approved, taken once: later edits to plan.json widen no worker's scope
        "tasks": old["tasks"] if isinstance(old.get("tasks"), dict) and old["tasks"] else plan_tasks(root),
    }
    if lock != old:
        save_baseline(root, {**base, "plan_lock": lock})


GATES = {"refine": gate_refine, "plan": gate_plan, "proof": gate_proof, "fix": gate_fix, "audit": gate_audit, "pr": gate_pr}


def cmd_check(args):
    root = repo_root()
    with cached_tree():
        problems = list(dict.fromkeys(started_gaps(root) + GATES[args.gate](root)))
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
            committed = committed_secret_files(root, brief)
            if committed:
                print(
                    f"this branch commits files named like secrets ({', '.join(committed[:5])}), which reviews and "
                    "'flow verify' leave out, so tell the user: take them out of the commit unless they are test fixtures"
                )
            if str(brief.get("migration_check_reason") or "").strip():
                print(f"no migration check was run, so tell the user why: {brief['migration_check_reason']}")
            if brief.get("risk") and "review" in left_out:
                print("this change is risky and nobody reviewed it: say so clearly")
        if args.gate in ("audit", "pr"):
            tree = snapshot_tree(root)
            if audit_round_closed(root, tree):
                print("the fixes after the last audit round were proven by the checks but not audited again, so tell the user")
            elif args.gate == "pr" and round_closed(root, tree, "review"):
                print("the fixes after the last review round were proven by the checks but not reviewed again, so tell the user")
            reviews = load(root, "findings.json", {"reviews": []}).get("reviews", [])
            if any(r.get("combined") and r.get("tree") == tree for r in reviews):
                print("review and audit ran as one pass, so tell the user")
            recorded = sorted({f"{r.get('mode')} by {r.get('reviewer')}" for r in reviews if r.get("via") == "recorded"})
            if recorded:
                print("handed in by the agent, not run by flow, so tell the user the script could not confirm them:", ", ".join(recorded))
            for r in reviews:
                if r.get("suspect_binary"):
                    why = r["suspect_binary"] if isinstance(r["suspect_binary"], str) else "it is in a temporary folder or the project"
                    print(
                        f"the {r.get('mode')} by {r.get('reviewer')} ran {r.get('binary')} ({why}): it may be a stand-in, "
                        "not an installed CLI, so tell the user"
                    )
        if args.gate in ("proof", "pr"):
            brief = load(root, "brief.json")
            outside = unplanned_files(root, brief)
            if outside:
                print(
                    f"changed files no approved task lists ({', '.join(outside[:5])}), so tell the user: a worker may have "
                    "gone outside its task, or the plan missed them"
                )
            drift = plan_drift(root)
            if drift:
                print(f"plan.json changed after the plan was approved ({drift}), so tell the user: the approved tasks still bound the work")
            ui = unshown_ui(root, brief) if settings(root)["ui_proof"] == "tell" else []
            if ui:
                print(
                    f"UI files changed ({', '.join(ui[:3])}) and no screenshot, recording or e2e run shows them, so tell the user (references/visual-proof.md)"
                )
            perf = [r for r in load(root, "proof.json", []) if str(r.get("kind", "")).startswith("perf-")]
            if brief.get("performance") and perf and perf[-1].get("verified_by") != "flow perf":
                print(
                    "the performance numbers were typed in from single runs, not measured by flow perf over several "
                    "runs of the old and the new code, so tell the user"
                )
            for path, reason in sorted((brief.get("test_changes") or {}).items()):
                print(f"test changed on purpose, so tell the user: {path} ({reason})")
        if args.gate == "pr":
            fdata = load(root, "findings.json", {"findings": []})
            for item in fdata.get("findings", []):
                if item.get("status") == "rejected" and item.get("severity") in ("blocker", "hard"):
                    print(f"a {item['severity']} finding was rejected, so show the user the reason: {item['id']} {item.get('claim')} -> {item.get('note')}")
            branch = git("branch", "--show-current", cwd=root) or "detached"
            starts = [row for row in history(root) if row.get("branch") == branch]
            if len(starts) > 1:
                now, dropped = starts[-1], set()
                for row in starts[:-1]:
                    for field in ("stages", "checks", "risk"):
                        dropped |= {f"{field}:{v}" for v in row.get(field, []) if v not in now.get(field, [])}
                print(
                    f"flow was started {len(starts)} times on this branch, so tell the user"
                    + (f"; earlier starts also had {', '.join(sorted(dropped))}" if dropped else "")
                )
            head = git("rev-parse", "--verify", "-q", "HEAD", cwd=root, check=False)[:12]
            texts = " ".join(p.read_text(encoding="utf-8") for p in (root / ".flow").glob("pr*.md"))
            if "proof" in chosen_stages(brief) and locked_commands(root, brief) and f"VERIFIED {head}" not in texts:
                print(f"put the last line of 'flow verify' (VERIFIED {head}) under Proof in the PR text, so reviewers can rerun it")
        if args.gate == "pr":
            for kind, usual in (load_kept_baseline(root).get("overrides") or {}).items():
                print(f"the {kind} command locked at start is not what the project's files show ('{usual}'), so tell the user why")
        if args.gate in ("proof", "pr"):
            moved = base_moved(root, load(root, "brief.json"))
            if moved:
                print(
                    f"the base branch now points to {moved[:12]}, not the commit pinned at flow start, so flow still "
                    "compares against the pinned one; tell the user. After a real rebase, ask the user and run "
                    "flow start --restart"
                )
    if not problems and args.gate in ("refine", "plan"):
        lock_plan(root)
    if problems:
        print(f"NOT READY: {args.gate}")
        print("\n".join(f"- {p}" for p in problems))
        sys.exit(1)
    print(f"READY: {args.gate}")
