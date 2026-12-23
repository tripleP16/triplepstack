"""The versions agree, shared files stay synced, and a release cannot skip a step."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS = ("triplepstack-flow", "triplepstack-greenfield", "triplepstack-migration")


def run(*command, cwd, **env):
    return subprocess.run([str(c) for c in command], cwd=cwd, capture_output=True, text=True, env={**os.environ, **env})


class Copy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        shutil.copytree(REPO, self.repo, ignore=shutil.ignore_patterns(".git", "dist", "__pycache__"))
        (self.repo / "tests/run.py").write_text("import sys; sys.exit(0)\n")
        # The tests write their own unreleased notes, so the copy starts without the real ones.
        log = self.repo / "CHANGELOG.md"
        text = log.read_text()
        start = text.index("## [Unreleased]\n") + len("## [Unreleased]\n")
        log.write_text(text[:start] + "\n" + text[text.index("\n## [", start) + 1:])
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.com")
        self.save()

    def tearDown(self):
        shutil.rmtree(self.tmp.name, ignore_errors=True)
        try:
            self.tmp.cleanup()
        except OSError:
            pass

    def git(self, *args):
        done = run("git", *args, cwd=self.repo)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def save(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def release(self, *args):
        return run(sys.executable, "-B", "tools/release.py", *args, cwd=self.repo)

    def edit(self, name, old, new):
        path = self.repo / name
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1))

    def version(self, skill="triplepstack-flow"):
        return re.search(r'version: "(.+)"', (self.repo / "skills" / skill / "SKILL.md").read_text()).group(1)


class Release(Copy):
    def test_this_repository_is_consistent(self):
        done = self.release("check")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.release("check", "v" + self.version()).returncode, 0)
        self.assertIn("the tag is v9.9.9", self.release("check", "v9.9.9").stdout)

    def test_check_finds_disagreement(self):
        self.edit("skills/triplepstack-flow/SKILL.md", self.version(), "7.0.0")
        out = self.release("check").stdout
        self.assertIn("nothing about 7.0.0", out)
        self.assertIn("the newest version in CHANGELOG.md", out)
        self.assertIn("triplepstack-greenfield/SKILL.md", out)
        self.edit("skills/triplepstack-flow/flavors/stacks/vue.md", "checked: ", "checked: 9.")
        self.assertIn("advice for vue", self.release("check").stdout)
        # Drift between shared issues.py copies is caught.
        (self.repo / "skills/triplepstack-greenfield/scripts/issues.py").write_text("# drifted\n")
        self.assertIn("shared file 'scripts/issues.py' differs", self.release("check").stdout)
        # Missing agentskills.io frontmatter fields, broken triggers.json, missing native agent, or legacy install.sh are caught.
        self.edit("skills/triplepstack-migration/SKILL.md", "license: MIT\n", "")
        self.assertIn("missing 'license:'", self.release("check").stdout)
        (self.repo / "evals/triggers.json").write_text("{bad json\n")
        self.assertIn("evals/triggers.json is not valid JSON", self.release("check").stdout)
        (self.repo / "agents/triplepstack-reviewer.md").unlink()
        (self.repo / "install.sh").write_text("#!/bin/sh\n")
        out2 = self.release("check").stdout
        self.assertIn("agents/triplepstack-reviewer.md is missing", out2)
        self.assertIn("legacy installer 'install.sh' should not exist", out2)

    def test_new_version(self):
        old = self.version()
        self.edit("CHANGELOG.md", "## [Unreleased]\n", "## [Unreleased]\n\n### Added\n\n- A thing.\n")
        self.assertIn("not committed", self.release("new", "8.0.0").stderr)
        self.save()
        done = self.release("new", "8.0.0")
        self.assertEqual(done.returncode, 0, done.stderr)
        for skill in SKILLS:
            self.assertEqual(self.version(skill), "8.0.0")
        self.assertEqual(json.loads((self.repo / ".claude-plugin/plugin.json").read_text())["version"], "8.0.0")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("tag", "--points-at", "HEAD"), "v8.0.0")
        self.assertEqual(self.release("notes").stdout.strip(), "### Added\n\n- A thing.")
        self.assertRegex((self.repo / "CHANGELOG.md").read_text(), rf"## \[Unreleased\]\n\n## \[8\.0\.0\] - \d{{4}}-\d\d-\d\d\n(?s:.*)## \[{re.escape(old)}\]")

    def test_new_version_refuses(self):
        self.assertIn("write what changed", self.release("new", "8.0.0").stderr)
        self.assertIn("is not newer", self.release("new", self.version()).stderr)
        self.assertIn("is not newer", self.release("new", "0.0.9").stderr)
        self.assertIn("is not a version", self.release("new", "v8").stderr)
        self.edit("CHANGELOG.md", "## [Unreleased]\n", "## [Unreleased]\n\n- A thing.\n")
        (self.repo / "tests/run.py").write_text("import sys; sys.exit(1)\n")
        self.save()
        before = self.git("rev-parse", "HEAD")
        self.assertIn("tests fail", self.release("new", "8.0.0").stderr)
        self.assertEqual((self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"), self.git("tag")), (before, "", ""))

    def test_package(self):
        (self.repo / "skills/triplepstack-flow/scripts/__pycache__").mkdir()
        (self.repo / "skills/triplepstack-flow/scripts/__pycache__/x.pyc").write_text("x")
        self.assertEqual(self.release("package").returncode, 0)
        names = zipfile.ZipFile(self.repo / "dist/triplepstack.skill").namelist()
        for skill in SKILLS:
            self.assertIn(f"skills/{skill}/SKILL.md", names)
        for agent in ("triplepstack-reviewer", "triplepstack-auditor", "triplepstack-explorer", "triplepstack-worker"):
            self.assertIn(f"agents/{agent}.md", names)
        self.assertIn("LICENSE", names)
        self.assertIn("plugin.json", names)
        self.assertIn("hooks.json", names)
        self.assertIn(".claude-plugin/plugin.json", names)
        self.assertIn("hooks/hooks.json", names)
        self.assertFalse([n for n in names if "pycache" in n])

    def test_q4_2026_agents_and_npx_only(self):
        self.assertFalse((self.repo / "install.sh").exists())
        self.assertFalse((self.repo / "scripts/install.sh").exists())
        for name in ("triplepstack-reviewer", "triplepstack-auditor", "triplepstack-explorer"):
            text = (self.repo / "agents" / f"{name}.md").read_text(encoding="utf-8")
            head = re.match(r"---\n(.*?)\n---", text, re.S)
            self.assertIsNotNone(head, name)
            fm = head.group(1)
            self.assertIn(f"name: {name}", fm)
            self.assertIn("disallowedTools:", fm)
            self.assertIn("maxTurns:", fm)
            if name in ("triplepstack-reviewer", "triplepstack-auditor"):
                self.assertIn("omitClaudeMd: true", fm)
                self.assertIn("effort: high", fm)
            else:
                self.assertIn("model: haiku", fm)
                self.assertIn("effort: low", fm)
        worker = (self.repo / "agents/triplepstack-worker.md").read_text(encoding="utf-8")
        whead = re.match(r"---\n(.*?)\n---", worker, re.S)
        self.assertIsNotNone(whead)
        self.assertIn("isolation: worktree", whead.group(1))
        self.assertIn("effort: medium", whead.group(1))
        self.assertIn("maxTurns:", whead.group(1))

    def test_old_settings_folder_in_a_project(self):
        (self.repo / ".prod-flow").mkdir()
        done = run(sys.executable, "-B", self.repo / "skills/triplepstack-flow/scripts/flow.py", "settings", cwd=self.repo)
        self.assertEqual(done.returncode, 1)
        self.assertIn("Rename it to .triplepstack", done.stderr)


if __name__ == "__main__":
    unittest.main()
