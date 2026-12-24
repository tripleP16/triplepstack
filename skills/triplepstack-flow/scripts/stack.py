"""Finds the versions a project uses, picks the advice that fits them, and runs advisory antipattern checks on changed lines.

Native AST linters (ruff, eslint, tsc, dart analyze) are primary; regex spots here are a supplementary layer.
A stack flavor is <name>.md, with <name>.json beside it for the antipatterns. See flavors/stacks/TEMPLATE.md.
"""

import fnmatch
import json
import re
import subprocess
import textwrap
from pathlib import Path

VENDOR = {"node_modules", "vendor", ".venv", "venv", ".dart_tool", "build", "dist", ".nuxt", ".output"}
NUMBER = r"(\d+\.\d+(?:\.\d+)?)"
PYTHON_FILES = ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile", ".python-version", "manage.py")
GENERATED = re.compile(r"\.(?:g|gr|freezed|mocks|gen|generated|pb|min)\.\w+$|__snapshots__/|_pb2\.py$")
# The Dart version inside each Flutter release, from the DEPS file of flutter/flutter.
FLUTTER_OF_DART = {
    "3.4": "3.22",
    "3.5": "3.24",
    "3.6": "3.27",
    "3.7": "3.29",
    "3.8": "3.32",
    "3.9": "3.35",
    "3.10": "3.38",
    "3.11": "3.41",
    "3.12": "3.44",
    "3.13": "3.47",
    "3.14": "3.50",
}
COMMENT = ("//", "#", "*", "/*", "<!--", "{#", "--")


def parts(version):
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def older(version, limit):
    """Whether a version comes before a limit such as 3.5, comparing only as many numbers as the limit has."""
    limit = parts(limit)
    return parts(version)[: len(limit)] < limit


def fits(version, since, before):
    return not (since and older(version, since)) and not (before and not older(version, before))


def project_files(root):
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root, capture_output=True, text=True).stdout
    return sorted({p for p in listed.split("\0") if p and not VENDOR & set(Path(p).parts[:-1])}, key=lambda p: (p.count("/"), p))


