#!/usr/bin/env python3
"""migration helper: checks the evidence and coverage, writes the specs, and creates each issue only once.

Standard library only, Python 3.9+. State lives in .migration, which hides itself from git. The old project is only read.
"""

import argparse
import fnmatch
import json
import os
import re
import shutil
import signal
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keeps the skill's folder clean
from issues import Export, build_order, call, write

TOPICS = ("inputs", "defaults", "permissions", "numbers", "time", "repeats", "errors", "effects", "outside", "data", "settings", "links")
CODE = set(
    [
        "c",
        "cc",
        "cpp",
        "h",
        "hpp",
        "cs",
        "java",
        "kt",
        "kts",
        "scala",
        "groovy",
        "go",
        "rs",
        "swift",
        "m",
        "mm",
        "dart",
        "py",
        "rb",
        "erb",
        "php",
        "phtml",
        "twig",
        "blade",
        "pl",
        "pm",
        "lua",
        "r",
        "jl",
        "ex",
        "exs",
        "erl",
        "clj",
        "hs",
        "ml",
        "fs",
        "vb",
        "bas",
        "cls",
        "frm",
        "js",
        "jsx",
        "mjs",
        "cjs",
        "ts",
        "tsx",
        "mts",
        "cts",
        "vue",
        "svelte",
        "astro",
        "html",
        "htm",
        "xhtml",
        "jsp",
        "asp",
        "aspx",
        "cshtml",
        "ejs",
        "hbs",
        "pug",
        "liquid",
        "cfm",
        "sql",
        "psql",
        "plsql",
        "pks",
        "pkb",
        "prc",
        "trg",
        "cbl",
        "cob",
        "cpy",
        "jcl",
        "rpg",
        "sh",
        "bash",
        "bat",
        "cmd",
        "ps1",
        "graphql",
        "proto",
        "prisma",
    ]
)
TEST_FILE = re.compile(
    r"(^|/)(tests?|__tests__|specs?|e2e|integration_test|fixtures)/|[._-](tests?|spec)\.|(^|/)tests?(_[^/]+)?\.[^/]+$|(^|/)test_[^/]+$|_test\.", re.I
)
NOT_OURS = re.compile(r"(^|/)(node_modules|vendor|bower_components|\.git|\.migration|\.venv|venv|__pycache__)/|\.min\.(js|css)$")
BUILT = re.compile(r"(^|/)(dist|build|target|out)/")
NOT_CODE = set(
    [
        "md",
        "txt",
        "json",
        "yml",
        "yaml",
        "toml",
        "lock",
        "xml",
        "csv",
        "css",
        "scss",
        "sass",
        "less",
        "svg",
        "png",
        "jpg",
        "jpeg",
        "gif",
        "ico",
        "webp",
        "pdf",
        "woff",
        "woff2",
        "ttf",
        "eot",
        "map",
        "log",
        "mp4",
        "mp3",
        "zip",
        "gitignore",
        "editorconfig",
    ]
)
# A secret in a code quote: a key assigned in code ('password' => '...', token || '...'), then the token shapes
# triplepstack-flow's git_ops.SECRET_TEXT knows (tests/test_flow.py keeps the two lists of shapes in step).
SECRET = re.compile(
    r"(?i)(?:pass(?:word|wd)?|secret|token|api_?key|private_?key)\w*['\"]?\)?\s*(?:=>|[:=,]|\|\||\?\?|\?:|\bor\b)\s*['\"][^'\"\s]{6,}"
    r"|-----BEGIN|://[^/\s:]+:[^@\s]+@"
    r"|\bAKIA[0-9A-Z]{12,}|\b(?:sk|pk|rk)_(?:live_\w+|test_[0-9A-Za-z]{8,})"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}|\bglpat-[A-Za-z0-9_-]{16,}|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\bsk-(?:ant|proj|live)?-?[A-Za-z0-9_-]{20,}|\bAIza[0-9A-Za-z_-]{30,}|\bya29\.[0-9A-Za-z_-]{20,}"
    r"|\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{16,}"
    r"|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r"|\bASIA[0-9A-Z]{12,}|\bwhsec_[A-Za-z0-9+/=]{16,}|\blin_(?:api|oauth)_[A-Za-z0-9]{20,}|\bATATT[A-Za-z0-9_=-]{20,}"
    r"|\bnpm_[A-Za-z0-9]{30,}|\bpypi-[A-Za-z0-9_-]{30,}|\bhf_[A-Za-z0-9]{30,}"
)


