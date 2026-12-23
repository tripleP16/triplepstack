"""Tests for hooks/guard.py PreToolUse tamper and remote-mutation guard (Antigravity + Claude Code)."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent.parent / "hooks/guard.py"


def check_hook(event, extra_env=None):
    env = {**os.environ, **(extra_env or {})}
    done = subprocess.run([sys.executable, "-B", str(GUARD)], input=json.dumps(event), capture_output=True, text=True, env=env)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout.strip() else None


class ClaudeGuardHook(unittest.TestCase):
    def test_denies_direct_writes_to_proof_and_findings(self):
        for tool in ("Write", "Edit", "MultiEdit"):
            for path in (
                ".flow/proof.json",
                "/tmp/repo/.flow/findings.json",
                ".flow/./proof.json",
                ".flow//findings.json",
                "sub/../.flow/proof.json",
            ):
                res = check_hook({"tool_name": tool, "tool_input": {"file_path": path}})
                self.assertIsNotNone(res, path)
                self.assertEqual(res["hookSpecificOutput"]["permissionDecision"], "deny", path)
        nb = check_hook({"tool_name": "NotebookEdit", "tool_input": {"notebook_path": ".flow/proof.json"}})
        self.assertIsNotNone(nb)
        self.assertEqual(nb["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_allows_normal_writes_including_brief_and_plan(self):
        for path in (".flow/brief.json", ".flow/plan.json", ".flow/pr.md", "src/app.py"):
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
            "TRIPLEPSTACK_ALLOW_REMOTE=1 git push origin work",
            "env git push origin work",
            "(git push origin work)",
            "git -C 'my repo' push -u origin feat",
            "git -C repo push -u origin feat",
            "gh pr create --draft --title hi",
            "glab mr create --draft",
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


if __name__ == "__main__":
    unittest.main()
