#!/usr/bin/env python3
"""PreToolUse guard hook for triplepstack.

Reads a Claude Code / harness PreToolUse JSON payload from stdin:
  {"tool_name": "Write"|"Edit"|"MultiEdit"|"Bash"|..., "tool_input": {...}}

Decisions emitted on stdout:
- deny: direct edits to .flow/proof.json or .flow/findings.json (must go through flow.py)
- ask:  remote/external side effects (git push, gh pr create, glab mr create, export --go)
- allow: everything else (no output, exit 0)
"""
import json
import os
import re
import sys

PROTECTED = re.compile(r"(?:^|/)\.flow/(?:proof|findings)\.json$")
PROTECTED_BASH = re.compile(
    r"(?:>>?\s*|\btee\s+(?:-a\s+)?|\b(?:cp|mv|rm|sed\s+-i|perl\s+-i)\b[^;\n]*?)(?:[^\s'\"]*/)?\.flow/(?:proof|findings)\.json\b"
    r"|open\s*\([^)]*\.flow/(?:proof|findings)\.json[^)]*['\"][wa]"
    r"|\.flow/(?:proof|findings)\.json['\"][^;\n]*(?:write_text|write_bytes|json\.dump)"
)
REMOTE_SIDE_EFFECT = re.compile(
    r"(?:^|[;&|]\s*)(?:"
    r"git\s+(?:(?:-C|-c|--git-dir|--work-tree)\s+\S+\s+|-\S+\s+)*push\b"
    r"|gh\s+pr\s+create\b"
    r"|glab\s+mr\s+create\b"
    r"|python3?\s+\S*(?:green|mig)\.py\s+export\b[^\n]*--go\b"
    r")"
)
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "write_file", "edit_file"}
SHELL_TOOLS = {"Bash", "run_command"}


def emit(decision, reason):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }))


def evaluate(event):
    tool = str(event.get("tool_name") or "")
    inp = event.get("tool_input") or {}
    if not isinstance(inp, dict):
        return None
    if tool in WRITE_TOOLS:
        path = str(inp.get("file_path") or inp.get("path") or inp.get("Path") or "").replace("\\", "/")
        if PROTECTED.search(path):
            return (
                "deny",
                f"Blocked direct edit to {path}. Use 'flow.py run' to record proof and 'flow.py mark' or 'flow.py review/record-review' to update findings.",
            )
    if tool in SHELL_TOOLS:
        cmd = str(inp.get("command") or inp.get("CommandLine") or "")
        if PROTECTED_BASH.search(cmd):
            return (
                "deny",
                "Blocked shell write to .flow/proof.json or .flow/findings.json. Use flow.py subcommands instead.",
            )
        if os.environ.get("TRIPLEPSTACK_ALLOW_REMOTE") != "1" and REMOTE_SIDE_EFFECT.search(cmd):
            return (
                "ask",
                "Remote or tracker mutation detected (push, PR/MR creation, or issue export --go). Confirm explicitly before running.",
            )
    return None


def main():
    raw = sys.stdin.read().strip()
    if not raw:
        return
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        return
    result = evaluate(event)
    if result:
        emit(*result)


if __name__ == "__main__":
    main()
