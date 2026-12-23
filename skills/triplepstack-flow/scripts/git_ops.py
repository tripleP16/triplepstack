"""Git, state, settings, stack, and diff primitives for triplepstack-flow."""
from contextlib import contextmanager
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import stack

SKILL = Path(__file__).resolve().parent.parent
SEVERITIES = ("blocker", "hard", "medium", "soft", "could")
TOOLS = ("claude", "codex")
MAX_DIFF = 300_000
STAGES = ("explore", "refine", "plan", "implement", "proof", "review", "fix", "audit", "pr")
MODES = {
    "full": STAGES,
    "small": ("implement", "proof", "pr"),
    "debug": ("explore", "implement", "proof"),
    "plan": ("explore", "refine", "plan"),
    "review": ("review",),
}
DEFAULTS = {
    "must_fix": ["blocker", "hard", "medium", "soft"],
    "could_share": 0.0,
    "small_lines": 50,
    "max_rounds": 2,
    "max_parallel": 3,
    "pr_words": 200,
    "pr_diagrams": 1,
    "break_tests": "full",
    "stops": ["plan", "pr"],
    "review": [],
    "audit": [],
    "models": {},
    "base": "",
    "host": "",
    "stacks": [],
    "tracker": "",
    "ticket_updates": "ask",
    "versions": {},
    "antipatterns": "tell",
}
TICKET_KEY = re.compile(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9_]*-[0-9]+)(?![A-Za-z0-9])")
TOPICS = ("goal", "done-when", "out-of-scope", "edge-cases", "data-contracts", "reuse", "tests")
# Django keeps tests in tests.py, Swift in Tests/, so the names are matched without case and with or without the s.
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|specs?|e2e|integration_test)/|[._-](tests?|spec)\.|(^|/)tests?(_[^/]+)?\.[^/]+$|(^|/)test_[^/]+$|_test\.", re.I)
NOISE_FILE = re.compile(r"(^|/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|[^/]+\.lock|go\.sum)$|\.snap$|\.g\.dart$")
SECRET_FILE = re.compile(
    r"(?:^|/)(?:"
    r"\.env(?:\.(?!(?:example|sample|template|dist)(?:$|\.))[^/]+)?"
    r"|\.(?:npmrc|pypirc|netrc)"
    r"|id_(?:rsa|ed25519|ecdsa|dsa)"
    r"|[^/]*(?:credentials|service[-_]?account)[^/]*\.json"
    r"|secrets?\.(?:ya?ml|json)"
    r"|[^/]+\.(?:pem|key|p12|pfx|jks|keystore)"
    r")$",
    re.I,
)
VERSION_RE = re.compile(r"\d+(?:\.\d+)*")
_TREE_CACHE = None


@contextmanager
def cached_tree():
    """Reuse snapshot_tree() hashes across read-only checks within one CLI command."""
    global _TREE_CACHE
    prev = _TREE_CACHE
    _TREE_CACHE = {} if prev is None else prev
    try:
        yield
    finally:
        _TREE_CACHE = prev


def die(message):
    sys.exit(f"flow: {message}")


def git(*args, cwd=None, env=None, check=True):
    result = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, errors="replace")
    if check and result.returncode:
        die(f"git {' '.join(args[:2])} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def repo_root():
    root = git("rev-parse", "--show-toplevel", check=False)
    if not root:
        die("run this inside a git repository")
    return Path(root)


def state_dir(root):
    folder = root / ".flow"
    folder.mkdir(exist_ok=True)
    exclude = Path(git("rev-parse", "--git-path", "info/exclude", cwd=root))
    exclude = exclude if exclude.is_absolute() else root / exclude
    exclude.parent.mkdir(parents=True, exist_ok=True)
    text = exclude.read_text(encoding="utf-8", errors="replace") if exclude.exists() else ""
    if "/.flow/" not in text.splitlines():
        exclude.write_text(text + ("" if not text or text.endswith("\n") else "\n") + "/.flow/\n", encoding="utf-8")
    return folder


def load(root, name, default=None):
    path = root / ".flow" / name
    if not path.exists():
        if default is None:
            die(f".flow/{name} is missing. Write it first, as the stage file says")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        die(f".flow/{name} is not valid JSON: {error}")


def save(root, name, data):
    folder = state_dir(root)
    target = folder / name
    fd, tmp_path = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp_path, target)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def settings_files(root):
    return [Path.home() / ".triplepstack/settings.json", root / ".triplepstack/settings.json"]


