"""Tests for the optional PreToolUse guard hook and flow install-hooks."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLOW = ROOT / "skills/triplepstack-flow/scripts/flow.py"
GUARD = ROOT / "skills/triplepstack-flow/scripts/guard.py"


def check_hook(event, extra_env=None):
    env = {**os.environ, **(extra_env or {})}
    done = subprocess.run([sys.executable, "-B", str(GUARD)], input=json.dumps(event), capture_output=True, text=True, env=env)
    if done.returncode != 0:
        raise AssertionError(f"guard exited {done.returncode}: {done.stderr}")
    out = done.stdout.strip()
    return json.loads(out) if out else None


class ClaudeGuardHook(unittest.TestCase):
    def test_denies_direct_writes_to_protected_state(self):
        for tool in ("Write", "Edit", "MultiEdit"):
            for path in (
                ".flow/proof.json",
                "/tmp/repo/.flow/findings.json",
                ".flow/baseline.json",
                ".flow/./proof.json",
                ".flow//findings.json",
                "sub/../.flow/proof.json",
            ):
                res = check_hook({"tool_name": tool, "tool_input": {"file_path": path}})
                self.assertIsNotNone(res, f"{tool} {path}")
                self.assertEqual(res["hookSpecificOutput"]["permissionDecision"], "deny", f"{tool} {path}")

    def test_allows_other_flow_and_project_writes(self):
        for path in (".flow/brief.json", ".flow/plan.json", ".flow/pr.md", "src/proof.json"):
            self.assertIsNone(check_hook({"tool_name": "Write", "tool_input": {"file_path": path}}))

    def test_denies_bash_writes_to_protected_state(self):
        for cmd in (
            "echo '[]' > .flow/proof.json",
            'echo "[]" > ".flow/proof.json"',
            "cat x >> '/repo/.flow/findings.json'",
            "rm '.flow/proof.json'",
            "truncate -s 0 .flow/findings.json",
            "dd if=/dev/null of=.flow/proof.json",
            "sed -i 's/open/fixed/' .flow/findings.json",
            "python3 -c \"open('.flow/proof.json','w').write('[]')\"",
            "python3 -c \"open('.flow/findings.json','r+').write('{}')\"",
            "node -e \"require('fs').writeFileSync('.flow/proof.json', '[]')\"",
        ):
            res = check_hook({"tool_name": "Bash", "tool_input": {"command": cmd}})
            self.assertIsNotNone(res, cmd)
            self.assertEqual(res["hookSpecificOutput"]["permissionDecision"], "deny", cmd)

    def test_allows_flow_cli_commands(self):
        for cmd in (
            "python3 skills/triplepstack-flow/scripts/flow.py run --kind test -- pytest",
            "python3 skills/triplepstack-flow/scripts/flow.py mark F1 fixed --note 'fixed'",
            "python3 skills/triplepstack-flow/scripts/flow.py check proof",
            "git status",
        ):
            self.assertIsNone(check_hook({"tool_name": "Bash", "tool_input": {"command": cmd}}), cmd)

    def test_asks_confirmation_for_remote_side_effects(self):
        for cmd in (
            "git push origin work",
            "  git push origin work",
            "git status\ngit push origin work",
            "FOO=1 git push origin work",
            "env git push origin work",
            "(git push origin work)",
            "git -C 'my repo' push -u origin feat",
            "gh pr create --draft --title hi",
            "gh pr merge 42 --squash",
            "gh issue create --title x",
            "glab mr create --draft",
            "glab mr merge 7",
            "acli jira workitem create --project ABC --summary hi",
            "python3 skills/triplepstack-greenfield/scripts/green.py export --to github --where a/b --go 123abc",
            "python3 -B skills/triplepstack-greenfield/scripts/green.py export --to github --where a/b --go 123abc",
            "python3 skills/triplepstack-migration/scripts/mig.py export --to jira --where ABC --go 999fff",
        ):
            res = check_hook({"tool_name": "Bash", "tool_input": {"command": cmd}})
            self.assertIsNotNone(res, cmd)
            self.assertEqual(res["hookSpecificOutput"]["permissionDecision"], "ask", cmd)
            self.assertIsNone(check_hook({"tool_name": "Bash", "tool_input": {"command": cmd}}, {"TRIPLEPSTACK_ALLOW_REMOTE": "1"}))

    def test_ignores_non_object_json_stdin(self):
        for payload in ("null", "[]", '"hello"', "123"):
            done = subprocess.run([sys.executable, "-B", str(GUARD)], input=payload, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stdout.strip(), "")


class AntigravityGuardHook(unittest.TestCase):
    def agy(self, name, args):
        return {"hookEventName": "PreToolUse", "toolCall": {"id": "toolu_1", "name": name, "args": args}, "cwd": "/tmp/repo"}

    def test_denies_protected_writes_with_strict_protojson(self):
        for name, key in (("write_file", "Path"), ("edit_file", "Path"), ("write_to_file", "TargetFile"), ("replace_file_content", "TargetFile")):
            for path in (".flow/proof.json", "/tmp/repo/.flow/findings.json"):
                res = check_hook(self.agy(name, {key: path}))
                self.assertIsNotNone(res)
                self.assertEqual(set(res), {"decision", "reason"})
                self.assertEqual(res["decision"], "deny")

    def test_allows_normal_antigravity_tool_calls(self):
        self.assertIsNone(check_hook(self.agy("write_file", {"Path": "/tmp/repo/.flow/brief.json"})))
        self.assertIsNone(check_hook(self.agy("run_command", {"CommandLine": "python3 flow.py run --kind test -- pytest"})))

    def test_denies_protected_run_command_and_force_asks_remote_ops(self):
        res = check_hook(self.agy("run_command", {"CommandLine": "echo '[]' > .flow/proof.json"}))
        self.assertEqual(set(res), {"decision", "reason"})
        self.assertEqual(res["decision"], "deny")

        for cmd in ("git push -u origin feat", "gh pr create --draft", "python3 green.py export --to github --where a/b --go abc123"):
            res = check_hook(self.agy("run_command", {"CommandLine": cmd}))
            self.assertIsNotNone(res, cmd)
            self.assertEqual(set(res), {"decision", "reason"})
            self.assertEqual(res["decision"], "force_ask", cmd)
            self.assertIsNone(check_hook(self.agy("run_command", {"CommandLine": cmd}), {"TRIPLEPSTACK_ALLOW_REMOTE": "1"}))


class InstallHooks(unittest.TestCase):
    def make_repo(self, tmp):
        repo = Path(tmp) / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
        return repo

    def test_install_dry_run_merge_and_uninstall_project_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self.make_repo(tmp)
            # Pre-existing user hooks must be preserved.
            (repo / ".claude").mkdir()
            (repo / ".claude/settings.local.json").write_text(json.dumps({
                "permissions": {"allow": ["Read"]},
                "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo keep"}]}]},
            }))
            (repo / ".agents").mkdir()
            (repo / ".agents/hooks.json").write_text(json.dumps({"other-hook": {"enabled": True}}))

            dry = subprocess.run([sys.executable, "-B", str(FLOW), "install-hooks", "--dry-run"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn("would write claude guard hook", dry.stdout)
            self.assertIn("would write antigravity guard hook", dry.stdout)
            self.assertNotIn("triplepstack-guard", json.loads((repo / ".agents/hooks.json").read_text()))

            inst = subprocess.run([sys.executable, "-B", str(FLOW), "install-hooks"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(inst.returncode, 0, inst.stderr)
            # Idempotent second install does not duplicate entries.
            inst2 = subprocess.run([sys.executable, "-B", str(FLOW), "install-hooks"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(inst2.returncode, 0, inst2.stderr)

            claude_cfg = json.loads((repo / ".claude/settings.local.json").read_text())
            self.assertEqual(claude_cfg["permissions"], {"allow": ["Read"]})
            pre = claude_cfg["hooks"]["PreToolUse"]
            self.assertEqual(len(pre), 2)
            self.assertEqual(pre[0]["hooks"][0]["command"], "echo keep")
            self.assertIn("guard.py", pre[1]["hooks"][0]["command"])

            agy_cfg = json.loads((repo / ".agents/hooks.json").read_text())
            self.assertEqual(agy_cfg["other-hook"], {"enabled": True})
            self.assertIn("triplepstack-guard", agy_cfg)

            rem = subprocess.run([sys.executable, "-B", str(FLOW), "install-hooks", "--uninstall"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(rem.returncode, 0, rem.stderr)
            claude_after = json.loads((repo / ".claude/settings.local.json").read_text())
            self.assertEqual(len(claude_after["hooks"]["PreToolUse"]), 1)
            self.assertEqual(claude_after["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo keep")
            agy_after = json.loads((repo / ".agents/hooks.json").read_text())
            self.assertEqual(agy_after, {"other-hook": {"enabled": True}})

            # Codex hook install & uninstall
            codex_inst = subprocess.run([sys.executable, "-B", str(FLOW), "install-hooks", "--target", "codex"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(codex_inst.returncode, 0, codex_inst.stderr)
            codex_cfg = json.loads((repo / ".codex/hooks.json").read_text())
            self.assertIn("guard.py", codex_cfg["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
            codex_rem = subprocess.run([sys.executable, "-B", str(FLOW), "install-hooks", "--target", "codex", "--uninstall"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(codex_rem.returncode, 0, codex_rem.stderr)
            self.assertEqual(json.loads((repo / ".codex/hooks.json").read_text()), {})

    def test_install_and_uninstall_agents(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self.make_repo(tmp)
            dry = subprocess.run([sys.executable, "-B", str(FLOW), "install-agents", "--target", "all", "--dry-run"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn("would install 4 claude subagent(s)", dry.stdout)
            self.assertFalse((repo / ".claude/agents").exists())

            inst = subprocess.run([sys.executable, "-B", str(FLOW), "install-agents", "--target", "all"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(inst.returncode, 0, inst.stderr)
            for folder in (".claude/agents", ".agents/agents", ".codex/agents"):
                installed = sorted(p.name for p in (repo / folder).glob("triplepstack-*.md"))
                self.assertEqual(len(installed), 4, folder)

            rem = subprocess.run([sys.executable, "-B", str(FLOW), "install-agents", "--target", "all", "--uninstall"], cwd=repo, capture_output=True, text=True)
            self.assertEqual(rem.returncode, 0, rem.stderr)
            for folder in (".claude/agents", ".agents/agents", ".codex/agents"):
                self.assertEqual(list((repo / folder).glob("triplepstack-*.md")), [], folder)


if __name__ == "__main__":
    unittest.main()