def read(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def first(pattern, text, flags=re.M | re.I):
    found = re.search(pattern, text, flags)
    return next((g for g in found.groups() if g), None) if found else None


def lowest(text):
    """The lowest version a range such as '>=3.10,<4' or '^3.9.0' allows."""
    return first(r"(?:>=|\^|~=|~|==)\s*" + NUMBER, text) or first(NUMBER, text)


def depth(name):
    return name.count("/")


# --- versions: each returns [(version, where it was found, whether it is exact, how deep in the project)] ---


def npm_versions(root, files, package, through):
    found = []
    for name in (f for f in files if Path(f).name == "package.json"):
        try:
            data = json.loads(read(root / name))
        except json.JSONDecodeError:
            continue
        wanted = {k: v for part in ("dependencies", "devDependencies", "peerDependencies") for k, v in (data.get(part) or {}).items()}
        if package not in wanted and not (set(through) & set(wanted)):
            continue
        found.append((npm_version(root, (root / name).parent, package) or range_version(name, wanted.get(package))) + (depth(name),))
    return found


def npm_version(root, folder, package):
    name = re.escape(package)
    for here in (folder, *folder.parents):
        installed = read(here / "node_modules" / package / "package.json")
        if installed:
            try:
                ver = json.loads(installed).get("version")
            except json.JSONDecodeError:
                ver = None
            if isinstance(ver, str) and ver.strip():
                return ver.strip(), "node_modules", True
        locks = (
            ("package-lock.json", rf'"node_modules/{name}": \{{\s*"version": "{NUMBER}'),
            ("pnpm-lock.yaml", rf"^ +'?{name}'?:\n +specifier: [^\n]*\n +version: '?{NUMBER}|^ +'?/?{name}@{NUMBER}"),
            ("yarn.lock", rf'^"?{name}@[^\n]*:\n +version:? "?{NUMBER}'),
            ("bun.lock", rf'"{name}": \["{name}@{NUMBER}'),
            ("pnpm-workspace.yaml", rf"^ +'?{name}'?: ['\"]?[\^~]?{NUMBER}"),
        )
        for lock, pattern in locks:
            version = first(pattern, read(here / lock))
            if version:
                return version, lock, True
        if here == root:
            return None
    return None


def range_version(name, wanted):
    return lowest(wanted or "") or "", name, False


def pypi_versions(root, files, package):
    name, found = re.escape(package), []
    for path in files:
        base, text = Path(path).name, None
        if base in ("uv.lock", "poetry.lock", "pdm.lock"):
            text, exact = first(rf'^name = "{name}"\nversion = "{NUMBER}', read(root / path)), True
        elif base == "Pipfile.lock":
            text, exact = first(rf'"{name}": \{{.*?"version": "=={NUMBER}', read(root / path), re.S | re.I), True
        elif re.fullmatch(r".*requirements.*\.(txt|in)", base) or Path(path).parent.name == "requirements" and base.endswith((".txt", ".in")):
            line = first(rf"^\s*({name}(?:\[[^\]]*\])?\s*(?:[=~><!^].*)?)$", read(root / path))
            text, exact = (lowest(line) or "") if line else None, bool(line and "==" in line)
        elif base in ("pyproject.toml", "Pipfile"):
            text = read(root / path)
            line = first(rf"[\"']({name}(?:\[[^\]]*\])?\s*(?:[=~><!^;][^\"']*)?)[\"']", text) or first(rf"^\s*({name}\s*=.*)$", text)
            text, exact = (lowest(line) or "") if line else None, False
        if text is not None:
            found.append((text, path, exact, depth(path)))
    exact = [f for f in found if f[2]]
    return exact or found


def python_versions(root, files):
    if not any(Path(f).name in PYTHON_FILES or re.fullmatch(r"requirements.*\.txt", Path(f).name) for f in files):
        return []
    # The oldest version the project promises to support decides which syntax is allowed.
    rules = (
        ("pyproject.toml", r"requires-python\s*=\s*[\"']([^\"']+)|^python\s*=\s*[\"']([^\"']+)"),
        ("setup.cfg", r"python_requires\s*=\s*(.+)"),
        ("setup.py", r"python_requires\s*=\s*[\"']([^\"']+)"),
        (".python-version", r"^(?:cpython-)?(\d+\.\d+.*)$"),
        ("Pipfile", r"python_version\s*=\s*[\"']([^\"']+)"),
        ("Dockerfile", r"^FROM (?:\S+/)?python:(\S+)"),
    )
    for base, pattern in rules:
        found = [(lowest(first(pattern, read(root / f)) or ""), f, False, depth(f)) for f in files if Path(f).name == base]
        found = [f for f in found if f[0]]
        if found:
            return found
    return [("", "", False, 0)]


def dart_versions(root, files):
    # The lower bound is the language version, so newer syntax does not compile even with a newer SDK.
    return [(dart_language(read(root / f)), f, True, depth(f)) for f in files if Path(f).name == "pubspec.yaml"]


def dart_language(pubspec):
    return lowest(first(r"^environment:[ \t]*\n(?:[ \t]+.*\n)*?[ \t]+sdk:[ \t]*(.+)$", pubspec) or "") or ""


def flutter_versions(root, files):
    apps = [f for f in files if Path(f).name == "pubspec.yaml" and re.search(r"^\s+sdk:\s*flutter\s*$", read(root / f), re.M)]
    found = []
    for app in apps:
        folder = (root / app).parent
        pinned = first(r'"flutter"(?:SdkVersion)?"?:\s*"' + NUMBER, read(folder / ".fvmrc") or read(root / ".fvmrc"))
        wanted = first(r"^environment:[ \t]*\n(?:[ \t]+.*\n)*?[ \t]+flutter:[ \t]*(.+)$", read(root / app))
        locked = first(r"^sdks:[ \t]*\n(?:[ \t]+.*\n)*?[ \t]+flutter:[ \t]*(.+)$", read(folder / "pubspec.lock"))
        dart = ".".join(dart_language(read(root / app)).split(".")[:2])
        by_dart = FLUTTER_OF_DART.get(dart) or (max(FLUTTER_OF_DART.values(), key=parts) if dart and not older(dart, "3.15") else "")
        options = [(lowest(wanted or "") or "", app), (lowest(locked or "") or "", "pubspec.lock"), (by_dart, f"Dart {dart} in {app}")]
        if pinned:
            found.append((pinned, ".fvmrc", True, depth(app)))
        else:
            best = max(options, key=lambda o: parts(o[0]))
            found.append((best[0], best[1] if best[0] else app, False, depth(app)))
    return found


def go_versions(root, files):
    # The 'go X.Y' directive in go.mod sets the Go language version the compiler enforces.
    found = []
    for path in files:
        if Path(path).name != "go.mod":
            continue
        ver = first(r"^go\s+" + NUMBER, read(root / path)) or ""
        found.append((ver, path, bool(ver), depth(path)))
    return found


def _first_found(root, files, rules):
    """For each project file a rule names, the first version its pattern finds: [(version, file, exact, depth)]."""
    found = []
    for path in files:
        for base, pattern, exact in rules:
            if fnmatch.fnmatch(Path(path).name, base):
                ver = first(pattern, read(root / path)) or ""
                if ver:
                    found.append((ver, path, exact, depth(path)))
                break
    return found


def rust_versions(root, files):
    # rust-version is the oldest compiler a crate promises to build on, so newer syntax and std items are off limits;
    # a pinned toolchain names the compiler in use when no crate says.
    return _first_found(
        root,
        files,
        (
            ("Cargo.toml", r"^\s*rust-version\s*=\s*[\"']" + NUMBER, False),
            ("rust-toolchain.toml", r"^\s*channel\s*=\s*[\"']" + NUMBER, True),
            ("rust-toolchain", r"^\s*" + NUMBER + r"\s*$", True),
        ),
    )


def java_versions(root, files):
    # The release the compiler targets decides which language features and APIs the code may use.
    whole = r"(\d+(?:\.\d+)?)"
    return _first_found(
        root,
        files,
        (
            ("pom.xml", r"<maven\.compiler\.release>\s*" + whole + r"|<java\.version>\s*" + whole + r"|<maven\.compiler\.source>\s*(?:1\.)?" + whole, True),
            (
                "build.gradle*",
                r"JavaLanguageVersion\.of\(\s*" + whole + r"|JavaVersion\.VERSION_(?:1_)?(\d+)|(?:source|target)Compatibility\s*=\s*['\"]?(?:1\.)?" + whole,
                True,
            ),
            (".java-version", r"^\s*(?:1\.)?" + whole, True),
            (".sdkmanrc", r"^\s*java\s*=\s*" + whole, True),
        ),
    )


def dotnet_versions(root, files):
    # The target framework (net8.0) decides the runtime APIs and the default C# version.
    return _first_found(
        root,
        files,
        (
            # the first netN.N listed: a library that targets several must compile for each
            ("*.csproj", r"<TargetFrameworks?>[^<]*?\bnet(\d+\.\d+)", True),
            ("Directory.Build.props", r"<TargetFrameworks?>[^<]*?\bnet(\d+\.\d+)", True),
            ("global.json", r'"version"\s*:\s*"(\d+\.\d+)', False),
        ),
    )


def gem_versions(root, files, gem):
    # Gemfile.lock names the version installed; the Gemfile only a range.
    pattern = re.escape(gem)
    locked = _first_found(root, files, (("Gemfile.lock", r"^    " + pattern + r" \(" + NUMBER + r"\)", True),))
    return locked or _first_found(root, files, (("Gemfile", r"^\s*gem\s+['\"]" + pattern + r"['\"]\s*,\s*['\"][~>=<\s]*" + NUMBER, False),))


def versions(root, files, source):
    kind, _, rest = source.partition(":")
    name, _, through = rest.partition(" through ")
    if kind == "npm":
        return npm_versions(root, files, name, through.split())
    if kind == "pypi":
        return pypi_versions(root, files, name)
    if kind == "gem":
        return gem_versions(root, files, name)
    readers = {"python": python_versions, "dart": dart_versions, "flutter": flutter_versions, "go": go_versions}
    readers.update(rust=rust_versions, java=java_versions, dotnet=dotnet_versions)
    return readers[kind](root, files)


# --- flavors ------------------------------------------------------------------


def header(path):
    """The part between the first two --- lines: single values, and the list under 'match'."""
    head = re.match(r"---\n(.*?)\n---\n", read(path), re.S)
    text = head.group(1) if head else ""
    values = {k: v.strip() for k, v in re.findall(r"^(\w+):[ \t]*(\S.*)$", text, re.M)}
    values["match"] = [r.strip("\"'").split(" contains ", 1) for r in re.findall(r"^\s*-\s*(.+?)\s*$", text, re.M)]
    return values


def matches(root, files, rules):
    """Whether a 'match' rule fits a project file. Paths are from the root, and fnmatch's '*' crosses folders on purpose:
    '*.csproj' fits api/Api.csproj, 'Cargo.toml' fits only the root file, and '**/x' fits x at any depth."""
    for rule in rules:
        pattern, needle = rule[0], rule[1].strip("\"'") if len(rule) > 1 else None
        for name in files:
            if (
                fnmatch.fnmatch(name, pattern)
                or fnmatch.fnmatch("/" + name, "/" + pattern.replace("**/", "*/"))
                or fnmatch.fnmatch(name, pattern.replace("**/", ""))
            ) and (needle is None or needle in read(root / name)):
                return True
    return False


class Stack:
    def __init__(self, root, files, path, forced=None):
        self.path, self.name, self.head = path, path.stem, header(path)
        self.found = versions(root, files, self.head["version"]) if "version" in self.head else []
        self.used = bool(self.found) or matches(root, files, self.head["match"])
        known = sorted({f[0] for f in self.found if f[0]}, key=parts)
        # The project closest to the root decides. Among equals, the oldest.
        main = min((f for f in self.found if f[0]), key=lambda f: (f[3], parts(f[0])), default=None)
        self.root, self.files = root, files
        self.version = forced or (main[0] if main else "")
        self.others = [v for v in known if v != self.version] if not forced else []
        self.where = (
            "settings" if forced else next((f"{w}" + ("" if exact else ", lowest allowed") for v, w, exact, _ in self.found if v and v == self.version), "")
        )

    def title(self):
        return f"{self.name} {self.version or '(version unknown)'}" + (f" ({self.where})" if self.where else "")

    def advice(self):
        """The flavor without the sections for other versions."""
        text = re.sub(r"\A---\n.*?\n---\n+", "", read(self.path), flags=re.S)
        kept = []
        for section in re.split(r"(?m)^(?=## )", text):
            rule = re.match(r"## (?:From (\d[\d.]*))?(?:, before |Before )?(\d[\d.]*)?\s*$", section.split("\n", 1)[0])
            if not self.version or not rule or not (rule.group(1) or rule.group(2)) or fits(self.version, rule.group(1), rule.group(2)):
                kept.append(section.rstrip())
        notes = []
        checked = self.head.get("checked")
        if not self.version:
            notes.append("The version is not written down in this project. Find it out first: some sections below do not apply to every version.")
        elif checked and parts(self.version)[:2] > parts(checked)[:2]:
            notes.append(
                f"This project is newer than the advice, which was checked up to {checked}. Read what changed first: {self.head.get('news', 'the release notes')}"
            )
        if self.others:
            notes.append(f"Other parts of this project use {', '.join(self.others)}. For those, run flow stack --version {self.name}={self.others[-1]}")
        return "\n\n".join([f"{kept[0]}\n\nThis project: {self.title()}." + "".join(f"\n**{n}**" for n in notes), *kept[1:]])

    def spots(self):
        path = self.path.with_suffix(".json")
        items = json.loads(read(path)) if path.exists() else []
        return [i for i in items if self.applies(i)]

    def applies(self, spot):
        if (spot.get("from") or spot.get("before")) and not (self.version and fits(self.version, spot.get("from"), spot.get("before"))):
            return False
        other = spot.get("unless_project")
        return not other or not any(re.search(other["has"], read(self.root / f), re.M) for f in self.files if fnmatch.fnmatch("/" + f, "*/" + other["files"]))


def function_around(rows, index):
    """The 'def' line of the Python function a line belongs to."""
    depth = len(rows[index]) - len(rows[index].lstrip())
    for row in reversed(rows[:index]):
        indent = len(row) - len(row.lstrip())
        if row.strip() and indent < depth:
            if re.match(r"\s*(?:async\s+)?def\s", row):
                return row
            depth = indent
    return ""


def _blank_preserve_newlines(match):
    return "".join("\n" if ch == "\n" else " " for ch in match.group(0))


C_LIKE_SOURCE = {
    ".ts",
    ".tsx",
    ".mts",
    ".cts",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".dart",
    ".vue",
    ".svelte",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".kts",
    ".swift",
    ".scala",
    ".groovy",
    ".cs",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".hpp",
    ".m",
    ".php",
    ".proto",
}
HASH_SOURCE = {
    ".py",
    ".pyi",
    ".rb",
    ".rake",
    ".ex",
    ".exs",
    ".sh",
    ".bash",
    ".zsh",
    ".yml",
    ".yaml",
    ".tf",
    ".tfvars",
    ".hcl",
    ".toml",
    ".pl",
    ".r",
    ".cfg",
    ".ini",
    ".gemspec",
}
_C_LEXEME = r'("(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\])*`)|(/\*[\s\S]*?\*/|//[^\n]*)'
_HASH_LEXEME = r'("""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')|(#[^\n]*)'
_SQL_LEXEME = r"('(?:''|[^'])*'|\"(?:\"\"|[^\"])*\")|(/\*[\s\S]*?\*/|--[^\n]*)"


def mask_comments(text, name, skip_strings=False):
    """Blank block and inline comments (and optionally string literals) while preserving line numbers. One pass per
    language, so a string holding '//', '#' or '--' never starts a comment."""
    path = Path(name)
    suffix, base = path.suffix.lower(), path.name.lower()
    if suffix in C_LIKE_SOURCE:
        if suffix in (".vue", ".svelte"):
            text = re.sub(r"<!--.*?-->", _blank_preserve_newlines, text, flags=re.S)
        lexeme = _C_LEXEME
    elif (
        suffix in HASH_SOURCE
        or base in ("dockerfile", "containerfile", "makefile", "gemfile", "rakefile")
        or base.startswith(("dockerfile.", "containerfile."))
    ):
        lexeme = _HASH_LEXEME
    elif suffix == ".sql":
        lexeme = _SQL_LEXEME
    else:
        return text
    return re.sub(
        lexeme,
        lambda m: (_blank_preserve_newlines(m) if skip_strings else m.group(0)) if m.group(1) else _blank_preserve_newlines(m),
        text,
    )


def dedent_vue_scripts(text):
    """Normalize common indentation inside <script ...> blocks in .vue files while preserving line numbers."""

    def repl(match):
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)
        return open_tag + textwrap.dedent(body) + close_tag

    return re.sub(r"(<script\b[^>]*>\n)(.*?)([ \t]*</script>)", repl, text, flags=re.S | re.I)