def version():
    """The version of this skill. SKILL.md frontmatter is the only place where it is written."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    head = re.match(r"---\n(.*?)\n---", text, re.S)
    found = re.search(r'^\s*version:\s*["\']?([^"\'\s]+)["\']?\s*$', head.group(1) if head else "", re.M)
    if not found:
        die("SKILL.md frontmatter is missing metadata.version")
    return found.group(1)


def settings(root):
    """Defaults, then the user's own settings, then the project's."""
    if (root / ".prod-flow").is_dir() and not (root / ".triplepstack").exists():
        die("this project has the old settings folder .prod-flow. Rename it to .triplepstack")
    merged = dict(DEFAULTS)
    for path in settings_files(root):
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            die(f"{path} is not valid JSON: {error}")
        if not isinstance(data, dict):
            die(f"{path} must hold a JSON object")
        for key, value in data.items():
            if key not in DEFAULTS:
                die(f"{path}: unknown setting '{key}'. Known: {', '.join(DEFAULTS)}")
            number = isinstance(DEFAULTS[key], (int, float))
            fits = isinstance(value, (int, float)) and not isinstance(value, bool) if number else isinstance(value, type(DEFAULTS[key]))
            if not fits:
                die(f"{path}: '{key}' should look like {json.dumps(DEFAULTS[key])}")
            merged[key] = value
    lists = {"must_fix": SEVERITIES, "review": TOOLS, "audit": TOOLS, "stops": STAGES, "models": TOOLS}
    for key, known in lists.items():
        wrong = [v for v in merged[key] if v not in known]
        if wrong:
            die(f"setting '{key}' does not know {wrong}. Use: {', '.join(known)}")
    for tool, model in merged["models"].items():
        if not isinstance(model, str) or not model.strip():
            die(f"setting 'models.{tool}' must be a non-empty model name string")
    for name, ver in merged["versions"].items():
        if not isinstance(name, str) or not isinstance(ver, str) or not VERSION_RE.fullmatch(ver):
            die(f"setting 'versions.{name}' must be a version string such as '3.5'")
    if any(not isinstance(s, str) or not s.strip() for s in merged["stacks"]):
        die("setting 'stacks' must be a list of stack names")
    if not 0 <= merged["could_share"] <= 1:
        die("setting 'could_share' goes from 0 to 1")
    if merged["break_tests"] not in ("always", "full", "never"):
        die("setting 'break_tests' is always, full or never")
    if merged["host"] not in ("", "github", "gitlab"):
        die("setting 'host' is github or gitlab")
    if merged["tracker"] not in ("", "linear", "jira", "github"):
        die("setting 'tracker' is linear, jira or github")
    if merged["antipatterns"] not in ("must_fix", "tell"):
        die("setting 'antipatterns' is must_fix or tell")
    if merged["ticket_updates"] not in ("ask", "never"):
        die("setting 'ticket_updates' is ask or never")
    if "pr" not in merged["stops"]:
        die("setting 'stops' must keep 'pr': other people see a push, so the user approves it")
    return merged


def chosen_stages(brief):
    stages = brief.get("stages") or MODES["small" if brief.get("size") == "small" else "full"]
    wrong = [s for s in stages if s not in STAGES]
    if wrong:
        die(f"unknown stage {wrong}. Use: {', '.join(STAGES)}")
    return [s for s in STAGES if s in stages]


def snapshot_tree(root):
    """Hash of tracked and new files as they are now, excluding secret files and without touching the user's index."""
    if _TREE_CACHE is not None:
        key = str(root)
        if key in _TREE_CACHE:
            return _TREE_CACHE[key]
    state_dir(root)
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        real = Path(git("rev-parse", "--git-path", "index", cwd=root))
        real = real if real.is_absolute() else root / real
        if real.exists():
            # copy2 keeps the index's mtime. Git compares it with each file's mtime to catch edits made in the same
            # second as the last index write; a fresh mtime would make git trust stale stat data and miss such an edit.
            shutil.copy2(real, index)
        env = {**os.environ, "GIT_INDEX_FILE": str(index)}
        git("add", "-A", cwd=root, env=env)
        staged = git("ls-files", "-z", cwd=root, env=env).split("\0")
        secrets = [p for p in staged if p and SECRET_FILE.search(p)]
        if secrets:
            git("rm", "--cached", "-q", "--", *secrets, cwd=root, env=env)
        tree = git("write-tree", cwd=root, env=env)
    if _TREE_CACHE is not None:
        _TREE_CACHE[str(root)] = tree
    return tree


def base_commit(root, brief):
    base = brief.get("base") or die("brief.json needs 'base': the branch or commit this work starts from")
    found = git("merge-base", base, "HEAD", cwd=root, check=False)
    return found or die(f"cannot find the base '{base}'")


