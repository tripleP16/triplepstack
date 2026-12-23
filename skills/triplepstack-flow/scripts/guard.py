#!/usr/bin/env python3
"""Optional PreToolUse guard hook for triplepstack (Antigravity and Claude Code).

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
import tempfile
from pathlib import Path

PROTECTED = re.compile(r"(?:^|/)\.flow/(?:proof|findings|baseline)\.json$")
_FLOW_STATE = r"['\"]?(?:[^\s'\"`()|&;]*/)?\.flow/(?:\./)*(?:proof|findings|baseline)\.json['\"]?"
PROTECTED_BASH = re.compile(
    rf"(?:>>?\s*|\btee\s+(?:-\S+\s+)*|\b(?:cp|mv|rm|ln|unlink|truncate|install|sponge|sed\s+-i|perl\s+-i)\b[^;\n]*?|\bdd\b[^;\n]*\bof=){_FLOW_STATE}(?=$|[\s'\"`;&|)])"
    r"|open\s*\([^)]*\.flow/(?:\./)*(?:proof|findings|baseline)\.json[^)]*['\"](?:[wax]|r\+)"
    r"|\.flow/(?:\./)*(?:proof|findings|baseline)\.json['\"][^;\n]*(?:write_text|write_bytes|unlink|json\.dump)"
    r"|\b(?:writeFileSync|writeFile|appendFileSync|appendFile|unlinkSync|rmSync)\s*\([^)]*\.flow/(?:\./)*(?:proof|findings|baseline)\.json"
)
_CMD_PREFIX = r"(?:^|[;&|\n(])\s*(?:(?:[A-Za-z_]\w*=(?:'[^']*'|\"[^\"]*\"|\S+)\s+|(?:env|command)\s+)*)"
_GIT_OPTS = r"(?:(?:-C|-c|--git-dir|--work-tree)\s+(?:'[^']*'|\"[^\"]*\"|\S+)\s+|-\S+\s+)*"
REMOTE_SIDE_EFFECT = re.compile(
    _CMD_PREFIX
    + r"(?:"
    + r"git\s+" + _GIT_OPTS + r"push\b"
    + r"|gh\s+(?:pr\s+(?:create|merge)|issue\s+create)\b"
    + r"|glab\s+mr\s+(?:create|merge)\b"
    + r"|acli\s+jira\s+workitem\s+create\b"
    + r"|python3?\s+(?:-\S+\s+)*['\"]?[^\s'\"]*(?:green|mig)\.py['\"]?\s+export\b[^\n]*--go\b"
    + r")"
)
WRITE_TOOLS = {
    "Write", "Edit", "MultiEdit", "NotebookEdit",
    "write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content",
}
SHELL_TOOLS = {"Bash", "run_command"}

HOOK_NAME = "triplepstack-guard"
CLAUDE_MATCHER = "Write|Edit|MultiEdit|Bash"
AGY_MATCHER = "write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content|run_command"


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
                f"Blocked direct edit to {path}. Use 'flow.py' subcommands instead of editing script-owned state.",
            )
    if tool in SHELL_TOOLS:
        cmd = str(inp.get("command") or inp.get("CommandLine") or "")
        if PROTECTED_BASH.search(cmd):
            return (
                "deny",
                "Blocked shell write to .flow/proof.json, .flow/findings.json, or .flow/baseline.json. Use flow.py subcommands instead.",
            )
        if os.environ.get("TRIPLEPSTACK_ALLOW_REMOTE") != "1" and REMOTE_SIDE_EFFECT.search(cmd):
            return (
                "ask",
                "Remote or tracker mutation detected (push, PR/MR creation, or issue export --go). Confirm explicitly before running.",
            )
    return None


def _guard_command(guard_path=None):
    script = Path(guard_path).resolve() if guard_path else Path(__file__).resolve()
    return f'python3 "{script}"'


def _is_triplepstack_hook(entry):
    if not isinstance(entry, dict):
        return False
    for hook in entry.get("hooks") or []:
        cmd = str((hook or {}).get("command") or "")
        if "guard.py" in cmd and "triplepstack" in cmd:
            return True
    return False


def _read_json_obj(path):
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold a JSON object")
    return data


def _write_json_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2) + "\n")
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def target_path(target, scope, root=None, home=None):
    base_home = Path(home) if home is not None else Path.home()
    if target == "claude":
        return (base_home / ".claude/settings.json") if scope == "user" else (Path(root) / ".claude/settings.local.json")
    if target == "antigravity":
        return (base_home / ".gemini/config/hooks.json") if scope == "user" else (Path(root) / ".agents/hooks.json")
    if target == "codex":
        return (base_home / ".codex/hooks.json") if scope == "user" else (Path(root) / ".codex/hooks.json")
    raise ValueError(f"unknown hook target '{target}'")


def merge_hook_config(target, data, command, uninstall=False):
    updated = json.loads(json.dumps(data))
    if target == "antigravity":
        if uninstall:
            updated.pop(HOOK_NAME, None)
        else:
            updated[HOOK_NAME] = {
                "PreToolUse": [{
                    "matcher": AGY_MATCHER,
                    "hooks": [{"type": "command", "command": command, "timeout": 10}],
                }]
            }
        return updated
    if target in ("claude", "codex"):
        hooks = updated.get("hooks")
        if not isinstance(hooks, dict):
            hooks = {}
        pre = hooks.get("PreToolUse")
        if not isinstance(pre, list):
            pre = []
        pre = [entry for entry in pre if not _is_triplepstack_hook(entry)]
        if not uninstall:
            pre.append({
                "matcher": CLAUDE_MATCHER,
                "hooks": [{"type": "command", "command": command}],
            })
        if pre:
            hooks["PreToolUse"] = pre
        else:
            hooks.pop("PreToolUse", None)
        if hooks:
            updated["hooks"] = hooks
        else:
            updated.pop("hooks", None)
        return updated
    raise ValueError(f"unknown hook target '{target}'")


def install_hooks(targets, scope="project", root=None, home=None, dry_run=False, uninstall=False, guard_path=None):
    """Idempotently install or remove PreToolUse guard hooks for Claude Code, Antigravity, and/or Codex."""
    command = _guard_command(guard_path)
    results = []
    for target in targets:
        path = target_path(target, scope, root=root, home=home)
        current = _read_json_obj(path)
        updated = merge_hook_config(target, current, command, uninstall=uninstall)
        if not dry_run:
            _write_json_atomic(path, updated)
        results.append({"target": target, "path": str(path), "config": updated, "dry_run": dry_run, "uninstall": uninstall})
    return results


def bundled_agents_dir():
    """Locate the bundled triplepstack-*.md agent files (works both standalone via npx skills add and in-repo)."""
    skill_dir = Path(__file__).resolve().parent.parent
    for candidate in (skill_dir / "assets/agents", skill_dir.parent.parent / "agents"):
        if candidate.is_dir() and any(candidate.glob("triplepstack-*.md")):
            return candidate
    raise ValueError("bundled triplepstack agent definitions not found")


def agent_target_dir(target, scope, root=None, home=None):
    base_home = Path(home) if home is not None else Path.home()
    if target == "claude":
        return (base_home / ".claude/agents") if scope == "user" else (Path(root) / ".claude/agents")
    if target == "antigravity":
        return (base_home / ".gemini/config/agents") if scope == "user" else (Path(root) / ".agents/agents")
    if target == "codex":
        return (base_home / ".codex/agents") if scope == "user" else (Path(root) / ".codex/agents")
    raise ValueError(f"unknown agent target '{target}'")


def install_agents(targets, scope="project", root=None, home=None, dry_run=False, uninstall=False, source_dir=None):
    """Idempotently install or remove the 4 triplepstack subagent files for Claude Code, Antigravity, and/or Codex."""
    src_dir = Path(source_dir) if source_dir is not None else bundled_agents_dir()
    sources = sorted(src_dir.glob("triplepstack-*.md"))
    if not sources:
        raise ValueError(f"no triplepstack-*.md agent files in {src_dir}")
    results = []
    for target in targets:
        dest_dir = agent_target_dir(target, scope, root=root, home=home)
        files = []
        if not uninstall and not dry_run:
            dest_dir.mkdir(parents=True, exist_ok=True)
        for src in sources:
            dst = dest_dir / src.name
            if uninstall:
                if dst.exists():
                    if not dry_run:
                        dst.unlink()
                    files.append(str(dst))
            else:
                if not dry_run:
                    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
                files.append(str(dst))
        results.append({"target": target, "dir": str(dest_dir), "files": files, "dry_run": dry_run, "uninstall": uninstall})
    return results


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
    outcome = evaluate(event)
    if outcome is None:
        return
    decision, reason = outcome
    emit(decision, reason, is_antigravity(event))


if __name__ == "__main__":
    main()
