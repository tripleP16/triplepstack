"""Install or remove triplepstack's guard hook and subagents for Claude Code, Antigravity and Codex.

Kept apart from guard.py, which is the hook itself: installing never changes what the hook decides.
"""

import json
import os
import tempfile
from pathlib import Path

HOOK_NAME = "triplepstack-guard"
GUARD = Path(__file__).resolve().parent / "guard.py"
# File tools, shells and every MCP tool: the guard itself decides, case-insensitively, which MCP tools write to a
# tracker or code host, so a server named in mixed case (claude_ai_Linear) or a new one still reaches it.
CLAUDE_MATCHER = "Write|Edit|MultiEdit|NotebookEdit|Read|Grep|Bash|mcp__.*"
AGY_MATCHER = "write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content|view_file|read_file|grep_search|run_command|run_workflow|call_mcp_tool|mcp_.*"
# Codex names its tools differently by version and surface; the Claude names cover its compatibility layer.
CODEX_MATCHER = "shell|exec_command|local_shell|unified_exec|apply_patch|read_file|write_file|Bash|Write|Edit|Read|Grep|mcp__.*"
# Antigravity's tool names: the IDE's (view_file, write_to_file, ...) and the CLI's (read_file, write_file, edit_file).
AGY_TOOLS = {
    "Read": ["view_file", "read_file"],
    "Grep": ["grep_search"],
    "Glob": ["find_by_name", "list_dir"],
    "Edit": ["replace_file_content", "multi_replace_file_content", "edit_file"],
    "Write": ["write_to_file", "write_file"],
    "Bash": ["run_command"],
}
# No subagent changes trackers or code hosts: the main session asks the user first.
AGY_DENIED_ALWAYS = ["call_mcp_tool"]
# A read-only subagent runs no code and starts no other agent, which could do what it may not.
AGY_DENIED_READ_ONLY = ["run_workflow", "invoke_subagent", "browser_subagent"]


def _guard_command(guard_path=None, target="claude", scope="user", root=None):
    """The hook command. For Claude Code in project scope, a guard inside the project is named from
    $CLAUDE_PROJECT_DIR, which Claude Code sets for every hook, so the file holds no path of this machine. Codex and
    Antigravity give hooks no such variable and do not promise which folder they start in, and a hook script that is
    not found can let tool calls through, so for them the guard keeps its full path: keep those hook files out of git."""
    script = Path(guard_path).resolve() if guard_path else GUARD
    top = Path(root).resolve() if root else None
    if target == "claude" and scope == "project" and top and (script == top or top in script.parents):
        return f'python3 "$CLAUDE_PROJECT_DIR/{script.relative_to(top).as_posix()}"'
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
                "PreToolUse": [
                    {
                        "matcher": AGY_MATCHER,
                        "hooks": [{"type": "command", "command": command, "timeout": 10}],
                    }
                ]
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
            pre.append(
                {
                    "matcher": CODEX_MATCHER if target == "codex" else CLAUDE_MATCHER,
                    "hooks": [{"type": "command", "command": command}],
                }
            )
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
    results = []
    for target in targets:
        command = _guard_command(guard_path, target=target, scope=scope, root=root)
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


def _frontmatter(text):
    """(fields, body) of a markdown file with a YAML-ish header of scalars and simple lists."""
    if not text.startswith("---\n"):
        return {}, text
    head, _, body = text[4:].partition("\n---\n")
    fields, key = {}, None
    for line in head.splitlines():
        if line.startswith("  - ") and key:
            fields.setdefault(key, []).append(line[4:].strip())
        elif ":" in line and not line.startswith(" "):
            key, _, value = line.partition(":")
            key, value = key.strip(), value.strip()
            fields[key] = value if value else []
    return fields, body


ADVISORY = (
    "Codex reads this agent's tool limits from its instructions only: they are advice, not enforced. Run "
    "the reviewer and auditor through 'flow review', which starts a read-only, sandboxed CLI instead."
)


def agent_for(target, text):
    """The agent file for one harness. Claude Code gets it as written. Antigravity gets native frontmatter: its own tool
    names in tools and disallowedTools, which its loader enforces, and subagent: true. Codex has no per-agent tool
    limits, so it gets name and description with the limits stated in the instructions, which are advice only."""
    if target == "claude":
        return text
    fields, body = _frontmatter(text)
    allowed = [t for t in fields.get("tools") or [] if t in AGY_TOOLS]
    read_only = not ({"Write", "Edit", "MultiEdit", "Bash"} & set(allowed))
    if read_only:
        rule = "You are read-only: read and search files, never edit, create or delete one, and never run a command that changes anything."
    else:
        rule = "Edit only the files your task names. Run only the checks your task names."
    header = f"---\nname: {fields.get('name', '')}\ndescription: {fields.get('description', '')}\n"
    if target == "antigravity":
        tools = [native for t in allowed for native in AGY_TOOLS[t]]
        denied = [native for t in ("Write", "Edit", "Bash") if t not in allowed for native in AGY_TOOLS[t]] + AGY_DENIED_ALWAYS
        if read_only:
            denied += AGY_DENIED_READ_ONLY
        header += "subagent: true\ntools:\n" + "".join(f"  - {t}\n" for t in tools)
        header += "disallowedTools:\n" + "".join(f"  - {t}\n" for t in denied)
        if fields.get("maxTurns"):
            header += f"maxTurns: {fields['maxTurns']}\n"
    return header + f"---\n\n> {rule}\n" + body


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
                    dst.write_text(agent_for(target, src.read_text(encoding="utf-8")), encoding="utf-8")
                files.append(str(dst))
        results.append({"target": target, "dir": str(dest_dir), "files": files, "dry_run": dry_run, "uninstall": uninstall})
    return results