def diff_text(root, brief):
    return git("diff", "--no-ext-diff", base_commit(root, brief), snapshot_tree(root), cwd=root)


def changed_files(root, brief):
    raw = git("diff", "--no-ext-diff", "--no-renames", "--numstat", base_commit(root, brief), snapshot_tree(root), cwd=root)
    rows = []
    for line in raw.splitlines():
        added, removed, path = line.split("\t", 2)
        rows.append((path, 0 if added == "-" else int(added), 0 if removed == "-" else int(removed)))
    return rows


def filtered_diff_text(root, brief):
    """Diff from base to current snapshot, excluding NOISE_FILE lockfiles/snapshots (summarized as stats)."""
    rows = changed_files(root, brief)
    if not rows:
        return ""
    base, tree = base_commit(root, brief), snapshot_tree(root)
    kept = [path for path, _, _ in rows if not NOISE_FILE.search(path)]
    skipped = [(path, added, removed) for path, added, removed in rows if NOISE_FILE.search(path)]
    parts = []
    if kept:
        code_diff = git("diff", "--no-ext-diff", base, tree, "--", *kept, cwd=root)
        if code_diff:
            parts.append(code_diff)
    if skipped:
        summary = "\n".join(f"- {path} (+{added}/-{removed})" for path, added, removed in skipped)
        parts.append(f"# Excluded lock/generated files (stat only)\n{summary}")
    return "\n\n".join(parts)


def stack_flavors(root):
    """Built-in flavors, then the user's, then the project's. The same file name replaces the earlier one."""
    found = {}
    for folder in (SKILL / "flavors/stacks", Path.home() / ".triplepstack/flavors", root / ".triplepstack/flavors"):
        for path in sorted(folder.glob("*.md")):
            if path.stem.lower() not in ("template", "readme"):
                found[path.stem] = path
    return found


def pick_stacks(root, cfg):
    known = stack_flavors(root)
    if cfg["stacks"]:
        missing = [name for name in cfg["stacks"] if name not in known]
        if missing:
            die(f"no stack flavor named {missing}. Known: {', '.join(known) or 'none yet'}")
    files = stack.project_files(root)
    found = [stack.Stack(root, files, path, cfg["versions"].get(name)) for name, path in known.items() if name in (cfg["stacks"] or known)]
    return [s for s in found if s.used or cfg["stacks"]]


def detect_base(root, cfg):
    head = git("symbolic-ref", "refs/remotes/origin/HEAD", cwd=root, check=False)
    options = [cfg["base"], head.replace("refs/remotes/", "", 1), "main", "master", "develop"]
    return next((o for o in options if o and git("rev-parse", "--verify", "--quiet", o + "^{commit}", cwd=root, check=False)), None)


def host_of(url):
    """github or gitlab from a remote URL's host name, or None."""
    found = re.match(r"(?:[\w+.-]+://)?(?:[^@/]+@)?([^/:]+)", url.strip().lower())
    host = found.group(1) if found else ""
    return "github" if "github" in host else "gitlab" if "gitlab" in host else None


def detect_host(root):
    # origin decides: a fork often has a GitLab origin and a GitHub upstream, or the other way round.
    origin = host_of(git("remote", "get-url", "origin", cwd=root, check=False))
    if origin:
        return origin
    others = {host_of(line.split()[1]) for line in git("remote", "-v", cwd=root, check=False).splitlines() if len(line.split()) > 1}
    others.discard(None)
    if len(others) == 1:
        return others.pop()
    if (root / ".gitlab-ci.yml").exists():
        return "gitlab"
    if (root / ".github").is_dir():
        return "github"
    return None


def added_lines(root, brief):
    """The lines this change adds or edits: {file: line numbers}."""
    diff = git("diff", "--unified=0", "--no-color", "--no-ext-diff", "--no-renames", base_commit(root, brief), snapshot_tree(root), cwd=root)
    added, name = {}, None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            name = line[6:] if line.startswith("+++ b/") else None
        hunk = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line)
        if hunk and name:
            start, count = int(hunk.group(1)), int(hunk.group(2) or 1)
            added.setdefault(name, set()).update(range(start, start + count))
    return added


def spots(root, brief):
    """Known antipatterns in the change: the ones still to fix, and the ones kept with a reason."""
    allowed, left, kept = brief.get("allowed") or {}, [], []
    for hit in stack.find_spots(pick_stacks(root, settings(root)), root, added_lines(root, brief)):
        reason = str(allowed.get(f"{hit['id']} {hit['file']}") or "").strip()
        (kept if reason else left).append({**hit, "reason": reason})
    return left, kept
