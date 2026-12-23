#!/usr/bin/env python3
"""Everything about versions, consistency checks, and packaging.

  check [v0.2.0]   versions, manifests, shared files, license, changelog and README agree
  new 0.3.0        runs the tests, sets versions across all skills/manifests, dates changelog, commits and tags
  package          writes dist/triplepstack.skill
  notes            prints the changelog of the current version

Standard library only.
"""
import argparse
import datetime
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ("triplepstack-flow", "triplepstack-greenfield", "triplepstack-migration")
SKILL_PAGES = [ROOT / "skills" / name / "SKILL.md" for name in SKILLS]
FLOW_SKILL = ROOT / "skills/triplepstack-flow"
AGY_PLUGIN_JSON = ROOT / "plugin.json"
AGY_HOOKS_JSON = ROOT / "hooks.json"
PLUGIN_JSON = ROOT / ".claude-plugin/plugin.json"
MARKETPLACE_JSON = ROOT / ".claude-plugin/marketplace.json"
AGY_ALLOWED_FIELDS = {"name", "displayName", "description", "version", "author", "homepage", "repository", "logo", "suggestedPrompts", "disabled"}
CHANGES, README, LICENSE = ROOT / "CHANGELOG.md", ROOT / "README.md", ROOT / "LICENSE"
FIELD = re.compile(r'^(  version: ")([^"]+)(")$', re.M)
NUMBER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
SYNCED_FILES = ("scripts/issues.py", "export/github.md", "export/jira.md", "export/linear.md")


def die(message):
    sys.exit(f"release: {message}")


