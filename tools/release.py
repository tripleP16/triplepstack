#!/usr/bin/env python3
"""Everything about versions, consistency checks, and packaging.

  check [v0.3.0]   versions, shared files, license, changelog and README agree
  new 0.3.0        runs the tests, sets versions across all skills, dates changelog, commits and tags
  package          writes dist/triplepstack.skill (byte-for-byte reproducible) and dist/SHA256SUMS
  notes            prints the changelog of the current version

Standard library only.
"""

import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ("triplepstack-flow", "triplepstack-greenfield", "triplepstack-migration")
SKILL_PAGES = [ROOT / "skills" / name / "SKILL.md" for name in SKILLS]
READONLY_AGENTS = ("triplepstack-reviewer", "triplepstack-auditor", "triplepstack-explorer")
WORKER_AGENTS = ("triplepstack-worker",)
AGENTS = READONLY_AGENTS + WORKER_AGENTS
DISPLAY_NAMES = {"nextjs": "Next.js", "jvm": "Java/Kotlin", "dotnet": ".NET", "sql-migrations": "SQL migrations"}
FLOW_SKILL = ROOT / "skills/triplepstack-flow"
CHANGES, README, LICENSE = ROOT / "CHANGELOG.md", ROOT / "README.md", ROOT / "LICENSE"
FIELD = re.compile(r'^(  version: ")([^"]+)(")$', re.M)
NUMBER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
CLAUDE_PLUGIN = ROOT / ".claude-plugin/plugin.json"
AGY_PLUGIN = ROOT / "plugin.json"
CLAUDE_HOOKS = ROOT / "hooks/hooks.json"
MARKETPLACE = ROOT / ".claude-plugin/marketplace.json"
ICON = ROOT / "assets/icon.png"
MANIFEST_FIELDS = ("name", "version", "description", "license", "keywords", "homepage", "repository")
AGY_HOOKS = ROOT / "hooks.json"
SYNCED_FILES = ("scripts/issues.py", "export/azure.md", "export/github.md", "export/gitlab.md", "export/jira.md", "export/linear.md")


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
    for page in SKILL_PAGES:
        head = re.match(r"---\n(.*?)\n---", page.read_text(encoding="utf-8"), re.S)
        fm = head.group(1) if head else ""
        for field in ("license:", "compatibility:"):
            if field not in fm:
                found.append(f"{page.relative_to(ROOT)} frontmatter is missing '{field}'")
    for page in SKILL_PAGES[1:]:
        other = page_version(page)
        if other != version:
            found.append(f"{page.relative_to(ROOT)} says {other}, expected {version}")
    if not LICENSE.exists():
        found.append("LICENSE file is missing")
    if not (FLOW_SKILL / "scripts/guard.py").is_file():
        found.append("skills/triplepstack-flow/scripts/guard.py is missing")
    for manifest in (CLAUDE_PLUGIN, AGY_PLUGIN, CLAUDE_HOOKS, AGY_HOOKS, MARKETPLACE):
        name = manifest.relative_to(ROOT).as_posix()
        if not manifest.is_file():
            found.append(f"{name} is missing")
            continue
        try:
            mdata = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            found.append(f"{name} is not valid JSON: {error}")
            continue
        if manifest in (CLAUDE_PLUGIN, AGY_PLUGIN):
            missing = [f for f in MANIFEST_FIELDS if not mdata.get(f)]
            if missing:
                found.append(f"{name} is missing {', '.join(missing)}")
            if mdata.get("version") != version:
                found.append(f"{name} says {mdata.get('version')}, expected {version}")
        if manifest == AGY_PLUGIN and not mdata.get("$schema"):
            found.append(f"{name} is missing $schema")
        if manifest == CLAUDE_PLUGIN and not (ROOT / str(mdata.get("icon", ""))).is_file():
            found.append(f"{name} names no icon file that exists")
        if manifest == MARKETPLACE:
            listed = [x for x in mdata.get("plugins", []) if isinstance(x, dict) and x.get("name") == "triplepstack"]
            if not listed or listed[0].get("version") != version:
                found.append(f"{name} must list triplepstack at version {version}")
    if not ICON.is_file():
        found.append("assets/icon.png is missing")
    triggers = ROOT / "evals/triggers.json"
    if not triggers.is_file():
        found.append("evals/triggers.json is missing")
    else:
        try:
            json.loads(triggers.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            found.append(f"evals/triggers.json is not valid JSON: {error}")
    for legacy in ("install.sh", "scripts/install.sh"):
        if (ROOT / legacy).exists():
            found.append(f"legacy installer '{legacy}' should not exist (install is npx-only)")
    for agent in AGENTS:
        apath = ROOT / "agents" / f"{agent}.md"
        bundled = FLOW_SKILL / "assets/agents" / f"{agent}.md"
        if not apath.is_file():
            found.append(f"agents/{agent}.md is missing")
        else:
            if not bundled.is_file() or bundled.read_bytes() != apath.read_bytes():
                found.append(f"bundled agent 'skills/triplepstack-flow/assets/agents/{agent}.md' differs from 'agents/{agent}.md'")
            atext = apath.read_text(encoding="utf-8")
            head = re.match(r"---\n(.*?)\n---", atext, re.S)
            if not head:
                found.append(f"agents/{agent}.md is missing YAML frontmatter")
            else:
                required = ("name:", "description:", "tools:", "effort:", "maxTurns:") + (
                    ("disallowedTools:",) if agent in READONLY_AGENTS else ("isolation: worktree",)
                )
                for field in required:
                    if field not in head.group(1):
                        found.append(f"agents/{agent}.md frontmatter is missing '{field}'")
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
    found += eval_count_gaps(readme)
    total = 0
    for rules in sorted((FLOW_SKILL / "flavors/stacks").glob("*.json")):
        try:
            total += len(json.loads(rules.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass  # reported below
    said = re.search(r"`flow spots` runs (\d+) supplementary", readme)
    if not said or int(said.group(1)) != total:
        found.append(f"README.md must say that 'flow spots' runs {total} supplementary checks")
    for page in sorted((FLOW_SKILL / "flavors/stacks").glob("*.md")):
        if page.stem == "TEMPLATE":
            continue
        checked = re.search(r"^checked: (\S+)$", page.read_text(encoding="utf-8"), re.M).group(1)
        rules_file = page.with_suffix(".json")
        label = DISPLAY_NAMES.get(page.stem, page.stem)
        if rules_file.exists():
            try:
                count = len(json.loads(rules_file.read_text(encoding="utf-8")))
            except json.JSONDecodeError as error:
                found.append(f"{rules_file.relative_to(ROOT)} is not valid JSON: {error}")
                continue
            if not re.search(rf"^\| {re.escape(label)} \| {re.escape(checked)} \| {count} \|", readme, re.M | re.I):
                found.append(f"README.md does not say that the advice for {page.stem} was checked up to {checked} with {count} checks")
        elif not re.search(rf"^\| {re.escape(label)} \| {re.escape(checked)} \|", readme, re.M | re.I):
            found.append(f"README.md does not say that the advice for {page.stem} was checked up to {checked}")
    return found


def eval_count_gaps(readme):
    """The routing-case counts the READMEs give, against the case files: a count that drifts misleads. (The gate-attack
    count is checked by tests/test_evals.py, which loads the attacks.)"""
    found, counts = [], {}
    for name in ("triggers.json", "triggers-heldout.json", "triggers-heldout-2.json"):
        try:
            counts[name] = len(json.loads((ROOT / "evals" / name).read_text(encoding="utf-8"))["cases"])
        except (OSError, ValueError, KeyError, TypeError) as error:
            found.append(f"evals/{name} cannot be read: {error}")
    evals_readme = (ROOT / "evals/README.md").read_text(encoding="utf-8")
    for text, pattern, want, where in (
        (readme, r"\((\d+) routing cases", counts.get("triggers.json"), "README.md routing cases"),
        (evals_readme, r"`triggers-heldout\.json` has (\d+) prompts", counts.get("triggers-heldout.json"), "evals/README.md first held-out set"),
        (evals_readme, r"`triggers-heldout-2\.json` has (\d+) newer prompts", counts.get("triggers-heldout-2.json"), "evals/README.md second held-out set"),
    ):
        said = re.search(pattern, text)
        if want is not None and (not said or int(said.group(1)) != want):
            found.append(f"{where}: the count must be {want}")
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
    if not args.skip_validate and not shutil.which("claude"):
        die(
            "claude is not installed, so the plugin manifests cannot be validated: install it, or pass "
            "--skip-validate and let the release workflow validate them"
        )
    if subprocess.run([sys.executable, str(ROOT / "tests/run.py")], cwd=ROOT).returncode:
        die("the tests fail, so nothing was changed")
    if subprocess.run([sys.executable, str(ROOT / "evals/run_eval.py"), "--dry-run"], cwd=ROOT, capture_output=True).returncode:
        die("the eval dry run fails, so nothing was changed")
    if not args.skip_validate:
        for target in (["--strict", "--profile", "directory", "."], ["--strict", ".claude-plugin/marketplace.json"]):
            if subprocess.run(["claude", "plugin", "validate", *target], cwd=ROOT).returncode:
                die("claude plugin validate fails, so nothing was changed")
        # Antigravity's own loader check, when it is installed. hooks/hooks.json is Claude Code's file, which it skips
        # with a warning, so its strict mode cannot pass: errors still fail.
        if shutil.which("agy") and subprocess.run(["agy", "plugin", "validate", "."], cwd=ROOT).returncode:
            die("agy plugin validate fails, so nothing was changed")
    for page in SKILL_PAGES:
        page.write_text(FIELD.sub(rf"\g<1>{new}\g<3>", page.read_text(encoding="utf-8")), encoding="utf-8")
    for manifest in (CLAUDE_PLUGIN, AGY_PLUGIN):
        pdata = json.loads(manifest.read_text(encoding="utf-8"))
        pdata["version"] = new
        manifest.write_text(json.dumps(pdata, indent=2) + "\n", encoding="utf-8")
    market = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    for item in market.get("plugins", []):
        if item.get("name") == "triplepstack":
            item["version"] = new
    MARKETPLACE.write_text(json.dumps(market, indent=2) + "\n", encoding="utf-8")
    changes = CHANGES.read_text(encoding="utf-8").replace("## [Unreleased]", f"## [Unreleased]\n\n## [{new}] - {datetime.date.today()}", 1)
    # The links at the bottom: [Unreleased] now compares from the new tag, and the new version gets its own comparison.
    link = re.search(rf"^\[Unreleased\]: (\S+)/compare/v{re.escape(old)}\.\.\.HEAD$", changes, re.M)
    if link:
        base = link.group(1)
        changes = changes.replace(link.group(0), f"[Unreleased]: {base}/compare/v{new}...HEAD\n[{new}]: {base}/compare/v{old}...v{new}", 1)
    CHANGES.write_text(changes, encoding="utf-8")
    found = problems(f"v{new}")
    if found:
        git("checkout", "--", ".")
        die("nothing was changed:\n" + "\n".join(f"- {p}" for p in found))
    # Only the files this command changed: the tree was clean before it ran.
    git("add", "--", *(str(p.relative_to(ROOT)) for p in (*SKILL_PAGES, CLAUDE_PLUGIN, AGY_PLUGIN, MARKETPLACE, CHANGES)))
    git("commit", "-m", f"Release {new}")
    git("tag", "-a", f"v{new}", "-m", f"Version {new}")
    print(f"{old} -> {new} is committed and tagged. To publish it: git push --follow-tags")


# Fixed time and modes, so the same files always give the same zip and the same checksum.
ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def package_files():
    """Files that go into the package, in a fixed order. Only files git tracks, so local leftovers never ship."""
    tracked = set(git("ls-files", "-z").split("\0"))
    files = [p for p in (LICENSE, AGY_PLUGIN, AGY_HOOKS, CLAUDE_PLUGIN, CLAUDE_HOOKS, ICON) if p.exists()]
    for folder in (ROOT / "skills", ROOT / "agents"):
        files += [p for p in folder.rglob("*") if p.is_file()]
    return sorted({p for p in files if p.relative_to(ROOT).as_posix() in tracked}, key=lambda p: p.relative_to(ROOT).as_posix())


def cmd_package(args):
    out = ROOT / "dist/triplepstack.skill"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as package:
        for path in package_files():
            info = zipfile.ZipInfo(path.relative_to(ROOT).as_posix(), ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if path.stat().st_mode & 0o111 else 0o100644) << 16
            info.create_system = 3
            package.writestr(info, path.read_bytes(), compresslevel=9)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    sbom = out.parent / "triplepstack.cdx.json"
    bill = software_bill(digest)
    problems = bill_problems(bill)
    if problems:
        die("the bill of materials is not valid CycloneDX 1.6: " + "; ".join(problems))
    sbom.write_text(json.dumps(bill, indent=2) + "\n", encoding="utf-8")
    sums = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}" for f in (out, sbom)]
    (out.parent / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(out.relative_to(ROOT))
    print(f"sha256 {digest}")


def bill_problems(bill):
    """What a CycloneDX 1.6 reader would reject in the bill: the fields the schema requires, with the types and forms
    it gives them. A check of the parts this file uses, so release needs no download of the schema."""
    problems = []
    if bill.get("bomFormat") != "CycloneDX" or bill.get("specVersion") != "1.6" or not isinstance(bill.get("version"), int):
        problems.append("bomFormat, specVersion 1.6 and an integer version are required")
    component = (bill.get("metadata") or {}).get("component") or {}
    if component.get("type") not in ("application", "library", "framework", "file") or not component.get("name"):
        problems.append("metadata.component needs a known type and a name")
    for found in component.get("hashes") or []:
        if found.get("alg") != "SHA-256" or not re.fullmatch(r"[0-9a-f]{64}", found.get("content", "")):
            problems.append("hashes must be SHA-256 hex digests")
    if "purl" in component and not re.fullmatch(r"pkg:[a-z][a-z0-9.+-]*/[^@\s]+@[^\s]+", component["purl"]):
        problems.append(f"purl '{component['purl']}' is not a package URL")
    tools = (bill.get("metadata") or {}).get("tools")
    if tools is not None and not (isinstance(tools, dict) and all(t.get("name") for t in tools.get("components", []))):
        problems.append("metadata.tools must be an object whose components have names")
    refs = {component.get("bom-ref")} | {c.get("bom-ref") for c in bill.get("components") or []}
    for dep in bill.get("dependencies") or []:
        if dep.get("ref") not in refs or any(d not in refs for d in dep.get("dependsOn") or []):
            problems.append(f"dependency '{dep.get('ref')}' names a bom-ref the bill does not hold")
    return problems


def software_bill(digest):
    """A CycloneDX 1.6 bill of materials for the package. The scripts use only the Python standard library, so it lists
    no third-party components. No timestamp or serial number, so the same commit always gives the same file."""
    plugin = json.loads(CLAUDE_PLUGIN.read_text(encoding="utf-8"))
    repository = plugin.get("repository", "")
    found = re.match(r"https://github\.com/([^/]+)/([^/#?]+?)(?:\.git)?/?$", repository)
    component = {
        "type": "application",
        "bom-ref": f"triplepstack@{plugin['version']}",
        "name": "triplepstack",
        "version": plugin["version"],
        "description": plugin.get("description", ""),
        "licenses": [{"license": {"id": plugin.get("license", "MIT")}}],
        "hashes": [{"alg": "SHA-256", "content": digest}],
        "properties": [{"name": "runtime", "value": "python>=3.9 standard library only"}],
    }
    if found:
        component["purl"] = f"pkg:github/{found.group(1)}/{found.group(2)}@v{plugin['version']}"
    if repository:
        component["externalReferences"] = [{"type": "vcs", "url": repository}]
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {
            "tools": {"components": [{"type": "application", "name": "triplepstack tools/release.py", "version": plugin["version"]}]},
            "component": component,
        },
        "components": [],
        "dependencies": [{"ref": f"triplepstack@{plugin['version']}", "dependsOn": []}],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    check = commands.add_parser("check")
    check.add_argument("tag", nargs="?", default="")
    check.set_defaults(run=cmd_check)
    new = commands.add_parser("new")
    new.add_argument("version")
    new.add_argument("--skip-validate", action="store_true", help="do not run claude/agy plugin validate (CI does)")
    new.set_defaults(run=cmd_new)
    commands.add_parser("package").set_defaults(run=cmd_package)
    commands.add_parser("notes").set_defaults(run=lambda args: print(section(current()) or die("no notes for this version")))
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
