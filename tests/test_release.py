"""The versions agree, shared files stay synced, a release cannot skip a step, and the installer updates cleanly."""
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
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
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
        self.assertIn("plugin.json", out)
        self.edit("skills/triplepstack-flow/flavors/stacks/vue.md", "checked: ", "checked: 9.")
        self.assertIn("advice for vue", self.release("check").stdout)
        # Drift between shared issues.py copies is caught.
        (self.repo / "skills/triplepstack-greenfield/scripts/issues.py").write_text("# drifted\n")
        self.assertIn("shared file 'scripts/issues.py' differs", self.release("check").stdout)
        # Invalid hooks.json is caught.
        (self.repo / "hooks.json").write_text("{broken")
        self.assertIn("hooks.json is not valid JSON", self.release("check").stdout)

    def test_new_version(self):
        old = self.version()
        self.edit("CHANGELOG.md", "## [Unreleased]\n", "## [Unreleased]\n\n### Added\n\n- A thing.\n")
        self.assertIn("not committed", self.release("new", "8.0.0").stderr)
        self.save()
        done = self.release("new", "8.0.0")
        self.assertEqual(done.returncode, 0, done.stderr)
        for skill in SKILLS:
            self.assertEqual(self.version(skill), "8.0.0")
        self.assertEqual(json.loads((self.repo / "plugin.json").read_text())["version"], "8.0.0")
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
        self.assertIn("hooks/guard.py", names)
        self.assertIn("plugin.json", names)
        self.assertIn("hooks.json", names)
        self.assertIn(".claude-plugin/plugin.json", names)
        self.assertIn("LICENSE", names)
        self.assertFalse([n for n in names if "pycache" in n])


class Install(Copy):
    def install(self):
        done = run("sh", self.repo / "install.sh", cwd=self.tmp.name, HOME=str(self.home))
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def skills(self):
        return sorted(p.parent.relative_to(self.home).as_posix() for p in self.home.rglob("SKILL.md") if "backup" not in p.parts)

    def test_first_time_and_update(self):
        (self.repo / "skills/triplepstack-flow/scripts/__pycache__").mkdir(exist_ok=True)
        (self.repo / "skills/triplepstack-flow/scripts/__pycache__/stale.pyc").write_text("x")
        expected = sorted(
            [*(f"{root}/skills/{s}" for root in (".agents", ".claude") for s in SKILLS), *(f".gemini/config/plugins/triplepstack/skills/{s}" for s in SKILLS)]
        )
        self.assertIn(f"triplepstack {self.version()} installed", self.install())
        self.assertEqual(self.skills(), expected)
        self.assertEqual([p for p in self.home.rglob("__pycache__") if "backup" not in p.parts], [])
        self.assertTrue((self.home / ".triplepstack/hooks/guard.py").is_file())
        self.assertTrue((self.home / ".gemini/config/plugins/triplepstack/plugin.json").is_file())
        self.assertTrue((self.home / ".gemini/config/plugins/triplepstack/hooks.json").is_file())
        self.assertTrue((self.home / ".gemini/config/plugins/triplepstack/hooks/guard.py").is_file())
        (self.home / ".triplepstack/settings.json").write_text("{}")
        for skill in SKILLS:
            self.edit(f"skills/{skill}/SKILL.md", self.version(skill), "8.0.0")
        self.assertIn("-> 8.0.0", self.install())
        self.assertEqual(self.skills(), expected)
        self.assertTrue((self.home / ".triplepstack/settings.json").exists())
        # Claude and .agents copies stay identical (no awk drift).
        claude = (self.home / ".claude/skills/triplepstack-flow/SKILL.md").read_text()
        agents = (self.home / ".agents/skills/triplepstack-flow/SKILL.md").read_text()
        self.assertEqual(claude, agents)
        shown = run(sys.executable, "-B", self.home / ".claude/skills/triplepstack-flow/scripts/flow.py", "version", cwd=self.tmp.name).stdout
        self.assertEqual(shown.strip(), "triplepstack 8.0.0")

    def test_from_legacy_monolith_and_prod_flow(self):
        for name, script in (("triplepstack", "flow.py"), ("prod-flow", "flow.py"), ("greenfield", "green.py"), ("migration", "mig.py")):
            for place in (".agents", ".claude"):
                old = self.home / place / "skills" / name
                (old / "scripts").mkdir(parents=True)
                (old / "scripts" / script).write_text("x")
                (old / "SKILL.md").write_text('---\nmetadata:\n  version: "0.1.0"\n---\n')
        mine = self.home / ".claude/skills/migration-notes"
        mine.mkdir()
        (mine / "SKILL.md").write_text("not ours")
        (self.home / ".prod-flow/flavors").mkdir(parents=True)
        (self.home / ".prod-flow/settings.json").write_text('{"tracker": "linear"}')
        out = self.install()
        self.assertIn("moved your settings", out)
        expected = sorted([
            *(f"{root}/skills/{s}" for root in (".agents", ".claude") for s in SKILLS),
            *(f".gemini/config/plugins/triplepstack/skills/{s}" for s in SKILLS),
            ".claude/skills/migration-notes",
        ])
        self.assertEqual(self.skills(), expected)
        self.assertIn("linear", (self.home / ".triplepstack/settings.json").read_text())
        self.assertFalse((self.home / ".prod-flow").exists())

    def test_someone_elses_migration_skill_stays(self):
        theirs = self.home / ".claude/skills/migration"
        theirs.mkdir(parents=True)
        (theirs / "SKILL.md").write_text("not ours")
        self.install()
        self.assertIn(".claude/skills/migration", self.skills())

    def test_old_settings_folder_in_a_project(self):
        (self.repo / ".prod-flow").mkdir()
        done = run(sys.executable, "-B", self.repo / "skills/triplepstack-flow/scripts/flow.py", "settings", cwd=self.repo)
        self.assertEqual(done.returncode, 1)
        self.assertIn("Rename it to .triplepstack", done.stderr)


if __name__ == "__main__":
    unittest.main()