def git(*args):
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        die(f"git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def page_version(page):
    found = FIELD.findall(page.read_text(encoding="utf-8"))
    if len(found) != 1:
        die(f"{page.relative_to(ROOT)} must have one version")
    return found[0][1]


def current():
    return page_version(SKILL_PAGES[0])


def section(name):
    """The changelog text under a heading such as 0.2.0 or Unreleased."""
    found = re.search(rf"^## \[{re.escape(name)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", CHANGES.read_text(encoding="utf-8"), re.M | re.S)
    return found.group(1).strip() if found else None


def problems(tag=""):
    version, found = current(), []
    if not NUMBER.fullmatch(version):
        found.append(f"'{version}' is not a version such as 1.4.0")
    for page in SKILL_PAGES[1:]:
        other = page_version(page)
        if other != version:
            found.append(f"{page.relative_to(ROOT)} says {other}, expected {version}")
    if AGY_PLUGIN_JSON.exists():
        agy = json.loads(AGY_PLUGIN_JSON.read_text(encoding="utf-8"))
        if agy.get("version") != version:
            found.append(f"plugin.json says {agy.get('version')}, expected {version}")
        unknown = sorted(set(agy) - AGY_ALLOWED_FIELDS)
        if unknown:
            found.append(f"plugin.json has unsupported Antigravity fields: {', '.join(unknown)}")
        if len(agy.get("suggestedPrompts", [])) > 3:
            found.append("plugin.json suggestedPrompts must have at most 3 items")
    else:
        found.append("plugin.json is missing")
    if AGY_HOOKS_JSON.exists():
        try:
            json.loads(AGY_HOOKS_JSON.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            found.append(f"hooks.json is not valid JSON: {error}")
    else:
        found.append("hooks.json is missing")
    claude_hooks = ROOT / "hooks/hooks.json"
    if claude_hooks.exists():
        try:
            json.loads(claude_hooks.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            found.append(f"hooks/hooks.json is not valid JSON: {error}")
    else:
        found.append("hooks/hooks.json is missing")
    if not (ROOT / "hooks/guard.py").is_file():
        found.append("hooks/guard.py is missing")
    if PLUGIN_JSON.exists():
        pv = json.loads(PLUGIN_JSON.read_text(encoding="utf-8")).get("version")
        if pv != version:
            found.append(f".claude-plugin/plugin.json says {pv}, expected {version}")
    if MARKETPLACE_JSON.exists():
        for p in json.loads(MARKETPLACE_JSON.read_text(encoding="utf-8")).get("plugins", []):
            if p.get("version") != version:
                found.append(f".claude-plugin/marketplace.json says {p.get('version')}, expected {version}")
    if not LICENSE.exists():
        found.append("LICENSE file is missing")
    for rel in SYNCED_FILES:
        a = ROOT / "skills/triplepstack-greenfield" / rel
        b = ROOT / "skills/triplepstack-migration" / rel
        if not a.exists() or not b.exists() or a.read_bytes() != b.read_bytes():
            found.append(f"shared file '{rel}' differs between triplepstack-greenfield and triplepstack-migration")
    if tag and tag != f"v{version}":
        found.append(f"the tag is {tag}, but SKILL.md says {version}")
    if not section(version):
        found.append(f"CHANGELOG.md has nothing about {version}")
    first = re.search(r"^## \[(\d[^\]]*)\]", CHANGES.read_text(encoding="utf-8"), re.M)
    if first and first.group(1) != version:
        found.append(f"the newest version in CHANGELOG.md is {first.group(1)}, but SKILL.md says {version}")
    readme = README.read_text(encoding="utf-8")
    for page in sorted((FLOW_SKILL / "flavors/stacks").glob("*.md")):
        if page.stem == "TEMPLATE":
            continue
        checked = re.search(r"^checked: (\S+)$", page.read_text(encoding="utf-8"), re.M).group(1)
        rules_file = page.with_suffix(".json")
        if rules_file.exists():
            try:
                count = len(json.loads(rules_file.read_text(encoding="utf-8")))
            except json.JSONDecodeError as error:
                found.append(f"{rules_file.relative_to(ROOT)} is not valid JSON: {error}")
                continue
            if not re.search(rf"^\| {page.stem} \| {re.escape(checked)} \| {count} \|", readme, re.M | re.I):
                found.append(f"README.md does not say that the advice for {page.stem} was checked up to {checked} with {count} checks")
        elif not re.search(rf"^\| {page.stem} \| {re.escape(checked)} \|", readme, re.M | re.I):
            found.append(f"README.md does not say that the advice for {page.stem} was checked up to {checked}")
    return found


def cmd_check(args):
    found = problems(args.tag)
    print("\n".join(f"- {p}" for p in found) if found else f"version {current()} is consistent")
    sys.exit(bool(found))


def update_json_version(path, new):
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    if "version" in data:
        data["version"] = new
    for plugin in data.get("plugins", []):
        if "version" in plugin:
            plugin["version"] = new
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def cmd_new(args):
    old, new = current(), args.version
    if not NUMBER.fullmatch(new):
        die(f"'{new}' is not a version such as 1.4.0")
    if tuple(map(int, new.split("."))) <= tuple(map(int, old.split("."))):
        die(f"{new} is not newer than {old}")
    if git("status", "--porcelain"):
        die("there are changes that are not committed")
    if git("tag", "--list", f"v{new}"):
        die(f"the tag v{new} exists already")
    if not section("Unreleased"):
        die("write what changed under [Unreleased] in CHANGELOG.md first")
    if subprocess.run([sys.executable, str(ROOT / "tests/run.py")], cwd=ROOT).returncode:
        die("the tests fail, so nothing was changed")
    for page in SKILL_PAGES:
        page.write_text(FIELD.sub(rf"\g<1>{new}\g<3>", page.read_text(encoding="utf-8")), encoding="utf-8")
    update_json_version(AGY_PLUGIN_JSON, new)
    update_json_version(PLUGIN_JSON, new)
    update_json_version(MARKETPLACE_JSON, new)
    changes = CHANGES.read_text(encoding="utf-8")
    CHANGES.write_text(changes.replace("## [Unreleased]", f"## [Unreleased]\n\n## [{new}] - {datetime.date.today()}", 1), encoding="utf-8")
    found = problems(f"v{new}")
    if found:
        git("checkout", "--", ".")
        die("nothing was changed:\n" + "\n".join(f"- {p}" for p in found))
    git("add", "-A")
    git("commit", "-m", f"Release {new}")
    git("tag", "-a", f"v{new}", "-m", f"Version {new}")
    print(f"{old} -> {new} is committed and tagged. To publish it: git push --follow-tags")


def cmd_package(args):
    out = ROOT / "dist/triplepstack.skill"
    out.parent.mkdir(exist_ok=True)
    roots = [ROOT / "skills", ROOT / "hooks", ROOT / ".claude-plugin"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as package:
        for single in (LICENSE, AGY_PLUGIN_JSON, AGY_HOOKS_JSON):
            if single.exists():
                package.write(single, single.name)
        for folder in roots:
            if not folder.exists():
                continue
            for path in sorted(folder.rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store":
                    package.write(path, path.relative_to(ROOT).as_posix())
    print(out.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    check = commands.add_parser("check")
    check.add_argument("tag", nargs="?", default="")
    check.set_defaults(run=cmd_check)
    new = commands.add_parser("new")
    new.add_argument("version")
    new.set_defaults(run=cmd_new)
    commands.add_parser("package").set_defaults(run=cmd_package)
    commands.add_parser("notes").set_defaults(run=lambda args: print(section(current()) or die("no notes for this version")))
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