def die(message):
    sys.exit(f"mig: {message}")


def home():
    """The folder that holds .migration: here or above, or the top of this repository."""
    here = Path.cwd()
    for path in (here, *here.parents):
        if (path / ".migration/map.json").exists():
            return path
    top = call("git", "rev-parse", "--show-toplevel").stdout.strip() if shutil.which("git") else ""
    return Path(top or here)


def folder():
    path = home() / ".migration"
    (path / "flows").mkdir(parents=True, exist_ok=True)
    (path / ".gitignore").write_text("*\n")
    return path


def read(name, default):
    path = folder() / name
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        die(f".migration/{name} is not valid JSON: {error}")


def load():
    data = read("map.json", None)
    if data is None:
        die("there is no map yet. Start with the questions, and read map.md before the first save")
    data["found"] = {f["id"]: read(f"flows/{f['id']}.json", None) for f in data.get("flows", []) if re.fullmatch(r"[\w-]+", str(f.get("id") or ""))}
    return data


# --- evidence -----------------------------------------------------------------


def said(value):
    return bool(str(value or "").strip())


def old_root(data):
    path = Path(os.path.expanduser(str(data.get("old") or "")))
    path = path if path.is_absolute() else home() / path
    return path.resolve() if said(data.get("old")) and path.is_dir() else None


def many(number, word):
    return f"{number} {word}" if number == 1 or word == "security" else f"{number} {word}s"


def flat(text):
    return re.sub(r"\s+", " ", text).strip()


def evidence(root, item, quote=True):
    """What is wrong with the place this item points to, or nothing."""
    if not quote and item.get("at") == "told":
        return ""
    match = re.fullmatch(r"(.+?):(\d+)", str(item.get("at") or ""))
    if not match:
        return "'at' must be file:line" + ("" if quote else ", or told when it is not in the code")
    path, line = (root / match.group(1)).resolve(), int(match.group(2))
    if root not in path.parents or not path.is_file():
        return f"there is no file {match.group(1)} in the old project"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if not 1 <= line <= max(len(lines), 1):
        return f"{match.group(1)} has only {len(lines)} lines"
    if not quote:
        return ""
    code = flat(str(item.get("code") or ""))
    if len(code) < 3:
        return "'code' must quote the old code"
    if len(code) < 6 or len(re.findall(r"\w+|[^\w\s]+", code)) < 2:
        return f"the quote '{code}' is too short to show anything: quote the whole statement the rule comes from"
    if SECRET.search(code):
        return "the quote seems to hold a password or key: quote a part without it"
    if quoted_whole(code, flat(" ".join(lines[max(line - 4, 0) : line + 3 + str(item["code"]).count("\n")]))):
        return ""
    other = next((n for n, text in enumerate(lines, 1) if quoted_whole(code, flat(text))), None)
    return f"'{code[:60]}' is not at {item['at']}" + (f", it is at line {other}" if other else " nor anywhere else in that file")


def quoted_whole(code, text):
    """Whether code appears in text without cutting a name in two: 'tal' inside 'total' is not a quote."""
    word = lambda ch: ch.isalnum() or ch == "_"
    start = text.find(code)
    while start >= 0:
        end = start + len(code)
        cut_before = start > 0 and word(text[start - 1]) and word(code[0])
        cut_after = end < len(text) and word(text[end]) and word(code[-1])
        if not cut_before and not cut_after:
            return True
        start = text.find(code, start + 1)
    return False


def covers(pattern, path):
    return fnmatch.fnmatchcase(path, pattern.rstrip("/") + "/*") or fnmatch.fnmatchcase(path, pattern)