def find_spots(stacks, root, added):
    """Advisory antipatterns that touch a changed line. 'added' is {file: set of line numbers}."""
    hits, wanted = [], [(stack, stack.spots()) for stack in stacks]
    for name, lines in sorted(added.items()):
        raw = read(root / name)
        rows = raw.splitlines()
        if GENERATED.search(name) or re.search(r"GENERATED|@generated|DO NOT (?:EDIT|MODIFY)", "\n".join(rows[:8])):
            continue
        base_text = dedent_vue_scripts(raw) if name.endswith(".vue") else raw
        masked_cache = {}
        for stack, items in wanted:
            for spot in items:
                if not any(fnmatch.fnmatch("/" + name, "*/" + glob) for glob in spot["files"].split()):
                    continue
                if any(fnmatch.fnmatch("/" + name, "*/" + glob) for glob in spot.get("not_in", "").split()):
                    continue
                in_comments = bool(spot.get("in_comments"))
                skip_strings = bool(spot.get("skip_strings"))
                key = (in_comments, skip_strings)
                if key not in masked_cache:
                    stext = base_text if in_comments else mask_comments(base_text, name, skip_strings=skip_strings)
                    masked_cache[key] = (stext, stext.splitlines())
                scan_text, scan_rows = masked_cache[key]
                for match in re.finditer(spot["bad"], scan_text, re.M):
                    start, end = scan_text.count("\n", 0, match.start()) + 1, scan_text.count("\n", 0, match.end()) + 1
                    if not lines & set(range(start, end + 1)):
                        continue
                    if not in_comments and rows[start - 1].lstrip().startswith(COMMENT):
                        continue
                    if spot.get("unless") and re.search(spot["unless"], scan_text[match.start() : match.end() + 300]):
                        continue
                    if spot.get("unless_around"):
                        lo, hi = max(0, start - 26), min(len(scan_rows), end + 25)
                        if re.search(spot["unless_around"], "\n".join(scan_rows[lo:hi])):
                            continue
                    if spot.get("inside") and not re.search(spot["inside"], function_around(rows, start - 1)):
                        continue
                    if spot.get("unless_file") and re.search(spot["unless_file"], scan_text):
                        continue
                    hits.append({"id": f"{stack.name}/{spot['id']}", "file": name, "line": start, "say": spot["say"]})
    return hits
