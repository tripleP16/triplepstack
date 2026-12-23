#!/usr/bin/env python3
"""PreToolUse guard hook for triplepstack (Antigravity and Claude Code).

Supports both hook protocols automatically:
- Antigravity stdin:  {"hookEventName": "PreToolUse", "toolCall": {"name": "write_file"|"edit_file"|"run_command", "args": {...}}}
  Antigravity stdout: {"decision": "deny"|"force_ask", "reason": "..."}
- Claude Code stdin:  {"tool_name": "Write"|"Edit"|"MultiEdit"|"Bash", "tool_input": {...}}
  Claude Code stdout: {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny"|"ask", "permissionDecisionReason": "..."}}

Decisions:
- deny:          direct edits/writes to .flow/proof.json or .flow/findings.json (must go through flow.py)
- ask/force_ask: remote/external side effects (git push, gh pr create, glab mr create, export --go)
- allow:         everything else (no output, exit 0)
"""
import json
import os
import posixpath
import re
import sys

PROTECTED = re.compile(r"(?:^|/)\.flow/(?:proof|findings)\.json$")
_FLOW_STATE = r"['\"]?(?:[^\s'\"`()|&;]*/)?\.flow/(?:\./)*(?:proof|findings)\.json['\"]?"
PROTECTED_BASH = re.compile(
    rf"(?:>>?\s*|\btee\s+(?:-\S+\s+)*|\b(?:cp|mv|rm|ln|unlink|truncate|install|sponge|sed\s+-i|perl\s+-i)\b[^;\n]*?|\bdd\b[^;\n]*\bof=){_FLOW_STATE}(?=$|[\s'\"`;&|)])"
    r"|open\s*\([^)]*\.flow/(?:\./)*(?:proof|findings)\.json[^)]*['\"](?:[wax]|r\+)"
    r"|\.flow/(?:\./)*(?:proof|findings)\.json['\"][^;\n]*(?:write_text|write_bytes|unlink|json\.dump)"
    r"|\b(?:writeFileSync|writeFile|appendFileSync|appendFile|unlinkSync|rmSync)\s*\([^)]*\.flow/(?:\./)*(?:proof|findings)\.json"
)
_CMD_PREFIX = r"(?:^|[;&|\n(])\s*(?:(?:[A-Za-z_]\w*=(?:'[^']*'|\"[^\"]*\"|\S+)\s+|(?:env|command)\s+)*)"
_GIT_OPTS = r"(?:(?:-C|-c|--git-dir|--work-tree)\s+(?:'[^']*'|\"[^\"]*\"|\S+)\s+|-\S+\s+)*"
REMOTE_SIDE_EFFECT = re.compile(
    _CMD_PREFIX
    + r"(?:"
    + r"git\s+" + _GIT_OPTS + r"push\b"
    + r"|gh\s+pr\s+create\b"
    + r"|glab\s+mr\s+create\b"
    + r"|python3?\s+(?:-\S+\s+)*['\"]?[^\s'\"]*(?:green|mig)\.py['\"]?\s+export\b[^\n]*--go\b"
    + r")"
)
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content"}
SHELL_TOOLS = {"Bash", "run_command"}


def is_antigravity(event):
    return isinstance(event.get("toolCall"), dict) or "hookEventName" in event


def extract_call(event):
    if isinstance(event.get("toolCall"), dict):
        tc = event["toolCall"]
        return str(tc.get("name") or ""), tc.get("args") or {}
    return str(event.get("tool_name") or ""), event.get("tool_input") or {}


def normalize_path(raw_path):
    path = str(raw_path or "").replace("\\", "/").strip()
    if not path:
        return ""
    return posixpath.normpath(path)


def emit(decision, reason, antigravity):
    if antigravity:
        agy_decision = "force_ask" if decision == "ask" else decision
        print(json.dumps({"decision": agy_decision, "reason": reason}))
        return
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }))


def evaluate(event):
    if not isinstance(event, dict):
        return None
    tool, inp = extract_call(event)
    if not isinstance(inp, dict):
        return None
    if tool in WRITE_TOOLS:
        path = normalize_path(
            inp.get("file_path") or inp.get("path") or inp.get("Path") or inp.get("TargetFile") or inp.get("notebook_path") or ""
        )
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
    if not isinstance(event, dict):
        return
    result = evaluate(event)
    if result:
        emit(result[0], result[1], is_antigravity(event))


if __name__ == "__main__":
    main()