def source_files(data, root, notes=None):
    """The source files of the old project, without tests and other people's code. 'notes' gets what was left out."""
    listed = call("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=root) if shutil.which("git") else None
    if listed and not listed.returncode and listed.stdout:
        names = [n for n in listed.stdout.split("\0") if n and (root / n).is_file()]
    else:
        names = [n for n in (p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) if not BUILT.search(n)]
    scope, also = data.get("scope") or [], data.get("also") or []
    names = [n for n in names if not scope or any(covers(s, n) for s in scope)]
    kind = lambda n: Path(n).suffix[1:].lower()
    ours = [n for n in names if not NOT_OURS.search(n)]
    code = [n for n in ours if kind(n) in CODE or any(covers(a, n) for a in also)]
    if notes is not None:
        notes.append(
            f"{sum(not TEST_FILE.search(n) for n in code)} source files to look at, {sum(bool(TEST_FILE.search(n)) for n in code)} test files, {len(names) - len(ours)} files of others left out"
        )
        strange = sorted({"." + kind(n) if kind(n) else Path(n).name for n in ours if n not in set(code) and kind(n) not in NOT_CODE})
        if strange:
            notes.append(f"not counted as source: {', '.join(strange[:12])}. If one of them is code, add it to 'also' in the map")
    return sorted(n for n in code if not TEST_FILE.search(n))


def nobody_looked(data, root):
    patterns = [i.get("files", "") for i in data.get("ignored", []) if said(i.get("why"))]
    for found in data["found"].values():
        patterns += (found or {}).get("files", [])
    patterns += [e["at"].rpartition(":")[0] for e in data.get("entries", []) if said(e.get("skip")) and ":" in str(e.get("at"))]
    return [n for n in source_files(data, root) if not any(covers(p, n) for p in patterns)]


# --- checks -------------------------------------------------------------------


def ids_ok(items):
    ids = [i.get("id") for i in items]
    return all(re.fullmatch(r"[\w-]+", str(i or "")) for i in ids) and len(set(ids)) == len(ids)


def check_inventory(data, root):
    problems, notes = [], []
    for field, ask in (("why", "why they migrate"), ("new", "what it moves to"), ("name", "a name")):
        if not said(data.get(field)):
            problems.append(f"the map has no '{field}': ask {ask}")
    entries, flows = data.get("entries", []), data.get("flows", [])
    for kind, items in (("entries", entries), ("flows", flows)):
        if not items:
            problems.append(f"the map has no {kind} yet")
        if not ids_ok(items):
            return problems + [f"every one of the {kind} needs its own id, with letters and numbers"], notes
    known = {f["id"] for f in flows}
    for entry in entries:
        name = f"entry {entry['id']} ({entry.get('what') or 'no name'})"
        wrong = evidence(root, entry, quote=False)
        if wrong:
            problems.append(f"{name}: {wrong}")
        if not said(entry.get("what")):
            problems.append(f"{name}: say what it is, such as POST /cart")
        if said(entry.get("skip")) == said(entry.get("flow")):
            problems.append(f"{name} needs a flow, or a reason to skip it")
        elif said(entry.get("flow")) and entry["flow"] not in known:
            problems.append(f"{name}: there is no flow {entry['flow']}")
    for flow in flows:
        name = f"flow {flow['id']} ({flow.get('name') or 'no name'})"
        missing = [part for part in ("name", "who", "steps") if not flow.get(part)]
        if missing:
            problems.append(f"{name} is missing: {', '.join(missing)}")
        if flow.get("confirmed") is not True:
            problems.append(f"{name}: play it back and ask the user what is wrong or missing")
        if not any(e.get("flow") == flow["id"] for e in entries):
            problems.append(f"{name} has no entry: how does it start?")
    return problems, notes


def check_flow(data, root, flow):
    found, where = data["found"].get(flow["id"]), f".migration/flows/{flow['id']}.json"
    if found is None:
        return [f"flow {flow['id']} is not explored yet: write {where}"], []
    problems, notes = [], []
    features, findings, prefix = found.get("features", []), found.get("findings", []), flow["id"] + "-"
    if not features:
        problems.append(f"{flow['id']} has no features")
    files, there = found.get("files", []), source_files(data, root)
    if not files:
        problems.append(f"{flow['id']} has no 'files': list the ones you read")
    for pattern in files:
        if pattern.lstrip("./").startswith("*"):
            problems.append(f"{flow['id']}: '{pattern}' in 'files' is too wide. Start with a folder")
        else:
            candidate = (root / pattern).resolve()
            in_root = root in candidate.parents and candidate.is_file()
            if not in_root and not any(covers(pattern, n) for n in there):
                problems.append(f"{flow['id']}: '{pattern}' in 'files' matches nothing")
    if not ids_ok(features + findings) or not all(str(i["id"]).startswith(prefix) for i in features + findings):
        return problems + [f"in {where} every feature and finding needs its own id that starts with {prefix}"], notes
    entries = {str(e.get("id")) for e in data.get("entries", []) if e.get("flow") == flow["id"]}
    used = {e for f in features for e in f.get("entries", [])}
    problems += [f"entry {e} belongs to {flow['id']}, but no feature has it" for e in sorted(entries - used)]
    problems += [f"a feature of {flow['id']} has the entry {e}, which is not in this flow" for e in sorted(used - entries)]
    for feature in features:
        name = f"{feature['id']} ({feature.get('title') or 'no title'})"
        if not said(feature.get("title")):
            problems.append(f"{name} has no title")
        if not said(feature.get("used")):
            problems.append(f"{name}: does anyone still use it? Say how you know in 'used'")
        if feature.get("move") not in ("yes", "no"):
            problems.append(f"{name}: 'move' is yes or no")
        elif feature["move"] == "no":
            if not said(feature.get("why_not")):
                problems.append(f"{name} does not move: say why in 'why_not'")
            continue
        if not said(feature.get("today")):
            problems.append(f"{name}: say what it does today")
        if not feature.get("rules"):
            problems.append(f"{name} has no rules")
        for rule in feature.get("rules", []):
            label = f"{name}, rule '{str(rule.get('text'))[:50]}'"
            wrong = evidence(root, rule)
            if wrong:
                problems.append(f"{label}: {wrong}")
            if not said(rule.get("text")) or not said(rule.get("example")):
                problems.append(f"{label} needs a text and an example that can be run on both versions")
    moving = {f["id"]: f.get("move") for f in features}
    for item in findings:
        what = str(item.get("what") or "says nothing")
        name = f"{item['id']} ({what if len(what) < 90 else what[:87] + '...'})"
        for field, allowed in (
            ("kind", ("caveat", "bug", "security")),
            ("topic", TOPICS),
            ("proof", ("ran", "read", "user")),
            ("decision", ("keep", "fix", "drop", "later")),
        ):
            if item.get(field) not in allowed:
                problems.append(f"{name}: '{field}' is one of {', '.join(allowed)}")
        if not said(item.get("what")):
            problems.append(f"{name}: say what happens today")
        if item.get("feature") not in moving:
            problems.append(f"{name}: '{item.get('feature')}' is not a feature of this flow")
        if item.get("proof") != "user":
            wrong = evidence(root, item)
            if wrong:
                problems.append(f"{name}: {wrong}")
        if item.get("decision") == "fix" and not said(item.get("instead")):
            problems.append(f"{name}: say in 'instead' what should happen")
        if item.get("decision") in ("keep", "fix") and moving.get(item.get("feature")) == "yes" and not said(item.get("example")):
            problems.append(f"{name} needs an example that can be run on both versions")
        if item.get("kind") == "bug" and item.get("proof") == "read":
            notes.append(f"not reproduced, only read: {name}")
        if item.get("decision") == "later":
            notes.append(f"not decided yet: {name}")
        if item.get("kind") == "security":
            notes.append(f"security, tell the user now: {name}")
            if item.get("decision") == "keep":
                notes.append(f"a security problem would be carried over: {name}")
    looked = found.get("looked", {})
    missing = [t for t in TOPICS if not said(looked.get(t))]
    if missing:
        problems.append(f"{flow['id']}: nobody looked at {', '.join(missing)}")
    if found.get("decided") is not True:
        problems.append(f"{flow['id']}: show the user what you found and what you suggest, and let them decide")
    return problems, notes


def moving_features(data):
    return [{**f, "flow": fid} for fid, found in data["found"].items() for f in (found or {}).get("features", []) if f.get("move") == "yes"]


def check_all(data, root):
    problems, notes = check_inventory(data, root)
    if not ids_ok(data.get("entries", [])) or not ids_ok(data.get("flows", [])):
        return problems, notes
    if not all(map(said, (data.get("switch"), data.get("must_keep")))):
        problems.append("ask how they switch over and back ('switch'), and what must not break ('must_keep')")
    for flow in data.get("flows", []):
        if flow.get("id") in data["found"]:
            more, less = check_flow(data, root, flow)
            problems, notes = problems + more, notes + less
    unseen = nobody_looked(data, root)
    if unseen:
        problems.append(
            f"{len(unseen)} source files that nobody looked at. Add them to a flow, or to 'ignored' with a reason. See mig files. The first: {', '.join(unseen[:5])}"
        )
    if problems:
        return problems, notes
    features = moving_features(data)
    known = {f["id"] for f in features}
    lost = [f"{f['id']} needs {n}, which does not exist or does not move" for f in features for n in f.get("needs", []) if n not in known]
    circle = build_order(features)[1] if not lost else []
    if circle:
        lost.append(f"these features wait for each other: {', '.join(circle)}")
    titles = [t.strip().lower() for t in [f["title"] for f in features] + [f["name"] for f in data["flows"]]]
    lost += [f"two flows or features are called '{t}'" for t in sorted({t for t in titles if titles.count(t) > 1})]
    if not features:
        lost.append("nothing moves")
    return lost, notes


def cmd_check(args):
    data = load()
    root = old_root(data) or die("'old' in the map is not a folder: ask where the old project is")
    if args.part == "inventory":
        problems, notes = check_inventory(data, root)
        source_files(data, root, notes)
    elif args.part:
        flow = next((f for f in data.get("flows", []) if f.get("id") == args.part), None) or die(f"there is no flow {args.part}")
        problems, notes = check_flow(data, root, flow)
    else:
        problems, notes = check_all(data, root)
    for note in notes:
        print("note:", note)
    print("NOT READY" if problems else "READY")
    for problem in problems:
        print("-", problem)
    sys.exit(bool(problems))


def cmd_files(args):
    data = load()
    unseen = nobody_looked(data, old_root(data) or die("'old' in the map is not a folder"))
    print("\n".join(unseen) if unseen else "every source file is in a flow or ignored with a reason")


# --- specs --------------------------------------------------------------------


def heads(plain):
    return (lambda t: f"\n{t}\n") if plain else (lambda t: f"\n## {t}\n")


def tidy(lines):
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def sentence(text):
    return text if text.rstrip()[-1:] in ".!?" else text.rstrip() + "."


def feature_text(data, feature, keys, plain=False, security=True):
    """The spec of one feature. 'plain' is for places that show markdown signs as they are."""
    head, quote = heads(plain), (lambda c: flat(c)) if plain else (lambda c: f"`` {flat(c)} ``")
    flow = next(f for f in data["flows"] if f["id"] == feature["flow"])
    mine = [i for i in data["found"][flow["id"]].get("findings", []) if i["feature"] == feature["id"]]
    hidden = [i for i in mine if i["kind"] == "security" and not security]
    mine = [i for i in mine if i not in hidden]
    key = f" ({keys[flow['id']]})" if flow["id"] in keys else ""
    lines = [f'Part of the flow "{flow["name"]}"{key}, for: {flow["who"]}.', "", feature["today"], head("Acceptance criteria")]
    places = [f"- {e['what']}: {e['at']}" for e in data["entries"] if e["id"] in feature.get("entries", [])]
    checks = [(r, sentence(r["text"])) for r in feature["rules"]]
    checks += [(i, f"Same as today: {sentence(i['what'])}") for i in mine if i["decision"] == "keep"]
    checks += [(i, f"Changed on purpose: {sentence(i['instead'])} Today: {sentence(i['what'])}") for i in mine if i["decision"] == "fix"]
    for number, (item, text) in enumerate(checks, 1):
        doubt = " (only read in the code, not reproduced)" if item.get("proof") == "read" and item.get("kind") == "bug" else ""
        lines.append(f"- AC{number}: {text} Example: {item['example']}{doubt}")
        if said(item.get("at")):
            places.append(f"- AC{number}: {item['at']} {quote(item['code'])}")
    lines += [head("How to check"), 'Run every example on the old and on the new version. Only what is marked "changed on purpose" may differ.']
    for title, choice in (("Left behind on purpose", "drop"), ("Not decided yet", "later")):
        chosen = [f"- {i['what']}" + (f" ({i['at']})" if said(i.get("at")) else "") for i in mine if i["decision"] == choice]
        lines += [head(title), *chosen] if chosen else []
    if hidden:
        lines += [
            head("Before you start"),
            f"Ask whoever runs the migration about {', '.join(i['id'] for i in hidden)}. It is left out of this text on purpose.",
        ]
    lines += [head("In the old code"), *places]
    if feature.get("needs"):
        lines += [head("Needs first"), ", ".join(keys.get(n, n) for n in feature["needs"])]
    return tidy(lines)


def flow_text(data, flow, plain=False):
    head = heads(plain)
    features = data["found"][flow["id"]]["features"]
    lines = [f"For: {flow['who']}.", ""] + [f"{n}. {step}" for n, step in enumerate(flow["steps"], 1)]
    lines += [head("Features to move"), *(f"- {f['title']}" for f in features if f["move"] == "yes")]
    staying = [f"- {f['title']}: {f['why_not']}" for f in features if f["move"] == "no"]
    lines += [head("Not moving"), *staying] if staying else []
    lines += [head("Must not break"), *(f"- {k}" for k in data["must_keep"]), head("Switching over"), data["switch"]]
    return tidy(lines)


def ready_data():
    data = load()
    problems, notes = check_all(data, old_root(data) or die("'old' in the map is not a folder"))
    if problems:
        die("the map is not ready. Run check first")
    return data, build_order(moving_features(data))[0], notes


MARK = "<!-- written by mig show, which replaces this file the next time it runs -->"


def spec_name(flow):
    slug = re.sub(r"[^\w]+", "-", flow["name"].lower()).strip("-")
    return f"{flow['id']}-{slug}.md"


def cmd_show(args):
    data, order, _ = ready_data()
    place = Path(args.out) if args.out else folder() / "specs"
    place.mkdir(parents=True, exist_ok=True)
    if not args.out:
        for old in place.glob("*.md"):
            old.unlink()
    targets = ["index.md"] + [spec_name(flow) for flow in data["flows"]]
    theirs = [n for n in targets if (place / n).exists() and not (place / n).read_text(encoding="utf-8", errors="replace").startswith(MARK)]
    if theirs:
        die(f"{', '.join(theirs)} in {place} was not written by mig show, so it stays. Choose another --out folder, or move the file")
    index = [
        f"# {data['name']}",
        "",
        f"**Why:** {data['why']}",
        "",
        f"**Moves to:** {data['new']}",
        "",
        f"**Switching over:** {data['switch']}",
        "",
        "**Must not break:**",
        "",
        *(f"- {k}" for k in data["must_keep"]),
        "",
        "## Flows",
        "",
    ]
    for flow in data["flows"]:
        file = spec_name(flow)
        mine = [f for f in order if f["flow"] == flow["id"]]
        text = [f"# {flow['id']}. {flow['name']}", "", flow_text(data, flow)]
        text += [part for f in mine for part in (f"# {f['id']}. {f['title']}", "", feature_text(data, f, {}))]
        write(place / file, MARK + "\n\n" + "\n".join(text))
        found = data["found"][flow["id"]].get("findings", [])
        count = {k: sum(i["kind"] == k for i in found) for k in ("caveat", "bug", "security")}
        index.append(f"- [{flow['id']}. {flow['name']}]({file}): {many(len(mine), 'feature')}, " + ", ".join(many(count[k], k) for k in count))
    skipped = [f"- {e['what']}: {e['skip']}" for e in data["entries"] if said(e.get("skip"))]
    index += ["", "## Entries that do not move", "", *skipped] if skipped else []
    ignored = [f"- {i['files']}: {i['why']}" for i in data.get("ignored", [])]
    index += ["", "## Files nobody studied, on purpose", "", *ignored] if ignored else []
    write(place / "index.md", MARK + "\n\n" + "\n".join(index) + "\n")
    print("\n".join(line for line in index if line.startswith("- [")).replace("- [", "- ").replace("](", " ("))
    print("build order:")
    listing(data, order, {})
    print("specs written to", os.path.relpath(place))


def listing(data, items, made):
    for number, item in enumerate(items, 1):
        needs = f", after {', '.join(item['needs'])}" if item.get("needs") else ""
        inside = f" (in {item['flow']}{needs})" if item.get("flow") else " (flow)"
        done = f" [already created: {made[item['id']]['key']}]" if item["id"] in made else ""
        print(f"{number}. {item['id']} {item.get('title') or item['name']}{inside}{done}")


# --- export -------------------------------------------------------------------


class Specs:
    """What issues.py needs to know to export the specs."""

    prog, word, folder = "mig", "specs", staticmethod(folder)

    def ready(self):
        data, _, notes = ready_data()
        return data, notes

    def options(self, args):
        return {"flow_type": args.flow_type, "flat": args.flat, "security": args.with_security}

    def items(self, data, now):
        """Each flow comes just before its first feature."""
        flows, out, there = {f["id"]: f for f in data["flows"]}, [], set()
        for feature in build_order(moving_features(data))[0]:
            if not now["flat"] and feature["flow"] not in there:
                there.add(feature["flow"])
                out.append({"id": feature["flow"], "title": flows[feature["flow"]]["name"]})
            out.append({**feature, "under": "" if now["flat"] else feature["flow"]})
        return out

    def text(self, data, item, keys, now, plain):
        if "flow" in item:
            return feature_text(data, item, keys, plain, now["security"])
        return flow_text(data, next(f for f in data["flows"] if f["id"] == item["id"]), plain)

    def listing(self, data, items, made):
        listing(data, items, made)

    def kind(self, item, now):
        default = {"jira": ("Epic", "Story"), "azure": ("Epic", "User Story")}.get(now["to"], ("", ""))
        return (now["type"] or default[1]) if "flow" in item else (now["flow_type"] or default[0])

    def warnings(self, data, now):
        hidden = [i["id"] for found in data["found"].values() for i in found.get("findings", []) if i["kind"] == "security"]
        said_where = "are written in full" if now["security"] else "are left out of the text"
        return [f"security findings {', '.join(hidden)} {said_where}"] if hidden else []


def main():
    parser = argparse.ArgumentParser(prog="mig", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(required=True)
    check = commands.add_parser("check", help="what is missing: 'inventory', one flow such as F1, or everything")
    check.add_argument("part", nargs="?", default="")
    check.set_defaults(run=cmd_check)
    commands.add_parser("files", help="source files that nobody looked at").set_defaults(run=cmd_files)
    show = commands.add_parser("show", help="writes one spec per flow and lists the features in build order")
    show.add_argument("--out", default="", help="folder for the specs. Default: .migration/specs")
    show.set_defaults(run=cmd_show)
    export = Export(Specs()).add_commands(commands)
    export.add_argument("--flow-type", default="", help="work type of a flow. In Jira: Epic")
    export.add_argument("--flat", action="store_true", help="only the features, without a parent issue for each flow")
    export.add_argument("--with-security", action="store_true", help="write security findings in the text")
    args = parser.parse_args()
    try:
        args.run(args)
    except (AttributeError, KeyError, TypeError) as error:
        die(f"the map does not have the shape of map.md ({type(error).__name__}: {error})")


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # agents often pipe this into head
    main()
