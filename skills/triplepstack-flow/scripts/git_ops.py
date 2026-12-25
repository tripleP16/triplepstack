"""Git, state, settings, stack, and diff primitives for triplepstack-flow."""

from contextlib import contextmanager
import hashlib
import hmac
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
TOOLS = ("claude", "codex", "agy")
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
    "commands": {},
    "mutation": "auto",
    "mutants": 6,
    "mutation_score": 0.5,
    "test_evidence": "",
    "verified_review": "risky",
    "ui_proof": "tell",
    "trusted_reviewers": [],
    "review_budget_usd": 0,
}
TICKET_KEY = re.compile(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9_]*-[0-9]+)(?![A-Za-z0-9])")
TOPICS = ("goal", "done-when", "out-of-scope", "edge-cases", "data-contracts", "reuse", "tests")
# Django keeps tests in tests.py, Swift in Tests/, so the names are matched without case and with or without the s.
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|specs?|e2e|integration_test)/|[._-](tests?|spec)\.|(^|/)tests?(_[^/]+)?\.[^/]+$|(^|/)test_[^/]+$|_test\.", re.I)
NOISE_FILE = re.compile(r"(^|/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|[^/]+\.lock|go\.sum)$|\.snap$|\.g\.dart$")
SECRET_FILE = re.compile(
    r"(?:^|/)(?:"
    r"\.env(?:\.(?!(?:example|sample|template|dist)(?:$|\.))[^/]+)?"
    r"|[^/]+\.env|\.envrc|\.(?:npmrc|pypirc|netrc|git-credentials|pgpass)|\.docker/config\.json|kubeconfig"
    r"|[^/]*\.tfvars(?:\.json)?|[^/]*\.tfstate(?:\.backup)?"
    r"|id_(?:rsa|ed25519|ecdsa|dsa)"
    r"|[^/]*(?:credentials|service[-_]?account)[^/]*\.json"
    r"|secrets?\.(?:ya?ml|json)"
    r"|[^/]+\.(?:pem|key|p12|pfx|jks|keystore)"
    r")$",
    re.I,
)
VERSION_RE = re.compile(r"\d+(?:\.\d+)*")
# Secrets inside text: assignments of secret-looking names, and the shapes of common provider tokens and keys.
SECRET_TEXT = re.compile(
    r"(?i)\b(?:pass(?:word|wd)?|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret)\b[\"']?\s*[:=]\s*['\"]?[^\s'\",;]{6,}"
    r"|\bAKIA[0-9A-Z]{12,}|\b(?:sk|pk|rk)_(?:live|test)_[0-9A-Za-z]{8,}|-----BEGIN\s+[A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END[^-]*-----|$)"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}|\bglpat-[A-Za-z0-9_-]{16,}|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\bsk-(?:ant|proj|live)?-?[A-Za-z0-9_-]{20,}|\bAIza[0-9A-Za-z_-]{30,}|\bya29\.[0-9A-Za-z_-]{20,}"
    r"|\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{16,}|\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@"
    r"|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    # AWS temporary keys, webhook signing secrets, Linear, Atlassian, npm and PyPI tokens
    r"|\bASIA[0-9A-Z]{12,}|\bwhsec_[A-Za-z0-9+/=]{16,}|\blin_(?:api|oauth)_[A-Za-z0-9]{20,}|\bATATT[A-Za-z0-9_=-]{20,}"
    r"|\bnpm_[A-Za-z0-9]{30,}|\bpypi-[A-Za-z0-9_-]{30,}|\bhf_[A-Za-z0-9]{30,}"
)


def redact(text):
    """The text with anything that looks like a secret replaced by [REDACTED]."""
    return SECRET_TEXT.sub("[REDACTED]", text)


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


def ignore_rules_hash(root):
    """A hash of the ignore rules that live outside the change: .git/info/exclude and core.excludesFile. A file
    ignored there stays out of every snapshot, so the tests could pass on code the pull request does not carry."""
    texts = []
    exclude = Path(git("rev-parse", "--git-path", "info/exclude", cwd=root))
    exclude = exclude if exclude.is_absolute() else root / exclude
    if exclude.is_file():
        lines = exclude.read_text(encoding="utf-8", errors="replace").splitlines()
        texts.append("\n".join(line for line in lines if line.strip() != "/.flow/"))
    extra = git("config", "--get", "core.excludesFile", cwd=root, check=False)
    if extra:
        path = Path(os.path.expanduser(extra))
        texts.append(path.read_text(encoding="utf-8", errors="replace") if path.is_file() else "")
    return hashlib.sha256("\0".join(texts).encode("utf-8")).hexdigest()


# Files only flow writes. Each save is signed with a key kept in the git folder, and every load checks the signature,
# so an edit by any other means (an editor, a shell redirect, a script) is caught even where the guard hook is not installed.
SIGNED = ("proof.json", "findings.json", "baseline.json")


