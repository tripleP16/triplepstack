#!/usr/bin/env python3
"""Everything about versions, so that no step is forgotten.

  check [v0.2.0]   the version, the changelog and the README agree, and also the tag if you give one
  new 0.2.0        runs the tests, sets the version, dates the changelog, commits and tags
  package          writes dist/triplepstack.skill
  notes            prints the changelog of the current version

Standard library only. The version is written in one place: skills/triplepstack/SKILL.md.
"""
import argparse
import datetime
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills/triplepstack"
PAGE, CHANGES, README = SKILL / "SKILL.md", ROOT / "CHANGELOG.md", ROOT / "README.md"
FIELD = re.compile(r'^(  version: ")([^"]+)(")$', re.M)
NUMBER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def die(message):
    sys.exit(f"release: {message}")


def git(*args):
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        die(f"git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def current():
    found = FIELD.findall(PAGE.read_text(encoding="utf-8"))
    if len(found) != 1:
        die("SKILL.md must have one version")
    return found[0][1]


def section(name):
    """The changelog text under a heading such as 0.2.0 or Unreleased."""
    found = re.search(rf"^## \[{re.escape(name)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", CHANGES.read_text(encoding="utf-8"), re.M | re.S)
    return found.group(1).strip() if found else None


def problems(tag=""):
    version, found = current(), []
    if not NUMBER.fullmatch(version):
        found.append(f"'{version}' is not a version such as 1.4.0")
    if tag and tag != f"v{version}":
        found.append(f"the tag is {tag}, but SKILL.md says {version}")
    if not section(version):
        found.append(f"CHANGELOG.md has nothing about {version}")
    first = re.search(r"^## \[(\d[^\]]*)\]", CHANGES.read_text(encoding="utf-8"), re.M)
    if first and first.group(1) != version:
        found.append(f"the newest version in CHANGELOG.md is {first.group(1)}, but SKILL.md says {version}")
    readme = README.read_text(encoding="utf-8")
    for page in sorted((SKILL / "flavors/stacks").glob("*.md")):
        if page.stem == "TEMPLATE":
            continue
        checked = re.search(r"^checked: (\S+)$", page.read_text(encoding="utf-8"), re.M).group(1)
        if not re.search(rf"^\| {page.stem} \| {re.escape(checked)} \|", readme, re.M | re.I):
            found.append(f"README.md does not say that the advice for {page.stem} was checked up to {checked}")
    return found


def cmd_check(args):
    found = problems(args.tag)
    print("\n".join(f"- {p}" for p in found) if found else f"version {current()} is consistent")
    sys.exit(bool(found))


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
    PAGE.write_text(FIELD.sub(rf"\g<1>{new}\g<3>", PAGE.read_text(encoding="utf-8")), encoding="utf-8")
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
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as package:
        for path in sorted(SKILL.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store":
                package.write(path, path.relative_to(SKILL.parent).as_posix())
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