def private_dir(root):
    """flow's own folder inside the git folder: out of the working tree, so out of reach of code edits and reviews."""
    found = Path(git("rev-parse", "--git-path", "triplepstack", cwd=root))
    folder = found if found.is_absolute() else root / found
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _key(root, create=False):
    path = private_dir(root) / "key"
    if not path.is_file():
        if not create:
            return None
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(os.urandom(32))
    return path.read_bytes()


def _signatures(root):
    path = private_dir(root) / "signatures.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except json.JSONDecodeError:
        data = {}
    return data if isinstance(data, dict) else {}


def _sign(root, name, raw):
    key = _key(root)
    if key is None:
        return
    signatures = _signatures(root)
    signatures[name] = hmac.new(key, raw, hashlib.sha256).hexdigest()
    path = private_dir(root) / "signatures.json"
    replace_text(path, json.dumps(signatures, indent=2))


def replace_text(path, text):
    """Write a file in one step through a temporary file of its own, so two flow calls never share one."""
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def signing_on(root):
    return _key(root) is not None


def start_signing(root):
    """Called by flow start: a fresh key, so state from an earlier flow cannot be replayed."""
    folder = private_dir(root)
    for name in ("key", "signatures.json"):
        try:
            (folder / name).unlink()
        except FileNotFoundError:
            pass
    _key(root, create=True)


def load(root, name, default=None):
    path = root / ".flow" / name
    if not path.exists():
        if name in SIGNED and signing_on(root) and name in _signatures(root):
            die(f".flow/{name} was deleted outside flow. Only flow may change it: run 'flow start --restart' and tell the user")
        if default is None:
            die(f".flow/{name} is missing. Write it first, as the stage file says")
        return default
    raw = path.read_bytes()
    if name in SIGNED and signing_on(root):
        expected = _signatures(root).get(name)
        actual = hmac.new(_key(root), raw, hashlib.sha256).hexdigest()
        if not expected or not hmac.compare_digest(expected, actual):
            die(f".flow/{name} was changed outside flow, so its proof cannot be trusted. Only flow may write it: run 'flow start --restart' and tell the user")
    try:
        return json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        die(f".flow/{name} is not valid JSON: {error}")


def save(root, name, data):
    folder = state_dir(root)
    target = folder / name
    raw = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd, tmp_path = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        os.replace(tmp_path, target)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    if name in SIGNED:
        _sign(root, name, raw)


def kept_baseline_path(root):
    """The copy of baseline.json flow keeps inside the git folder, out of reach of edits to the working tree."""
    return private_dir(root) / "baseline.json"


def load_kept_baseline(root):
    path = kept_baseline_path(root)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        die(f"{path} is not valid JSON: run 'flow start --restart'")
    return data if isinstance(data, dict) else {}


def save_baseline(root, data):
    save(root, "baseline.json", data)
    replace_text(kept_baseline_path(root), json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def history(root):
    """Every flow start in this checkout, oldest first."""
    path = private_dir(root) / "history.jsonl"
    rows = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    return rows


def add_history(root, row):
    with (private_dir(root) / "history.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


# Settings that decide what a gate accepts. flow start records them; a later change that lets weaker proof through is flagged.
GATE_SETTINGS = (
    "must_fix",
    "could_share",
    "small_lines",
    "max_rounds",
    "break_tests",
    "stops",
    "review",
    "audit",
    "antipatterns",
    "mutation",
    "mutants",
    "mutation_score",
    "test_evidence",
    "verified_review",
    "ui_proof",
    "trusted_reviewers",
)
_BREAK_ORDER = {"never": 0, "full": 1, "always": 2}
_REVIEW_ORDER = {"never": 0, "risky": 1, "always": 2}


def relaxed_settings(before, now):
    """Names and old -> new values of gate settings that now accept weaker proof than at flow start."""
    found = []

    def note(name):
        found.append(f"{name}: {json.dumps(before.get(name))} -> {json.dumps(now.get(name))}")

    for name in ("must_fix", "stops", "review", "audit"):
        if name in before and set(before[name]) - set(now.get(name) or []):
            note(name)
    for name in ("could_share", "mutation_score", "mutants"):
        if name in before and (now.get(name) or 0) < before[name]:
            note(name)
    for name in ("small_lines", "max_rounds"):
        if name in before and (now.get(name) or 0) > before[name]:
            note(name)
    if "break_tests" in before and _BREAK_ORDER.get(now.get("break_tests"), 0) < _BREAK_ORDER.get(before["break_tests"], 0):
        note("break_tests")
    if "verified_review" in before and _REVIEW_ORDER.get(now.get("verified_review"), 0) < _REVIEW_ORDER.get(before["verified_review"], 0):
        note("verified_review")
    if before.get("antipatterns") == "must_fix" and now.get("antipatterns") != "must_fix":
        note("antipatterns")
    if before.get("ui_proof") == "require" and now.get("ui_proof") != "require":
        note("ui_proof")
    if before.get("mutation") == "auto" and now.get("mutation") != "auto":
        note("mutation")
    if "test_evidence" in before and before["test_evidence"] != now.get("test_evidence"):
        note("test_evidence")
    if "trusted_reviewers" in before and set(now.get("trusted_reviewers") or []) - set(before["trusted_reviewers"]):
        note("trusted_reviewers")
    return found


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
    if merged["host"] not in ("", *HOSTS):
        die("setting 'host' is " + ", ".join(HOSTS[:-1]) + " or " + HOSTS[-1])
    if merged["tracker"] not in ("", "linear", "jira", "github", "gitlab", "azure"):
        die("setting 'tracker' is linear, jira, github, gitlab or azure")
    if merged["antipatterns"] not in ("must_fix", "tell"):
        die("setting 'antipatterns' is must_fix or tell")
    if merged["ticket_updates"] not in ("ask", "never"):
        die("setting 'ticket_updates' is ask or never")
    if not isinstance(merged["commands"], dict) or any(
        not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip() for k, v in merged["commands"].items()
    ):
        die('setting \'commands\' maps a check kind to its command, such as {"test": "pytest -q"}')
    if merged["verified_review"] not in ("never", "risky", "always"):
        die("setting 'verified_review' is never, risky or always")
    if merged["mutation"] not in ("auto", "manual"):
        die("setting 'mutation' is auto or manual")
    if merged["ui_proof"] not in ("tell", "require"):
        die("setting 'ui_proof' is tell or require")
    if not isinstance(merged["trusted_reviewers"], list) or not all(isinstance(x, str) and x.strip() for x in merged["trusted_reviewers"]):
        die("setting 'trusted_reviewers' lists the full paths of reviewer CLIs installed where flow would not expect them")
    budget = merged["review_budget_usd"]
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or budget < 0:
        die("setting 'review_budget_usd' is the most the CLI reviews of one flow may cost, in dollars (0: no limit)")
    if isinstance(merged["mutants"], bool) or not isinstance(merged["mutants"], int) or not 1 <= merged["mutants"] <= 50:
        die("setting 'mutants' is a whole number from 1 to 50")
    for key, low in (("small_lines", 1), ("max_rounds", 1), ("max_parallel", 1), ("pr_words", 1), ("pr_diagrams", 0)):
        if key in merged and (isinstance(merged[key], bool) or not isinstance(merged[key], int) or merged[key] < low):
            die(f"setting '{key}' is a whole number from {low} up")
    if not 0 < merged["mutation_score"] <= 1:
        die("setting 'mutation_score' goes from above 0 to 1")
    if merged["test_evidence"]:
        try:
            re.compile(merged["test_evidence"])
        except re.error as error:
            die(f"setting 'test_evidence' is not a valid regular expression: {error}")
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
    """The commit this work is compared against. flow start pins it in the signed baseline, so moving the base branch
    afterwards (git branch -f main HEAD) cannot shrink the diff the gates judge. Without a pin, the branch decides."""
    pinned = str(load_kept_baseline(root).get("base_commit") or "")
    if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", pinned):
        found = git("merge-base", pinned, "HEAD", cwd=root, check=False)
        return found or die(f"the base commit pinned at flow start ({pinned[:12]}) is not in this history: ask the user, then run 'flow start --restart'")
    base = brief.get("base") or die("brief.json needs 'base': the branch or commit this work starts from")
    found = git("merge-base", base, "HEAD", cwd=root, check=False)
    return found or die(f"cannot find the base '{base}'")


def base_moved(root, brief):
    """The commit the base branch points to now, when it is not the one pinned at flow start; else ''."""
    pinned = str(load_kept_baseline(root).get("base_commit") or "")
    now = git("merge-base", str(brief.get("base") or ""), "HEAD", cwd=root, check=False) if brief.get("base") else ""
    return now if pinned and now and now != pinned else ""


def changed_files(root, brief):
    """(path, added, removed) for each changed file. Secret files never show, not even as a deletion of a committed one."""
    raw = git("diff", "--no-ext-diff", "--no-renames", "--numstat", base_commit(root, brief), snapshot_tree(root), cwd=root)
    rows = []
    for line in raw.splitlines():
        added, removed, path = line.split("\t", 2)
        if SECRET_FILE.search(path):
            continue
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
        code_diff = git("diff", "--no-ext-diff", "--no-renames", base, tree, "--", *kept, cwd=root)
        if code_diff:
            parts.append(redact(code_diff))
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


HOSTS = ("github", "gitlab", "bitbucket", "azure")


def host_of(url):
    """github, gitlab, bitbucket or azure from a remote URL's host name, or None."""
    found = re.match(r"(?:[\w+.-]+://)?(?:[^@/]+@)?([^/:]+)", url.strip().lower())
    host = found.group(1) if found else ""
    for name, marks in (("github", ("github",)), ("gitlab", ("gitlab",)), ("bitbucket", ("bitbucket",)), ("azure", ("dev.azure.com", "visualstudio.com"))):
        if any(mark in host for mark in marks):
            return name
    return None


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
