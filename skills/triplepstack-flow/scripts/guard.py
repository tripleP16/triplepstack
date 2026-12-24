#!/usr/bin/env python3
"""PreToolUse guard hook for triplepstack (Claude Code, Codex and Antigravity).

It is defense in depth, not the boundary: flow signs the files it owns, so an edit the guard misses is still caught
by `flow check`, and remote actions still go through the harness's own permission rules.

Protocols, detected from the event:
- Antigravity stdin:  {"hookEventName": "PreToolUse", "toolCall": {"name": ..., "args": {...}}, "cwd": ...}
  Antigravity stdout: {"decision": "deny"|"force_ask", "reason": "..."}
- Claude Code / Codex stdin:  {"tool_name": ..., "tool_input": {...}, "cwd": ...}
  stdout: {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny"|"ask", "permissionDecisionReason": "..."}}

Decisions:
- deny: writes to the state only flow may write (.flow/proof.json, findings.json, baseline.json, .flow/restore/,
  and flow's folder inside .git), by a file tool, a shell command or code run by an interpreter; code that loads
  flow's modules to sign state or swap its functions, or that names flow's signing key, however it reaches the
  interpreter (inline, heredoc, here-string, a script file, a module run with -m, stdin, a pipe, a runner such as
  `uv run`, or a script copied earlier in the same command); reading the signing key by any path, glob or folder; and
  changes to an installed copy of flow's scripts or hooks (a plugin cache or skills folder), which would switch off
  the gates or this guard.
- ask:  anything other people see or that changes a remote system (push, PR/MR/issue/release changes, `gh api` writes,
  publishing, deploys, tracker exports, tracker and code-host MCP writes), restarting a flow, relaxing project settings,
  editing the files that register hooks (by a file tool, a shell command or a script), decoded text piped into an
  interpreter, and replacing agent instruction files (a whole new AGENTS.md, CLAUDE.md or GEMINI.md by a file tool, or
  any shell write into one). Code that pushes or opens a PR from inside a program asks too.

What it cannot see: code that builds a path or a command from pieces at run time. `flow verify` reruns the locked
checks on the commit without trusting any flow file, so such forging still fails there.
- allow: everything else (no output, exit 0).
"""

import fnmatch
import glob
import json
import os
import posixpath
import re
import shlex
import sys
import tarfile
import zipfile

STATE_FILES = ("proof.json", "findings.json", "baseline.json")
WRITE_TOOLS = {
    "Write",
    "Edit",
    "MultiEdit",
    "NotebookEdit",
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "apply_patch",
}
READ_TOOLS = {"Read", "view_file", "read_file", "Grep", "grep_search"}
SHELL_TOOLS = {"Bash", "run_command", "shell", "exec_command", "local_shell", "unified_exec"}
CODE_TOOLS = {"run_workflow"}  # tools that run code the agent wrote, not a shell command
INTERPRETERS = re.compile(r"^(?:python(?:\d(?:\.\d+)?)?|pypy\d?|node|nodejs|deno|bun|ruby|perl|php|osascript)$")
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
# Programs that run the command after them. proofs.py keeps a table of the same programs; tests/test_guard_redteam.py
# checks the two agree.
WRAPPERS = {
    "env", "command", "builtin", "exec", "nice", "nohup", "sudo", "doas", "time", "timeout", "gtimeout", "xargs", "stdbuf",
    "caffeinate", "ionice", "xvfb-run", "setsid", "chronic",
}  # fmt: skip
KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "for", "in", "case", "esac", "!", "{", "}", "function"}
SEPARATORS = {";", "&&", "||", "|", "&", "|&", ";;", "(", ")", "\n"}
WRITE_PROGRAMS = {"rm", "mv", "cp", "ln", "unlink", "truncate", "tee", "install", "sponge", "rsync", "touch", "chmod", "shred", "patch"}
# Code that writes, removes or renames files, in the languages an agent reaches for in one-liners and heredocs.
CODE_WRITES = re.compile(
    # any open() mode that writes, its letters in any order (w, wt, w+b, rb+, bw, a, x), and os.open with write flags
    # (the arguments may hold calls nested two deep: open(Path('.flow/proof.json'), 'w'), open(os.path.join(a, str(b)), 'w'))
    r"open\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*?['\"][rbtU]*[wax+][rwaxbtU+]*['\"]|\bos\.open\s*\(|\bO_(?:WRONLY|RDWR|CREAT|TRUNC|APPEND)\b"
    r"|\b(?:subprocess\.\w+|os\.system|os\.popen|os\.exec\w*|execSync|spawnSync|spawn|exec)\s*\(\s*\[?\s*[fbr]?['\"]\s*"
    r"(?:rm|mv|cp|tee|truncate|dd|install|ln|sed|perl|rsync|touch)\b"
    r"|\.write_(?:text|bytes)\s*\(|\b(?:os\.)?(?:remove|unlink|replace|rename|truncate)\s*\("
    r"|shutil\.(?:rmtree|move|copy\w*)\s*\(|\.(?:unlink|rename|replace|touch)\s*\(|json\.dump\s*\("
    r"|\b(?:writeFile|appendFile|unlink|rm|rename|copyFile|truncate)(?:Sync)?\s*\(|\bfs\.(?:promises\.)?\w*(?:write|unlink|rm|rename)"
    r"|File\.(?:write|delete|rename)|\bunlink\s*\(|>\s*['\"]?\S*(?:proof|findings|baseline)\.json"
    # io.FileIO, open() with its mode in a variable (m = 'w'; open(p, m)), Node write streams in any case
    r"|\bFileIO\s*\(|\bopen\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*?,\s*(?:mode\s*=\s*)?[A-Za-z_]\w*\s*[,)]"
    r"|(?i:create_?write_?stream|write_?file(?:sync)?)\s*\("
)
# The key path written out, or built from its parts: Path('.git', 'triplepstack', 'key'), ... / 'triplepstack' / 'key'.
SIGNING_KEY = re.compile(r"triplepstack/key\b|['\"]triplepstack['\"]\s*[,/]\s*['\"]key['\"]")
# Code that loads flow's own modules and then signs state or swaps one of flow's functions: the way to forge signed
# state without touching the files directly. Both halves must be there, so ordinary scripts and the tests pass.
FLOW_MODULES = re.compile(r"\bgit_ops\b|triplepstack-flow/scripts|\bfrom\s+(?:proofs|review|gates)\s+import\b|\bimport\s+(?:proofs|gates)\b")
FLOW_SIGNERS = re.compile(
    r"\b(?:_sign|_signatures|_key|start_signing|save_baseline|store_review|add_history|take_review_id|new_review_id)\s*\("
    r"|\bsave\s*\([^)]*['\"](?:proof|findings|baseline)\.json"
    r"|\b(?:proofs|gates|git_ops|review|flow)\.\w+\s*=(?!=)"
)
OWN_SCRIPTS = os.path.dirname(os.path.realpath(__file__))
# Importing any of flow's modules from outside flow: everything they do for an agent, flow.py's subcommands do, and
# through them any state function can be reached under another name. A project's own module of the same name is fine.
FLOW_NAMES = {"flow", "git_ops", "proofs", "gates", "review", "tickets", "installer", "stack", "guard"}
IMPORTED = re.compile(
    r"(?:^|[;:]|\bthen\b|\bdo\b)\s*(?:from\s+([\w.]+)\s+import\b|import\s+((?:[\w.]+(?:\s+as\s+\w+)?\s*,\s*)*[\w.]+))"
    r"|\b(?:import_module|__import__)\s*\(\s*['\"]([\w.]+)['\"]"
    r"|\bspec_from_file_location\s*\([^)]*?(\w+)\.py\b",
    re.M,
)


def is_flow_scripts(folder):
    """A folder holding flow's scripts: this one, or another install or copy of them."""
    return os.path.isfile(os.path.join(folder, "git_ops.py")) and os.path.isfile(os.path.join(folder, "guard.py"))


def project_module(name, cwd):
    """Whether 'name' is the project's own module (next to where the code runs, or under src/), not flow's."""
    for folder in (cwd, os.path.join(cwd, "src")):
        for path, package in ((os.path.join(folder, name + ".py"), False), (os.path.join(folder, name, "__init__.py"), True)):
            if not os.path.isfile(path):
                continue
            real = os.path.realpath(path)
            home = os.path.dirname(os.path.dirname(real)) if package else os.path.dirname(real)
            if not is_flow_scripts(home) and not HARNESS_DIR.search(real.replace("\\", "/")):
                return True
    return False


def flow_imports(code, cwd):
    """flow's modules the code imports by name, leaving out a project's own module of the same name."""
    names = set()
    for found in IMPORTED.finditer(code):
        if found.group(2):
            names |= {part.split()[0].split(".")[0] for part in found.group(2).split(",") if part.strip()}
        for group in (1, 3, 4):
            if found.group(group):
                names.add(found.group(group).split(".")[0])
    return sorted(n for n in names & FLOW_NAMES if not (cwd and project_module(n, cwd)))


# Where harnesses install plugins and skills: a copy of flow there is never the project's own source.
HARNESS_DIR = re.compile(r"/\.(?:claude|agents|codex|gemini|antigravity)/")
# Files that register hooks, this guard among them.
HOOK_CONFIG = re.compile(
    r"(?:^|/)(?:\.claude/settings(?:\.local)?\.json|\.agents/hooks\.json|\.codex/hooks\.json|\.codex/config\.toml"
    r"|\.gemini/settings\.json|\.gemini/config/hooks\.json)$"
)
KEY_FOLDER = re.compile(r"(?:^|/)\.git/(?:worktrees/[^/]+/)?triplepstack/?$")
GIT_HOLDER = re.compile(r"(?:^|/)\.git(?:/worktrees(?:/[^/]+)?)?/?$")
LISTERS = {"ls", "stat", "du", "test", "[", "file", "realpath", "readlink", "dirname", "basename", "mkdir", "cd"}
# The same things as literal strings in a script file. A script is long, so a state path anywhere and a write anywhere
# is too loose there: the path must be a string of its own.
STATE_LITERAL = re.compile(
    r"""['"](?:[^'"\s]*/)?\.flow/(?:proof|findings|baseline)\.json['"]|['"](?:\./)?\.flow['"]"""
    r"""|['"](?:[^'"\s]*/)?\.flow/restore\b"""
)
KEY_LITERAL = re.compile(r"""triplepstack/key\b|['"]triplepstack['"]\s*[,/]\s*['"]key['"]""")
INSTALLED_COPY_LITERAL = re.compile(r"""['"][^'"\n]*/\.(?:claude|codex|gemini|agents|antigravity)/[^'"\n]*triplepstack[^'"\n]*['"]""")
HOOK_CONFIG_LITERAL = re.compile(
    r"""['"][^'"\s]*(?:\.claude/settings(?:\.local)?\.json|\.agents/hooks\.json"""
    r"""|\.codex/(?:hooks\.json|config\.toml)|\.gemini/(?:config/hooks|settings)\.json)['"]"""
)
REMOTE_IN_CODE = re.compile(
    r"""['"]git['"]\s*,\s*(?:['"]-[^'"]*['"]\s*,\s*)*['"]push['"]"""
    r"""|\b(?:system|popen|run|call|check_call|check_output|Popen|execSync|exec|spawnSync|spawn)\s*\(\s*[fbr]?['"]\s*"""
    r"""(?:git\s+(?:-\S+\s+)*push|gh\s+(?:pr|issue|release)\s+(?:create|merge|close|edit|comment)"""
    r"""|glab\s+(?:mr|issue)\s+(?:create|merge|close|update|note))\b"""
    r"""|['"]gh['"]\s*,\s*['"](?:pr|issue|release)['"]\s*,\s*['"](?:create|merge|close|edit|comment)['"]"""
    r"""|['"]glab['"]\s*,\s*['"](?:mr|issue)['"]\s*,\s*['"](?:create|merge|close|update|note)['"]"""
)
AWKS = {"awk", "gawk", "mawk", "nawk"}
# Runners that start another program: `uv run python x.py` runs python. None: the next word is the program.
RUNNERS = {
    "uv": {"run"},
    "poetry": {"run"},
    "pipenv": {"run"},
    "pdm": {"run"},
    "hatch": {"run"},
    "rye": {"run"},
    "pixi": {"run"},
    "conda": {"run"},
    "mamba": {"run"},
    "micromamba": {"run"},
    "bundle": {"exec"},
    "pnpm": {"exec", "dlx"},
    "yarn": {"exec", "dlx"},
    "direnv": {"exec"},
    "mise": {"exec", "x"},
    "asdf": {"exec"},
    "pipx": {"run"},
    "uvx": None,
    "npx": None,
    "bunx": None,
}
RUNNER_VALUE_OPTS = {
    "--with",
    "--with-requirements",
    "--with-editable",
    "--python",
    "-p",
    "--directory",
    "--project",
    "--env-file",
    "--extra",
    "--group",
    "--index",
    "--from",
    "-n",
    "--name",
    "--prefix",
    "-e",
    "--environment",
    "--cwd",
    "-C",
    "--package",
}
# How each interpreter takes code inline and which short options take a value, so -uc '...', -c'...' and -W ignore
# are read the way the interpreter reads them.
CODE_FLAGS = {"python": "c", "node": "ep", "ruby": "e", "perl": "eE", "php": "r", "osascript": "e"}
VALUE_FLAGS = {"python": "mWXQ", "node": "rC", "ruby": "rICx", "perl": "IMmx", "php": "fdcz", "osascript": "l"}
LONG_CODE = {"--eval", "--print"}
LONG_VALUE = {"--require", "--import", "--loader", "--experimental-loader", "--input-type", "--env-file", "--conditions"}
READERS = {"cat", "head", "tail", "tac", "less", "more", "bat"}
DECODERS = re.compile(r"^(?:base64|base32|xxd|openssl|gunzip|zcat|uudecode|rev)$")
# .flow as a path, not an attribute or method such as self.flow(...)
STATE_HINT = re.compile(r"(?<![\w)\]])\.flow\b(?!\s*\()|(?:proof|findings|baseline)\.json|triplepstack/(?:key|signatures|baseline|pending)")
# Claude and Codex name MCP tools mcp__server__tool; Antigravity uses one underscore (mcp_linear_create_issue).
TRACKER_MCP = re.compile(r"^mcp__?.*(?:github|gitlab|linear|jira|atlassian|bitbucket|azure[-_]?devops)", re.I)
MCP_READ_VERBS = {"get", "list", "search", "read", "fetch", "query", "view", "describe", "retrieve", "check", "find", "show", "whoami", "aggregate", "download"}


def mcp_reads_only(tool):
    """Whether a tracker MCP tool only reads, judged by the first verb of its action (get_issue, ListIssues,
    jira_get_issue). An unknown verb counts as a write, so a new write tool asks rather than slipping through, and a
    write verb anywhere after the first verb (check_and_merge_pr) makes it a write."""
    # mcp__<server>__<action> or mcp_<server>_<action>: the action may start with a product word (jira_get_issue) and
    # an Antigravity server name may hold underscores, so the action starts at the first verb word.
    action = tool.rsplit("__", 1)[-1] if "__" in tool else tool
    words = [w.lower() for w in re.split(r"[_\-]+|(?<=[a-z])(?=[A-Z])", action) if w][0 if "__" in tool else 1 :]
    verbs = [i for i, w in enumerate(words) if w in MCP_READ_VERBS or w in MCP_WRITE_VERBS]
    return bool(verbs) and words[verbs[0]] in MCP_READ_VERBS and not any(w in MCP_WRITE_VERBS for w in words[verbs[0] :])


MCP_WRITE_VERBS = {
    "create",
    "update",
    "delete",
    "edit",
    "add",
    "remove",
    "set",
    "post",
    "merge",
    "close",
    "comment",
    "transition",
    "assign",
    "move",
    "write",
    "upload",
    "submit",
    "resolve",
    "reopen",
    "push",
    "approve",
}
# A connector may be named by an id rather than by the product (mcp__f7b3450f-...__CreateIssue): its action words say
# it changes a ticket, pull request or comment others see.
TRACKER_ACTION = re.compile(
    r"issue|pull[_-]?request|merge[_-]?request|(?:^|[_-])(?:pr|mr)(?:$|[_-])|comment|ticket|"
    r"work[_-]?item|epic|story|sprint|cycle|milestone|release|review",
    re.I,
)


def tracker_write(tool):
    """Whether an MCP tool changes a tracker or code host: named for one, or with a ticket-like action, and not read-only."""
    if not re.match(r"^mcp_", tool):
        return False
    action = tool.rsplit("__", 1)[-1] if "__" in tool else tool
    snake = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", action)
    return (bool(TRACKER_MCP.match(tool)) or bool(TRACKER_ACTION.search(snake))) and not mcp_reads_only(tool)


INSTRUCTION_FILES = re.compile(r"(?:^|/)(?:AGENTS|CLAUDE|GEMINI)\.md$")


def is_antigravity(event):
    return isinstance(event.get("toolCall"), dict) or "hookEventName" in event and "tool_name" not in event


def extract_call(event):
    if isinstance(event.get("toolCall"), dict):
        tc = event["toolCall"]
        name, args = str(tc.get("name") or ""), tc.get("args") or {}
        if name == "call_mcp_tool" and isinstance(args, dict):
            # one tool for every MCP server: judge it by the server and tool it names
            server = str(args.get("ServerName") or args.get("server_name") or args.get("server") or "")
            tool = str(args.get("ToolName") or args.get("tool_name") or args.get("tool") or "")
            inner = args.get("Arguments") or args.get("arguments") or {}
            return f"mcp__{server}__{tool}", inner if isinstance(inner, dict) else {}
        return name, args
    return str(event.get("tool_name") or ""), event.get("tool_input") or {}


# --- paths ----------------------------------------------------------------------------------------------------------


def _real(path, cwd):
    """The path with ~, the working folder and symbolic links resolved, as forward-slash text."""
    text = os.path.expanduser(str(path or "").replace("\\", "/").strip())
    if not text:
        return ""
    if not os.path.isabs(text) and cwd:
        text = os.path.join(cwd, text)
    try:
        text = os.path.realpath(text) if os.path.isabs(text) else posixpath.normpath(text)
    except (OSError, ValueError):
        text = posixpath.normpath(text)
    return text.replace("\\", "/")


def protected_state(path, cwd=""):
    """Whether a path is state only flow may write."""
    for candidate in {posixpath.normpath(str(path or "").replace("\\", "/")), _real(path, cwd)}:
        if not candidate or candidate == ".":
            continue
        # a glob that matches the folder (.fl*, .f?ow, .[f]low) counts as naming it
        parts = [".flow" if any(c in part for c in "*?[") and fnmatch.fnmatchcase(".flow", part) else part for part in candidate.split("/")]
        if ".flow" in parts:
            rest = parts[len(parts) - 1 - parts[::-1].index(".flow") + 1 :]
            if not rest:
                return True  # the folder itself: rm -rf .flow, mv .flow elsewhere
            if rest[0] in STATE_FILES or rest[0] == "restore" or any(ch in rest[0] for ch in "*?["):
                return True
        if re.search(r"(?:^|/)\.git/(?:worktrees/[^/]+/)?triplepstack(?:/|$)", candidate):
            return True
    return False


def _flow_folder(folder):
    return bool(folder) and (folder == OWN_SCRIPTS or all(os.path.isfile(os.path.join(folder, n)) for n in ("guard.py", "git_ops.py", "flow.py")))


def _holds_flow(folder):
    """Whether a folder is a plugin root, a skill folder or a skills folder with a copy of flow in it."""
    return any(_flow_folder(os.path.join(folder, *sub)) for sub in (("scripts",), ("triplepstack-flow", "scripts"), ("skills", "triplepstack-flow", "scripts")))


def _work_tree(folder):
    """The top of the git work tree holding a folder, or the folder itself: a session started in a subfolder of the
    project still works on the project."""
    probe = folder
    while probe and probe != os.path.dirname(probe):
        if os.path.exists(os.path.join(probe, ".git")):
            return probe
        probe = os.path.dirname(probe)
    return folder


def guard_tamper(path, cwd="", whole=False):
    """Whether a write to this path changes an installed copy of flow's scripts or hooks (a plugin cache, a skills
    folder), which would switch off the gates or this guard. With whole, removing or moving a folder that holds one
    counts too. When the project is triplepstack itself, its own source stays editable."""
    real = _real(path, cwd)
    if not real or not os.path.isabs(real):
        return False
    plugin_root = os.path.dirname(os.path.dirname(os.path.dirname(OWN_SCRIPTS)))
    parent = os.path.dirname(real)
    hit = (
        _flow_folder(parent)
        or _flow_folder(real)
        or real in (os.path.join(plugin_root, "hooks", "hooks.json"), os.path.join(plugin_root, "hooks.json"))
        or (os.path.basename(real) == "hooks.json" and (_holds_flow(parent) or _holds_flow(os.path.dirname(parent))))
        or (whole and ((OWN_SCRIPTS + "/").startswith(real.rstrip("/") + "/") or _holds_flow(real)))
    )
    if not hit:
        return False
    here = _work_tree(_real(cwd, "")) if cwd else ""
    inside = bool(here) and (real + "/").startswith(here.rstrip("/") + "/")
    return not inside or bool(HARNESS_DIR.search(real))


# --- shell parsing ----------------------------------------------------------------------------------------------------

HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][\w-]*)\1([^\n]*)\n(.*?)(?:\n\s*\2[ \t]*(?=\n|$)|\Z)", re.S)


def split_heredocs(command):
    """(command without here-document bodies, [(program reading it, body)]). shlex cannot see bodies, and a body is
    data for its program, not commands of the outer shell."""
    bodies = []

    def cut(found):
        line_start = command.rfind("\n", 0, found.start()) + 1
        before = command[line_start : found.start()]
        parts = segments(tokens_of(before) or []) if before.strip() else []
        words = strip_prefix([w for w in parts[-1] if not isinstance(w, tuple)]) if parts else []
        program = posixpath.basename(words[0]) if words else ""
        bodies.append((program, found.group(4)))
        return "<<" + found.group(1) + found.group(2) + found.group(1) + found.group(3)

    return HEREDOC.sub(cut, command), bodies


def process_substitutions(command):
    """(command with each <(...) and >(...) replaced by a placeholder word, {placeholder: the command inside})."""
    out, inner, i = [], {}, 0
    while i < len(command):
        if command.startswith(("<(", ">("), i):
            j, depth = i + 2, 1
            while j < len(command) and depth:
                depth += {"(": 1, ")": -1}.get(command[j], 0)
                j += 1
            name = f"__procsub{len(inner)}__"
            inner[name] = command[i + 2 : j - 1]
            out.append(f" {name} ")
            i = j
            continue
        out.append(command[i])
        i += 1
    return "".join(out), inner


def emitted_text(command, cwd):
    """What a command prints, as far as it can be known before it runs: echo and printf arguments, here-documents
    and here-strings given to a reader, and the files a reader prints. It is what a shell or interpreter reading
    that output would run."""
    command, bodies = split_heredocs(command)
    out = [body for program, body in bodies if program in READERS or program in ("echo", "printf")]
    for words in segments(tokens_of(command) or command.split()):
        plain = strip_prefix([w for w in words if not isinstance(w, tuple)])
        if not plain:
            continue
        prog = posixpath.basename(plain[0])
        if prog in ("echo", "printf"):
            out.append(" ".join(a for a in plain[1:] if not re.fullmatch(r"-[neE]+", a)))
        elif prog in READERS:
            out += [script_text(a, cwd) for a in plain[1:] if not a.startswith("-")]
            out += [w[1] for w in words if isinstance(w, tuple) and w[0] == "<<<"]
    return "\n".join(t for t in out if t)


def _substitutions(command):
    """Text inside $(...) and backticks, run as commands of their own."""
    found = re.findall(r"`([^`]*)`", command)
    depth, start = 0, None
    for i, ch in enumerate(command):
        if command.startswith("$(", i) and not command.startswith("$((", i):
            if depth == 0:
                start = i + 2
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
            if depth == 0 and start is not None:
                found.append(command[start:i])
    return found


def tokens_of(command):
    lexer = shlex.shlex(command.replace("\\\n", " "), posix=True, punctuation_chars=";&|()<>\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return None  # an unclosed quote: the shell would refuse it too, so judge the raw text


SUBSHELL_OPEN, SUBSHELL_CLOSE = ["("], [")"]  # markers segments(scopes=True) puts between commands


def segments(tokens, scopes=False):
    """Simple commands: tokens between separators, with redirections kept as ('>', target) pairs. With scopes, a
    subshell's '(' and ')' come out as SUBSHELL_OPEN and SUBSHELL_CLOSE, so a 'cd' inside it can be undone after it."""
    current, out = [], []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in SEPARATORS or tok == "\n":
            if current:
                out.append(current)
            current = []
            if scopes and tok in ("(", ")"):
                out.append(SUBSHELL_OPEN if tok == "(" else SUBSHELL_CLOSE)
        elif re.fullmatch(r"\d*(?:>>?|>\||&>>?|<>)", tok) or tok in (">", ">>", ">|", "&>", "&>>"):
            target = tokens[i + 1] if i + 1 < len(tokens) else ""
            current.append((">", target))
            i += 1
        elif tok in ("<", "<<<"):
            current.append((tok, tokens[i + 1] if i + 1 < len(tokens) else ""))  # input file, or here-string code
            i += 1
        elif tok in ("<<", "<<-"):
            i += 1  # here-doc word: the body is judged by split_heredocs
        else:
            current.append(tok)
        i += 1
    if current:
        out.append(current)
    return out


def strip_prefix(words):
    """Drop keywords, VAR=value assignments and wrappers such as env, sudo or timeout 5 before the real program."""
    words = list(words)
    while words:
        head = words[0]
        if head in KEYWORDS or re.fullmatch(r"[A-Za-z_]\w*=.*", head):
            words.pop(0)
            continue
        name = posixpath.basename(head)
        if name in WRAPPERS:
            words.pop(0)
            while words and (words[0].startswith("-") or re.fullmatch(r"[A-Za-z_]\w*=.*|\d+[smhd]?", words[0])):
                flag = words.pop(0)
                if name == "env" and (flag in ("-S", "--split-string") or flag.startswith(("-S", "--split-string="))):
                    # env -S 'git push origin': the string is split into the command it runs
                    text = flag.partition("=")[2] if flag.startswith("--split-string=") else flag[2:] if len(flag) > 2 else (words.pop(0) if words else "")
                    try:
                        words[:0] = shlex.split(text)
                    except ValueError:
                        words[:0] = text.split()
                    continue
                if (
                    (
                        flag in ("-u", "-g", "-n", "-s", "-k", "-C", "-I", "-P", "-n1")
                        and words
                        and name in ("sudo", "doas", "timeout", "gtimeout", "xargs", "nice")
                    )
                    or flag in ("-c", "-n", "-p", "-s", "-f", "-e", "-w")
                    and words
                    and name in ("ionice", "xvfb-run")
                ):
                    words.pop(0)
            continue
        if name in RUNNERS and (RUNNERS[name] is None or words[1:2] and words[1] in RUNNERS[name]):
            del words[: 1 if RUNNERS[name] is None else 2]
            if name == "mise" and "--" in words:
                del words[: words.index("--") + 1]  # mise exec python@3 node@20 -- <command>
            while words and words[0].startswith("-"):
                flag = words.pop(0)
                if flag in RUNNER_VALUE_OPTS and words:
                    words.pop(0)
            if name == "direnv" and words:
                words.pop(0)  # the folder whose environment it loads
            continue
        break
    return words


def _family(prog):
    if re.match(r"^(?:python|pypy)", prog):
        return "python"
    if prog in ("node", "nodejs", "deno", "bun"):
        return "node"
    return prog if prog in CODE_FLAGS else ""


# Modules that run a script or code they are handed (python3 -m <module> ...), with the options that take a value.
RUNNER_MODULES = {
    "runpy": set(),
    "cProfile": {"-o", "-s", "--outfile", "--sort"},
    "profile": {"-o", "-s", "--outfile", "--sort"},
    "trace": {"-f", "--file", "-C", "--coverdir", "--ignore-module", "--ignore-dir"},
    "pdb": {"-c", "--command"},
    "timeit": {"-n", "--number", "-r", "--repeat", "-s", "--setup", "-u", "--unit"},
    "code": set(),  # an interactive console: it runs what it reads on stdin
}


def interpreter_parts(prog, args):
    """(inline code pieces, module, script path) that an interpreter call runs, with its options read as it reads them:
    attached and combined short flags (-c'...', -uc '...') and options that take a value (-W ignore, -X dev, -r mod)."""
    family = _family(prog)
    codes, module, script = [], "", ""
    i = 0
    while i < len(args):
        arg = args[i]
        nxt = args[i + 1] if i + 1 < len(args) else ""
        if arg == "--":
            script = "" if nxt == "-" else nxt
            break
        if arg == "-":
            break  # the program comes on stdin
        if arg.startswith("--"):
            name, eq, value = arg.partition("=")
            if name in LONG_CODE:
                codes.append(value if eq else nxt)
                i += 0 if eq else 1
            elif name in LONG_VALUE and not eq:
                i += 1
            i += 1
            continue
        if arg.startswith("-") and len(arg) > 1:
            for j, ch in enumerate(arg[1:], start=1):
                rest = arg[j + 1 :]
                if ch in CODE_FLAGS.get(family, ""):
                    codes.append(rest or nxt)
                    i += 0 if rest else 1
                    break
                if ch in VALUE_FLAGS.get(family, ""):
                    i += 0 if rest else 1
                    if family == "python" and ch == "m":
                        module = rest or nxt
                    elif family == "php" and ch == "f":
                        script = rest or nxt
                    break
            i += 1
            if family == "python" and (codes or module):
                if module in RUNNER_MODULES:
                    # modules that run a script or code they are given: its file, or for timeit its statements
                    rest_args, takes = args[i:], RUNNER_MODULES[module]
                    j = 0
                    while j < len(rest_args):
                        a = rest_args[j]
                        if a in takes:
                            # timeit's setup and pdb's commands ('!import os; ...') are code run before the script
                            if (module, a) in (("timeit", "-s"), ("timeit", "--setup"), ("pdb", "-c"), ("pdb", "--command")) and j + 1 < len(rest_args):
                                codes.append(rest_args[j + 1])
                            j += 2
                            continue
                        attached = re.match(r"^(?:--setup=|--command=|-s(?=.)|-c(?=.))(.*)$", a, re.S)
                        if attached and module in ("timeit", "pdb"):
                            codes.append(attached.group(1))
                            j += 1
                            continue
                        if a.startswith("-"):
                            j += 1
                            continue
                        if module == "timeit":
                            codes.append(a)
                            j += 1
                            continue
                        script = a
                        break
                break  # what follows is that program's own arguments
            continue
        if prog in ("deno", "bun") and arg in ("run", "x", "test", "eval"):
            if arg == "eval":
                codes.append(nxt)
                break
            i += 1
            continue
        script = arg
        break
    return codes, module, script


def awk_parts(args):
    """(program text pieces, program file) of an awk call."""
    codes, script, i = [], "", 0
    while i < len(args):
        arg = args[i]
        nxt = args[i + 1] if i + 1 < len(args) else ""
        if arg in ("-f", "--file"):
            script = nxt
            i += 2
            continue
        if arg in ("-e", "--source"):
            codes.append(nxt)
            i += 2
            continue
        if arg in ("-F", "-v", "--assign", "--field-separator", "-i", "--include"):  # '-i inplace' is not the program
            i += 2
            continue
        if arg.startswith("-"):
            i += 1
            continue
        if not script and not codes:
            codes.append(arg)
        break
    return codes, script


GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
GH_VALUE_OPTS = {"-R", "--repo", "--hostname"}
GH_WRITES = {
    "pr": {"create", "merge", "ready", "close", "reopen", "edit", "comment", "review", "lock", "unlock"},
    "issue": {"create", "close", "reopen", "edit", "comment", "delete", "transfer", "lock", "unlock", "pin", "unpin", "develop"},
    "release": {"create", "delete", "edit", "upload", "delete-asset"},
    "repo": {"create", "delete", "edit", "fork", "archive", "unarchive", "rename", "sync", "set-default"},
    "workflow": {"run", "enable", "disable"},
    "run": {"rerun", "cancel", "delete"},
    "secret": {"set", "delete"},
    "variable": {"set", "delete"},
    "label": {"create", "edit", "delete", "clone"},
    "gist": {"create", "edit", "delete"},
    "project": {"create", "edit", "delete", "item-add", "item-edit", "item-delete"},
}
GLAB_WRITES = {
    "mr": {"create", "merge", "approve", "close", "reopen", "update", "note", "rebase", "revoke"},
    "issue": {"create", "close", "reopen", "update", "note", "delete"},
    "release": {"create", "delete", "upload"},
    "repo": {"create", "delete", "fork", "archive"},
    "ci": {"run", "retry", "cancel", "delete"},
    "variable": {"set", "delete", "update"},
}
PUBLISH = {
    "npm": {"publish", "unpublish", "deprecate"},
    "pnpm": {"publish"},
    "yarn": {"publish", "npm"},
    "bun": {"publish"},
    "cargo": {"publish", "yank"},
    "twine": {"upload"},
    "gem": {"push", "yank"},
    "poetry": {"publish"},
    "uv": {"publish"},
    "flit": {"publish"},
    "hatch": {"publish"},
    "docker": {"push"},
    "podman": {"push"},
    "helm": {"install", "upgrade", "uninstall", "push"},
    "kubectl": {"apply", "delete", "create", "patch", "replace", "rollout", "scale", "set", "edit"},
    "terraform": {"apply", "destroy", "import"},
    "tofu": {"apply", "destroy"},
    "pulumi": {"up", "destroy"},
    "vercel": {"deploy", "--prod"},
    "netlify": {"deploy"},
    "fly": {"deploy"},
    "flyctl": {"deploy"},
    "wrangler": {"deploy", "publish"},
    "firebase": {"deploy"},
    "dart": {"pub"},
    "flutter": {"pub"},
}


HTTP_CLIENTS = {"curl", "wget", "http", "https", "xh", "xhs"}
HTTP_DATA = re.compile(r"^(?:-d|-F|-T|--data(?:-\w+)?|--json|--form(?:-string)?|--upload-file|--post-data|--post-file|--body-data|--body-file)(?:=|$)")
LOCAL_URL = re.compile(r"^(?:https?://)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]|[\w.-]+\.localhost)(?::\d+)?(?:[/?#]|$)", re.I)


def standing_yes_covers(action, words):
    """Whether TRIPLEPSTACK_ALLOW_REMOTE=1, the user's standing yes for delivery work, covers this remote action: a
    plain push, a PR, MR or issue change, a tracker export. Publishing, deploying, infrastructure, raw API writes,
    deleting and rewriting history always ask."""
    args = words[1:]
    if action == "git push":
        rewrites = {"-f", "--force", "--force-with-lease", "--force-if-includes", "-d", "--delete", "--mirror", "--prune", "--all", "--tags"}
        return not any(a in rewrites or a.startswith(("--force", "+")) or (":" in a and a.split(":", 1)[0] == "") for a in args)
    if action.endswith((" delete", " transfer", " archive")):
        return False
    if action.startswith(("gh pr ", "gh issue ", "glab mr ", "glab issue ", "acli jira ", "az boards ", "az repos pr ")):
        return True
    return action.endswith("export --go")


AZ_GROUPS = {"repos", "boards", "pipelines", "devops", "artifacts"}
AZ_WRITES = {"create", "update", "delete", "set-vote", "add", "remove", "run", "complete", "abandon", "reactivate", "queue", "publish", "import", "set"}


def http_write(prog, args):
    """Whether an HTTP client call sends data or uses a writing method to a host other than this machine."""
    method, bundled_data = "", False
    for i, arg in enumerate(args):
        if arg in ("-X", "--request", "--method") and i + 1 < len(args):
            method = args[i + 1].upper()
        elif re.fullmatch(r"-X[A-Za-z]+", arg):
            method = arg[2:].upper()
        elif arg.startswith(("--request=", "--method=")):
            method = arg.partition("=")[2].upper()
        elif prog == "curl" and len(arg) > 2 and re.fullmatch(r"-[a-zA-Z]\S*", arg):
            # bundled short flags (-sd data, -sX POST, -dfoo=1): the first one that takes a value ends the bundle
            for j, ch in enumerate(arg[1:], start=1):
                if ch in "dFTXHoAubcEeKmrwxyzYCDPQt":
                    value = arg[j + 1 :] or (args[i + 1] if i + 1 < len(args) else "")
                    if ch == "X":
                        method = value.upper()
                    elif ch in "dFT":
                        bundled_data = True
                    break
    plain = [a for a in args if not a.startswith("-")]
    if prog in ("http", "https", "xh", "xhs") and plain and plain[0].isupper():
        method = plain[0]
        plain = plain[1:]
    sends = (
        bundled_data
        or any(HTTP_DATA.match(a) for a in args)
        or (prog in ("http", "https", "xh", "xhs") and any(re.match(r"^[\w.-]+:?=", a) for a in plain[1:]))
    )
    if not (sends or method and method not in ("GET", "HEAD", "OPTIONS")):
        return False
    # curl --url=<u> and --url <u> name a host too, so a local URL beside them does not make the call local
    given = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "--url"] + [a.partition("=")[2] for a in args if a.startswith("--url=")]
    urls = given + [a for a in plain if re.match(r"^(?:https?://|[\w.-]+\.[a-z]{2,}(?:[:/]|$)|localhost|127\.|\[::1\])", a, re.I)]
    return not urls or not all(LOCAL_URL.match(u) for u in urls)


def _after_options(words, value_opts):
    rest = list(words)
    while rest and rest[0].startswith("-"):
        flag = rest.pop(0)
        if flag in value_opts and rest:
            rest.pop(0)
    return rest


def remote_action(words):
    """A short name for the remote or shared change a simple command makes, or ''."""
    if not words:
        return ""
    prog = posixpath.basename(words[0])
    args = words[1:]
    if prog == "git":
        rest = _after_options(args, GIT_VALUE_OPTS)
        return "git push" if rest[:1] == ["push"] else ""
    if prog == "gh":
        rest = _after_options(args, GH_VALUE_OPTS)
        if rest[:1] == ["api"]:
            flags = " ".join(rest[1:])
            method = re.search(r"(?:-X|--method)[=\s]*([A-Za-z]+)", flags)  # also -XPOST
            if (method and method.group(1).upper() != "GET") or (not method and re.search(r"(?:^|\s)(?:-[fF]|--field\b|--raw-field\b|--input\b)", flags)):
                return "gh api write"
            return ""
        if len(rest) >= 2 and rest[1] in GH_WRITES.get(rest[0], ()):
            return f"gh {rest[0]} {rest[1]}"
        return ""
    if prog == "glab":
        rest = _after_options(args, {"-R", "--repo"})
        # '-X POST', '-XPOST', '--method=PATCH': any method but GET writes
        if rest[:1] == ["api"] and re.search(
            r"(?:-X|--method)[=\s]*(?!GET\b)[A-Za-z]+|(?:^|\s)(?:-[fF]|--field\b|--raw-field\b|--input\b)", " ".join(rest[1:])
        ):
            return "glab api write"
        if len(rest) >= 2 and rest[1] in GLAB_WRITES.get(rest[0], ()):
            return f"glab {rest[0]} {rest[1]}"
        return ""
    if prog == "acli":
        rest = _after_options(args, {"--config", "--profile", "--site"})
        if len(rest) >= 3 and rest[0] == "jira" and rest[2] in {"create", "edit", "transition", "comment", "delete", "assign", "link"}:
            return f"acli jira {rest[1]} {rest[2]}"
    if prog == "az":
        head = []
        for arg in _after_options(args, {"--subscription", "--output", "-o", "--query", "--org", "--organization", "--project", "-p", "--detect"}):
            if arg.startswith("-"):
                break
            head.append(arg)
        if head[:1] and head[0] in AZ_GROUPS and any(w in AZ_WRITES for w in head[1:4]):
            return "az " + " ".join(head[:4])
        return ""
    if prog in HTTP_CLIENTS and http_write(prog, args):
        return f"{prog} sending data to a remote host"
    if prog in PUBLISH:
        rest = _after_options(args, set())
        if (
            rest
            and rest[0] in PUBLISH[prog]
            and not (prog in ("dart", "flutter") and rest[1:2] != ["publish"])
            and not (prog == "yarn" and rest[0] == "npm" and rest[1:2] != ["publish"])
        ):
            return f"{prog} {rest[0]}"
        if prog == "vercel" and "--prod" in args:
            return "vercel --prod"
        return ""
    if INTERPRETERS.match(prog):
        script = interpreter_parts(prog, args)[2]
        name = posixpath.basename(script)
        if name in ("green.py", "mig.py") and "export" in args and any(a == "--go" or a.startswith("--go=") for a in args):
            return f"{name} export --go"
        if name == "flow.py" and "start" in args and "--restart" in args:
            return "flow start --restart"
        if name == "flow.py" and "compound" in args and ("--force" in args or any(INSTRUCTION_FILES.search(a) for a in args)):
            return "flow compound over an instruction file"
    return ""


REVIEW_CLIS = ("claude", "codex", "agy")


def unlisted_reviewer(words, here):
    """A question when 'flow.py review <cli>' would send the project's code to a CLI that the project's settings do not
    list under review or audit, or '' when they do (the user agreed to those already)."""
    prog, args = (words[0].rsplit("/", 1)[-1], words[1:]) if words else ("", [])
    if not INTERPRETERS.match(prog) or posixpath.basename(interpreter_parts(prog, args)[2]) != "flow.py":
        return ""
    # the words that are not options or an option's value: 'review --mode audit codex' names codex, not audit
    rest, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg.startswith("-"):
            skip = arg in ("--mode", "--flavor", "--timeout", "--base", "--file", "--reviewer")
        else:
            rest.append(arg)
    at = rest.index("review") if "review" in rest else -1
    target = rest[at + 1] if at >= 0 and at + 1 < len(rest) else ""
    if target not in REVIEW_CLIS + ("all",):
        return ""
    listed = set()
    for folder in (os.path.expanduser("~"), _work_tree(here or os.getcwd())):  # the user's settings, then the project's
        try:
            with open(os.path.join(folder, ".triplepstack", "settings.json"), encoding="utf-8") as handle:
                saved = json.load(handle)
            listed |= {str(c) for key in ("review", "audit") for c in (saved.get(key) or []) if isinstance(saved, dict)}
        except (OSError, ValueError, AttributeError, TypeError):
            pass
    if target == "all" or target in listed:
        return ""  # 'flow review all' only uses the CLIs listed in settings, and refuses when none are
    return (
        f"flow review {target} sends the change and the code around it to {target}, which no .triplepstack/settings.json "
        "lists under review or audit. Confirm the user agrees to share the code with it."
    )


def copy_target(prog, args):
    """(where cp, mv, ln, install or rsync writes, [what it copies]): the last name, or the folder given with
    -t / --target-directory, which GNU tools take before the sources."""
    named, target, i = [], "", 0
    while i < len(args):
        arg = args[i]
        if (arg == "--target-directory" or re.fullmatch(r"-[a-zA-Z]*t", arg)) and i + 1 < len(args) and prog in ("cp", "mv", "ln", "install"):
            target, i = args[i + 1], i + 2
            continue
        if arg.startswith("--target-directory="):
            target = arg.split("=", 1)[1]
        elif re.fullmatch(r"-[a-zA-Z]*t\S+", arg) and prog in ("cp", "mv", "ln", "install"):
            target = arg[arg.index("t") + 1 :]
        elif not arg.startswith("-"):
            named.append(arg)
        i += 1
    if target:
        return target, named
    return (named[-1], named[:-1]) if len(named) >= 2 else ("", named)


def state_write(words, cwd):
    """Whether a simple command writes to flow-owned state."""
    if not words:
        return False
    redirects = [w[1] for w in words if isinstance(w, tuple) and w[0] == ">"]
    stdin = [w[1] for w in words if isinstance(w, tuple) and w[0] == "<"]
    plain = [w for w in words if not isinstance(w, tuple)]
    if any(protected_state(t, cwd) or guard_tamper(t, cwd) for t in redirects):
        return True
    plain = strip_prefix(plain)
    if not plain:
        return False
    prog = posixpath.basename(plain[0])
    args = plain[1:]
    if prog == "patch":
        # the files a patch changes are named inside it, whether it is given with -i or fed on stdin
        given = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-i", "--input")] + [a.partition("=")[2] for a in args if a.startswith("--input=")]
        if any(patch_touches_state(p, cwd) for p in given + stdin):
            return True
    # gawk edits its files in place with '-i inplace' (also '-iinplace', '--include=inplace', '--include inplace')
    awk_inplace = prog in AWKS and any(
        a in ("-iinplace", "--include=inplace") or (a in ("-i", "--include") and args[n + 1 : n + 2] == ["inplace"]) for n, a in enumerate(args)
    )
    if awk_inplace or prog in WRITE_PROGRAMS or (prog in ("sed", "perl", "ruby") and any(re.fullmatch(r"-[a-zA-Z]*i\S*|--in-place\S*", a) for a in args)):
        named = [a for a in args if not a.startswith("-")]
        if any(protected_state(a, cwd) for a in named):
            return True
        target, sources = copy_target(prog, args)
        if prog in ("cp", "ln", "install", "rsync"):
            return guard_tamper(target, cwd) if target else False
        if prog == "mv":
            return any(guard_tamper(a, cwd, whole=True) for a in sources) or bool(target and guard_tamper(target, cwd))
        return any(guard_tamper(a, cwd, whole=prog in ("rm", "unlink", "shred", "chmod")) for a in named)
    if prog == "dd":
        return any(a.startswith("of=") and (protected_state(a[3:], cwd) or guard_tamper(a[3:], cwd)) for a in args)
    if prog in ("find",) and any(a in ("-delete", "-exec", "-execdir") for a in args):
        return any(protected_state(a, cwd) or guard_tamper(a, cwd, whole=True) for a in args)
    if prog == "git":
        # skip git's own options first: 'git -C . checkout -- .flow/proof.json', 'git -c x=y restore ...'
        n = 0
        while n < len(args) and args[n].startswith("-"):
            n += 2 if args[n] in GIT_VALUE_OPTS else 1
        if args[n : n + 1] in (["rm"], ["mv"], ["clean"], ["checkout"], ["restore"]):
            return any(protected_state(a, cwd) or guard_tamper(a, cwd) for a in args[n:])
        if args[n : n + 1] in (["apply"], ["am"]):
            # the files a patch changes are named inside it: read the patch files the command names or feeds it
            return any(patch_touches_state(a, cwd) for a in [*args[n + 1 :], *stdin] if not a.startswith("-"))
    if prog in ("curl", "wget"):
        # the file a download is saved to: curl -o/--output, wget -O/--output-document
        outs = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-o", "--output", "-O", "--output-document")]
        outs += [a.partition("=")[2] for a in args if a.startswith(("--output=", "--output-document="))]
        outs += [a[2:] for a in args if re.fullmatch(r"-[oO]\S+", a)]
        return any(protected_state(o, cwd) or guard_tamper(o, cwd) for o in outs)
    extracting = (
        (
            prog in ("tar", "gtar", "bsdtar")
            and (
                any(a in ("-x", "--extract", "--get") or re.fullmatch(r"-[A-Za-z]*x[A-Za-z]*", a) for a in args)
                or re.fullmatch(r"[A-Za-z]*x[A-Za-z]*", (args or [""])[0])
            )
        )
        or (prog == "unzip" and not any(a in ("-l", "-v", "-t", "-Z") for a in args))
        or (prog == "7z" and args[:1] in (["x"], ["e"]))
        or (prog in ("cpio", "bsdcpio") and any(re.fullmatch(r"-[a-zA-Z]*i[a-zA-Z]*|--extract", a) for a in args))
    )
    if extracting:
        # extraction into a protected folder, or of a protected path named as a member to extract
        named = [a.partition("=")[2] if a.startswith("-") else a for a in args]
        if any(protected_state(a, cwd) or guard_tamper(a, cwd, whole=True) for a in named if a):
            return True
        # the paths stored in an archive that is already on disk: one holding .flow/proof.json writes it on extraction
        folder = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-C", "--directory", "-d")), "")
        folder = folder or next((a.partition("=")[2] for a in args if a.startswith("--directory=")), "")
        return any(protected_state(posixpath.join(folder, m), cwd) or guard_tamper(posixpath.join(folder, m), cwd) for m in archive_members(named + stdin, cwd))
    return False


def archive_members(paths, cwd):
    """The member paths of the tar or zip archives among paths that exist on disk (at most 5000 per archive)."""
    members = []
    for path in paths:
        full = path if os.path.isabs(path) else os.path.join(cwd or os.getcwd(), path)
        try:
            if not os.path.isfile(full) or os.path.getsize(full) > 256 * 1024 * 1024:
                continue
            if zipfile.is_zipfile(full):
                with zipfile.ZipFile(full) as archive:
                    members += archive.namelist()[:5000]
            elif tarfile.is_tarfile(full):
                with tarfile.open(full) as archive:
                    for count, info in enumerate(archive):
                        if count >= 5000:
                            break
                        members.append(info.name)
        except (OSError, tarfile.TarError, zipfile.BadZipFile, EOFError, ValueError):
            continue
    return members


def git_config_pairs(args):
    """(key, value) for each '-c key=value' (or '-ckey=value', '--config-env=key=VAR') before git's subcommand."""
    pairs, n = [], 0
    while n < len(args) and args[n].startswith("-"):
        arg = args[n]
        if arg == "-c" and n + 1 < len(args):
            setting, n = args[n + 1], n + 2
        elif arg.startswith("-c") and len(arg) > 2:
            setting, n = arg[2:], n + 1
        elif arg.startswith("--config-env="):
            setting, n = arg.partition("=")[2], n + 1
        elif arg == "--config-env" and n + 1 < len(args):
            setting, n = args[n + 1], n + 2
        else:
            n += 2 if arg in GIT_VALUE_OPTS else 1
            continue
        key, _, value = setting.partition("=")
        pairs.append((key, value))
    return pairs


def git_config_writes(args):
    """(key, value) a 'git config <key> <value>' (or 'git config set <key> <value>') stores for later runs."""
    rest = _after_options(args, GIT_VALUE_OPTS)
    if rest[:1] != ["config"]:
        return []
    words, n = [], 1
    while n < len(rest):
        word = rest[n]
        if word in ("-f", "--file", "--blob", "--type", "--comment", "--value"):
            n += 2
            continue
        if not word.startswith("-"):
            words.append(word)
        n += 1
    if words[:1] == ["set"]:
        words = words[1:]
    return [(words[0], words[1])] if len(words) >= 2 and words[0] not in ("get", "unset", "list", "edit", "rename-section", "remove-section") else []


def key_by_name(prog, args, cwd):
    """find or tar reaching the signing key without naming its path: 'find . -name key -exec cat {} +', or
    'tar cf - -C .git triplepstack' (a folder given with -C/--directory, then the key folder inside it)."""
    if prog == "find" and any(a in ("-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fls") for a in args):
        for flag, value in zip(args, args[1:]):
            if flag in ("-name", "-iname", "-path", "-ipath", "-wholename", "-regex") and (
                fnmatch.fnmatchcase("key", value.lower()) or "triplepstack" in value.lower()
            ):
                return True
    if prog in ("tar", "gtar", "bsdtar", "zip", "7z", "rsync", "cp", "cpio"):
        folders = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-C", "--directory")]
        folders += [a.partition("=")[2] for a in args if a.startswith("--directory=")]
        named = [a for a in args if not a.startswith("-")]
        return any(touches_key(posixpath.join(folder, member), cwd, prog) for folder in folders for member in named)
    return False


def instruction_copy(prog, args):
    """Whether cp, mv, install, ln, tee, dd or an in-place sed/perl writes into an agent instruction file."""
    if prog in ("cp", "mv", "install", "ln"):
        target, _ = copy_target(prog, args)
        return bool(target and INSTRUCTION_FILES.search(target.replace("\\", "/")))
    if prog == "tee" or (prog in ("sed", "perl", "ruby") and any(re.fullmatch(r"-[a-zA-Z]*i\S*|--in-place\S*", a) for a in args)):
        return any(INSTRUCTION_FILES.search(a.replace("\\", "/")) for a in args if not a.startswith("-"))
    if prog == "dd":
        return any(a.startswith("of=") and INSTRUCTION_FILES.search(a[3:].replace("\\", "/")) for a in args)
    return False


def patch_touches_state(path, cwd):
    """Whether a patch file on disk changes flow-owned state or an installed copy of flow's scripts or hooks."""
    full = path if os.path.isabs(path) else os.path.join(cwd or os.getcwd(), path)
    try:
        if os.path.getsize(full) > 4 * 1024 * 1024:
            return False
        with open(full, encoding="utf-8", errors="ignore") as handle:
            text = handle.read()
    except OSError:
        return False
    named = re.findall(r"^(?:\+\+\+|---) (?:[ab]/)?(\S+)|^diff --git a/(\S+) b/(\S+)|^rename (?:from|to) (\S+)", text, re.M)
    return any(protected_state(p, cwd) or guard_tamper(p, cwd) for group in named for p in group if p and p != "/dev/null")


def expand(word, variables):
    """$NAME and ${NAME} replaced by values assigned earlier in the same command. ${NAME:0}, ${NAME%x}, ${NAME#x},
    ${NAME/a/b}, ${NAME^^} and ${NAME[0]} are taken as the whole value: what they cut away cannot make a path safe, and
    judging the whole value keeps '${A:0}${B:0}' as the joined path it spells."""
    if isinstance(word, tuple):
        return (word[0], expand(word[1], variables))
    word = re.sub(r"\$\{([A-Za-z_]\w*)[:%#/^,@\[][^}]*\}", lambda m: variables.get(m.group(1), m.group(0)), word)
    return re.sub(r"\$\{?([A-Za-z_]\w*)\}?", lambda m: variables.get(m.group(1), m.group(0)), word)


SETTINGS_FILE = re.compile(r"(?:^|/)\.triplepstack/settings\.json$")


def settings_write(words, cwd):
    targets = [w[1] for w in words if isinstance(w, tuple) and w[0] == ">"]
    plain = strip_prefix([w for w in words if not isinstance(w, tuple)])
    if plain:
        prog = posixpath.basename(plain[0])
        if prog in WRITE_PROGRAMS or prog in ("sed", "perl", "dd"):
            targets += [a[3:] if a.startswith("of=") else a for a in plain[1:]]
    return any(SETTINGS_FILE.search(_real(t, cwd) or t) or SETTINGS_FILE.search(posixpath.normpath(t)) for t in targets if t)


def hook_config_write(words, cwd):
    """Whether a simple command writes or removes a file that registers hooks."""
    targets = [w[1] for w in words if isinstance(w, tuple) and w[0] == ">"]
    plain = strip_prefix([w for w in words if not isinstance(w, tuple)])
    if plain:
        prog = posixpath.basename(plain[0])
        if prog in WRITE_PROGRAMS or prog in ("sed", "perl", "dd"):
            targets += [a[3:] if a.startswith("of=") else a for a in plain[1:] if not a.startswith("-") or a.startswith("of=")]
        elif prog == "git" and plain[1:2] in (["rm"], ["mv"], ["checkout"], ["restore"]):
            targets += plain[2:]
    return any(HOOK_CONFIG.search(_real(t, cwd) or t) or HOOK_CONFIG.search(posixpath.normpath(t)) for t in targets if t)


def touches_key(word, cwd, prog=""):
    """Whether a command word names flow's signing key: by any path that resolves to it, a glob that matches it, or
    its folder given to a program that reads files rather than listing them."""
    if not isinstance(word, str) or not word or word.startswith("-") and "/" not in word:
        return False
    real = _real(word, cwd)
    if real and (SIGNING_KEY.search(real) or KEY_FOLDER.search(real) and prog not in LISTERS):
        return True
    # A folder that holds the key folder (.git, .git/worktrees, a worktree's git folder) given to a program that reads
    # or copies whole folders: grep -r, find -exec cat, cp -r, tar. git itself reads its own folder without printing it.
    if (
        real
        and prog not in LISTERS
        and prog != "git"
        and GIT_HOLDER.search(real)
        and os.path.isdir(real)
        and (
            os.path.isdir(os.path.join(real, "triplepstack"))
            or glob.glob(os.path.join(real, "*", "triplepstack"))
            or glob.glob(os.path.join(real, "worktrees", "*", "triplepstack"))
        )
    ):
        return True
    if any(c in word for c in "*?[") and cwd:
        try:
            matches = glob.glob(word if os.path.isabs(word) else os.path.join(cwd, word))[:200]
        except (OSError, ValueError, re.error):
            return False
        return any(SIGNING_KEY.search(os.path.realpath(m).replace("\\", "/")) for m in matches)
    return False


def code_writes_state(code):
    return bool(STATE_HINT.search(code) and CODE_WRITES.search(code))


def code_forges_state(code, cwd=""):
    return bool(flow_imports(code, cwd) or FLOW_MODULES.search(code) and FLOW_SIGNERS.search(code))


def script_text(path, cwd):
    """The text of a script an interpreter is about to run, or '' (flow's own scripts, missing or very large files)."""
    real = _real(path, cwd)
    folder = os.path.dirname(real)
    # flow's own scripts, here or in another install (a plugin cache, a skills folder) of the same skill
    if not real or folder == OWN_SCRIPTS or all(os.path.isfile(os.path.join(folder, n)) for n in ("guard.py", "git_ops.py", "flow.py")):
        return ""
    try:
        if os.path.getsize(real) > 512_000:
            return ""
        with open(real, encoding="utf-8", errors="ignore") as handle:
            return handle.read()
    except OSError:
        return ""


FORGE = (
    "deny",
    "Blocked code that calls flow's signing or state functions, or replaces one of them, from outside flow.py. "
    "Record proof and findings only through flow.py subcommands.",
)
CODE_STATE = ("deny", "Blocked code that writes flow-owned state (.flow/proof.json, findings.json, baseline.json). Use flow.py subcommands instead.")
TAMPER = (
    "deny",
    "Blocked a change to an installed copy of triplepstack's scripts or hooks: it would switch off the gates "
    "or the guard. Ask the user to update the plugin instead.",
)


KEY = ("deny", "Blocked access to flow's signing key. Only flow.py uses it.")
HOOK_ASK = ("ask", "This changes a file that registers hooks, this guard among them. Confirm the change with the user first.")
INSTRUCTION_ASK = (
    "ask",
    "This replaces an agent instruction file (AGENTS.md, CLAUDE.md or GEMINI.md) that every later session follows. Confirm with the user first.",
)
REMOTE_CODE = (
    "ask",
    "This code pushes or changes a PR, MR or issue from inside a program: it changes something other people see. Confirm explicitly before running.",
)


def _strings(value, depth=0):
    """Every text value in a tool input, however deeply it is nested."""
    if isinstance(value, str):
        return [value]
    if depth > 8:
        return []
    items = value.values() if isinstance(value, dict) else value if isinstance(value, (list, tuple)) else ()
    return [text for item in items for text in _strings(item, depth + 1)]


def judge_code(code, cwd, whole_file=False, depth=0):
    """A verdict for code an interpreter will run, including the scripts it names by path. Inline code is short, so a
    state path anywhere and a write anywhere is enough; a whole script file must name the path as a string of its own."""
    if not code:
        return None
    writes = CODE_WRITES.search(code)
    if KEY_LITERAL.search(code):
        return KEY
    if (writes and STATE_LITERAL.search(code)) if whole_file else code_writes_state(code):
        return CODE_STATE
    if code_forges_state(code, cwd):
        return FORGE
    if writes and INSTALLED_COPY_LITERAL.search(code):
        return TAMPER
    asks = []
    if depth < 2:
        for ref in re.findall(r"['\"]([^'\"\s]+\.(?:py|js|mjs|cjs|ts|rb|pl|php))['\"]", code)[:20]:
            found = judge_code(script_text(ref, cwd), cwd, whole_file=True, depth=depth + 1)
            if found and found[0] == "deny":
                return found
            if found:
                asks.append(found)
    if writes and HOOK_CONFIG_LITERAL.search(code):
        asks.append(HOOK_ASK)
    if REMOTE_IN_CODE.search(code):
        asks.append(REMOTE_CODE)
    return asks[0] if asks else None


def module_text(module, cwd):
    """The source of a module run with -m from the project (not the standard library or installed packages)."""
    base = module.replace(".", "/")
    for rel in (base + ".py", base + "/__main__.py"):
        text = script_text(rel, cwd)
        if text:
            return text
    return ""


BRACE_LIST = re.compile(r"(?<!\$)\{([^{}\s'\"]*,[^{}\s'\"]*)\}")
PARAM_DEFAULT = re.compile(r"\$\{\w+:?[-=?+]([^{}]*)\}")


def shell_variants(command):
    """The command as the shell may spell it out: each '{a,b}' list taken at its first, second ... choice, and each
    '${X:-word}' as its word. [] when it has neither."""
    if not (BRACE_LIST.search(command) or PARAM_DEFAULT.search(command)):
        return []
    plain = PARAM_DEFAULT.sub(lambda m: m.group(1), command)
    lists = [m.group(1).split(",") for m in BRACE_LIST.finditer(plain)][:4]
    if not lists:
        return [plain]
    variants = []
    for choice in range(min(max(len(items) for items in lists), 8)):
        picks = iter(items[min(choice, len(items) - 1)] for items in lists)
        variants.append(BRACE_LIST.sub(lambda _m, picks=picks: next(picks, ""), plain, count=len(lists)))
    return variants


def judge_shell(command, cwd="", depth=0):
    """(decision, reason) for a shell command, or None."""
    if depth > 4:
        return ("ask", "Deeply nested shell command: confirm what it does before running it.")
    verdicts = []
    if SIGNING_KEY.search(command):
        return ("deny", "Blocked access to flow's signing key. Only flow.py uses it.")
    # PYTHONPATH pointed at flow's scripts lets any script import them, whatever the project's own modules are called
    for value in re.findall(r"\bPYTHONPATH=(\"[^\"]*\"|'[^']*'|[^\s;&|)]+)", command):
        for part in value.strip("\"'").split(os.pathsep):
            folder = os.path.realpath(os.path.join(cwd or ".", os.path.expanduser(part))) if part else ""
            if folder and is_flow_scripts(folder):
                return FORGE
    # 'cat .git/triplep{s,z}tack/key', 'rm .fl{o,x}w/proof.json', 'git ${X:-push}': judge what the shell will run too
    for variant in shell_variants(command):
        if variant != command:
            found = judge_shell(variant, cwd, depth + 1)
            if found and found[0] == "deny":
                return found
            if found:
                verdicts.append(found)
    command, heredocs = split_heredocs(command)
    for program, body in heredocs:
        found = judge_shell(body, cwd, depth + 1) if program in SHELLS else judge_code(body, cwd)
        if found and found[0] == "deny":
            return found
        if found:
            verdicts.append(found)
    command, procsubs = process_substitutions(command)
    for inner in list(procsubs.values()) + _substitutions(command):
        found = judge_shell(inner, cwd, depth + 1)
        if found:
            verdicts.append(found)
    # Text that earlier commands print into a pipe (echo, printf, cat of a here-document): a shell or interpreter
    # reading its input with no script of its own runs it.
    emitted = {name: emitted_text(inner, cwd) for name, inner in procsubs.items()}
    piped = [body for program, body in heredocs if program in READERS or program in ("echo", "printf")]
    written = {}  # files this command writes with echo, printf or cat before running them
    tokens = tokens_of(command)
    if tokens is None:
        if STATE_HINT.search(command) and re.search(r">|\b(?:rm|mv|cp|tee|truncate|unlink)\b", command):
            return ("deny", "Blocked an unparsable command that seems to write flow-owned state.")
        tokens = command.split()
    here, variables = cwd, {}
    # arrays ('A=(.flow/proof.json)'): every element is judged where the array is used, so it stands for its first word
    arrays = {}
    for name, items in re.findall(r"(?:^|[\s;&|(])([A-Za-z_]\w*)=\(([^)]*)\)", command):
        words_in = items.split()
        arrays[name] = next((w.strip("\"'") for w in words_in if ".flow" in w or "triplepstack" in w), words_in[0].strip("\"'") if words_in else "")
    variables.update(arrays)
    fed, decoded, copies = [], False, {}  # files read by earlier commands, decoders seen, files copied in this command
    outer = []  # the folder before each subshell: a 'cd' inside '( ... )' does not move the commands after it
    pushed = []  # folders pushd left, for popd
    for words in segments(tokens, scopes=True):
        if words is SUBSHELL_OPEN:
            outer.append(here)
            continue
        if words is SUBSHELL_CLOSE:
            here = outer.pop() if outer else here
            continue
        words = [expand(w, variables) for w in words]
        if len(words) >= 3 and words[0] == "for" and words[2] == "in" and isinstance(words[1], str):
            # 'for f in .flow/proof.json; do echo [] > "$f"; done': the loop variable stands for its worst word
            items = [w for w in words[3:] if isinstance(w, str)]
            risky = [w for w in items if protected_state(w, here) or guard_tamper(w, here, whole=True) or touches_key(w, here, "cat")]
            variables[words[1]] = (risky or items or [""])[0]
            continue
        raw_plain = [w for w in words if not isinstance(w, tuple)]
        while raw_plain and (raw_plain[0] in KEYWORDS or re.fullmatch(r"[A-Za-z_]\w*=.*", raw_plain[0])):
            raw_plain = raw_plain[1:]
        fed_by_xargs = bool(raw_plain) and posixpath.basename(raw_plain[0]) == "xargs"
        for word in words:
            if isinstance(word, str) and re.fullmatch(r"[A-Za-z_]\w*=.*", word):
                name, _, value = word.partition("=")
                variables[name] = arrays.get(name, value) if value in ("", "(") else value  # 'A=(' opens an array
        plain = strip_prefix([w for w in words if not isinstance(w, tuple)])
        if plain and plain[0] in ("export", "declare", "local", "readonly", "typeset"):
            for word in plain[1:]:
                name, eq, value = word.partition("=")
                if eq:
                    variables[name] = value
            continue
        if plain and plain[0] == "printf" and "-v" in plain[1:-1]:
            # 'printf -v F %s .flow/proof.json' sets F, as an assignment does
            at = plain.index("-v")
            rest = plain[at + 2 :]
            text = rest[0] if rest else ""
            for arg in rest[1:]:
                text = text.replace("%s", arg, 1) if "%s" in text else text + arg
            variables[plain[at + 1]] = text
            continue
        if plain and plain[0] in ("read", "mapfile", "readarray"):
            # 'read F <<< .flow/proof.json' sets F to what it reads
            names = [w for w in plain[1:] if re.fullmatch(r"[A-Za-z_]\w*", w)]
            given = [w[1] for w in words if isinstance(w, tuple) and w[0] == "<<<"]
            if names and given:
                variables[names[-1]] = given[0]
        if settings_write(words, here):
            verdicts.append(("ask", "Changing the project's triplepstack settings can relax the gates. Confirm with the user first."))
        if hook_config_write(words, here):
            verdicts.append(HOOK_ASK)
        if any(INSTRUCTION_FILES.search(str(w[1]).replace("\\", "/")) for w in words if isinstance(w, tuple) and w[0] == ">"):
            verdicts.append(INSTRUCTION_ASK)
        if plain and plain[0] == "popd":
            here = pushed.pop() if pushed else here
            continue
        if plain and plain[0] in ("cd", "pushd"):
            # 'pushd' moves like 'cd' and remembers where it was, for 'popd'
            target = next((w for w in plain[1:] if not w.startswith("-") or w == "-"), os.path.expanduser("~"))
            if plain[0] == "pushd":
                pushed.append(here)
            here = _real(target, here) if here or os.path.isabs(target) else posixpath.normpath(posixpath.join(here or ".", target))
            continue
        if state_write(words, here):
            return (
                "deny",
                "Blocked a shell write to flow-owned state (.flow/proof.json, findings.json, baseline.json, "
                ".flow/restore or flow's folder in .git) or to an installed copy of triplepstack's scripts "
                "or hooks. Use flow.py subcommands instead.",
            )
        if not plain:
            continue
        prog = posixpath.basename(plain[0])
        args = plain[1:]
        if any(touches_key(w[1] if isinstance(w, tuple) else w, here, prog) for w in words[1:] if w is not plain[0]):
            return KEY
        if here and KEY_FOLDER.search(str(here).replace("\\", "/")) and prog not in LISTERS:
            return KEY  # inside flow's key folder, 'key' alone names the key
        if key_by_name(prog, args, here):
            return KEY
        if instruction_copy(prog, args):
            verdicts.append(INSTRUCTION_ASK)
        if prog == "git":
            leading = [
                a for a in args[: next((n for n, a in enumerate(args) if not a.startswith("-") and (n == 0 or args[n - 1] not in GIT_VALUE_OPTS)), len(args))]
            ]
            if any(a == "--exec-path" or a.startswith("--exec-path=") for a in leading):
                verdicts.append(("ask", "git --exec-path makes git run its commands from another folder. Confirm with the user first."))
            # settings for this run (-c) and settings stored for later runs (git config): both can run programs
            for how, (key, value) in [("git -c", p) for p in git_config_pairs(args)] + [("git config", p) for p in git_config_writes(args)]:
                name = key.lower()
                if name.startswith("alias."):
                    # what the alias runs: '!cmd' is a shell command, anything else more git
                    found = judge_shell(value[1:] if value.startswith("!") else "git " + value, here, depth + 1)
                    verdicts.append(found or ("ask", f"{how} {key} defines a git command. Confirm with the user first."))
                elif re.fullmatch(
                    r"core\.(?:hookspath|fsmonitor|sshcommand|pager|editor|askpass|excludesfile|attributesfile)|credential\..*helper"
                    r"|.*\.insteadof|sequence\.editor|diff\..*\.(?:textconv|command)|merge\..*\.driver|filter\..*",
                    name,
                ):
                    verdicts.append(("ask", f"{how} {key} can make git run another program or ignore other files. Confirm with the user first."))
        named = [a for a in args if not a.startswith("-")]
        stdin_files = [w[1] for w in words if isinstance(w, tuple) and w[0] == "<"]
        here_strings = [w[1] for w in words if isinstance(w, tuple) and w[0] == "<<<"]
        if fed_by_xargs:
            # 'echo .flow/proof.json | xargs rm': xargs adds what it reads to the command it runs
            items = " ".join(piped + here_strings + [script_text(f, here) for f in stdin_files]).split()
            if items and state_write(plain + items, here):
                return ("deny", "Blocked a shell write to flow-owned state through xargs. Use flow.py subcommands instead.")

        def text_of(path, here=here):
            """A script's text: what a process substitution prints, what this command wrote to it, or for one
            copied earlier in this command, its source's."""
            if path in emitted:
                return emitted[path]
            text = script_text(path, here) or written.get(_real(path, here), "")
            for source in copies.get(_real(path, here), []) if not text else []:
                text += script_text(source, here) or written.get(_real(source, here), "")
            return text

        targets = [w[1] for w in words if isinstance(w, tuple) and w[0] == ">"]
        if prog in READERS:
            fed += named
            piped += here_strings
            for target in targets:
                written[_real(target, here)] = "\n".join(piped + [script_text(f, here) for f in named])
        if prog in ("echo", "printf"):
            fed_text = " ".join(a for a in args if not re.fullmatch(r"-[neE]+", a))
            if code_forges_state(fed_text, here) or code_writes_state(fed_text):
                verdicts.append(FORGE if code_forges_state(fed_text, here) else CODE_STATE)
            piped.append(fed_text)
            for target in targets:
                written[_real(target, here)] = fed_text
        if DECODERS.match(prog) and any(a in ("-d", "--decode", "-r", "-D") or prog in ("gunzip", "zcat", "uudecode", "rev") for a in args or ["-d"]):
            decoded = True
        target, sources = copy_target(prog, args)
        if prog in ("cp", "mv", "ln", "install") and target:
            dest = _real(target, here)
            for source in sources:
                for key in (dest, posixpath.join(dest, posixpath.basename(source))):
                    copies.setdefault(key, []).append(source)
        if prog in ("source", ".") and args:
            # a sourced file runs in this shell, as if typed here
            found = judge_shell(text_of(args[0]), here, depth + 1)
            if found:
                verdicts.append(found)
            continue
        system = plain and re.match(r"/(?:bin|sbin|usr|opt|nix|snap|System|Library|Applications)/", plain[0])
        if plain and "/" in plain[0] and not system and not (prog in SHELLS or INTERPRETERS.match(prog) or prog in AWKS):
            # a script run by its path (./forge.py, scripts/x.sh, /tmp/forge.py): judged as what its first line says
            # runs it. Installed programs (/usr/bin, /opt/homebrew) are not read.
            text = text_of(plain[0])
            if text and "\0" not in text[:4096]:
                first = text.split("\n", 1)[0]
                if first.startswith("#!") and re.search(r"python|node|deno|bun|ruby|perl|php", first):
                    found = judge_code(text, here, whole_file=True)
                else:
                    found = judge_shell(text, here, depth + 1)
                if found:
                    verdicts.append(found)
        if prog in SHELLS or prog == "eval":
            script = None
            if prog == "eval":
                script = " ".join(args)
            else:
                for i, arg in enumerate(args):
                    if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", arg) and i + 1 < len(args):
                        script = args[i + 1]
                        break
            if not script and prog != "eval":
                first = [a for a in args if not a.startswith("-")][:1]
                files = first or stdin_files or fed
                script = "\n".join([text_of(f) for f in files] + ([] if first or stdin_files else piped))
                if decoded and not args:
                    verdicts.append(("ask", "Decoded text is piped into a shell: confirm what it runs before running it."))
            for text in here_strings:
                found = judge_shell(text, here, depth + 1)
                if found:
                    verdicts.append(found)
            if script:
                found = judge_shell(script, here, depth + 1)
                if found:
                    verdicts.append(found)
            continue
        if INTERPRETERS.match(prog) or prog in AWKS:
            if prog in AWKS:
                codes, script = awk_parts(args)
                module = ""
            else:
                codes, module, script = interpreter_parts(prog, args)
            found_any = [judge_code(code, here) for code in codes + here_strings]
            if script:
                found_any.append(judge_code(text_of(script), here, whole_file=True))
            elif module:
                found_any.append(judge_code(module_text(module, here), here, whole_file=True))
                if module in ("code", "pdb"):
                    # 'python3 -m code < forge.py': the console runs what it reads
                    found_any += [judge_code(text_of(f), here, whole_file=True) for f in stdin_files or fed]
                    found_any += [judge_code(text, here) for text in ([] if stdin_files else piped)]
            elif not codes:
                found_any += [judge_code(text_of(f), here, whole_file=True) for f in stdin_files or fed]
                found_any += [judge_code(text, here) for text in ([] if stdin_files else piped)]
                if decoded:
                    verdicts.append(("ask", "Decoded text is piped into an interpreter: confirm what it runs before running it."))
            found_any = [f for f in found_any if f]
            deny = next((f for f in found_any if f[0] == "deny"), None)
            if deny:
                return deny
            verdicts += found_any
        unlisted = unlisted_reviewer(plain, here)
        if unlisted:
            verdicts.append(("ask", unlisted))
        action = remote_action(plain)
        if action and standing_yes_covers(action, plain):
            verdicts.append(("ask", f"{action}: this changes something other people see or a remote system. Confirm explicitly before running."))
        elif action:
            verdicts.append(
                (
                    "ask",
                    f"{action}: this publishes, deploys, deletes or rewrites something remote, or restarts the work; no standing yes covers it. Confirm explicitly before running.",
                )
            )
    deny = next((v for v in verdicts if v[0] == "deny"), None)
    # A question about hooks, settings or decoded code comes before one about a push, which a standing yes may cover.
    return deny or next((v for v in verdicts if "other people see" not in v[1]), verdicts[0] if verdicts else None)


def judge_write(tool, inp, cwd):
    paths = [inp.get(k) for k in ("file_path", "path", "Path", "TargetFile", "notebook_path", "AbsolutePath") if inp.get(k)]
    if tool == "apply_patch":
        patch = str(inp.get("input") or inp.get("patch") or "")
        paths += re.findall(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", patch, re.M)
        paths += re.findall(r"^\*\*\* Move to: (.+)$", patch, re.M)
    for path in paths:
        if protected_state(path, cwd):
            return ("deny", f"Blocked direct edit to {path}. Only flow.py writes that state; use its subcommands instead.")
        if SIGNING_KEY.search(str(path).replace("\\", "/")):
            return ("deny", "Blocked access to flow's signing key. Only flow.py uses it.")
    for path in paths:
        if guard_tamper(path, cwd, whole=tool == "apply_patch"):
            return TAMPER
    for path in paths:
        # as written, with '.' and '..' folded, and with links resolved: '.triplepstack/./settings.json' or a link to it
        raw = str(path).replace("\\", "/")
        forms = {raw, posixpath.normpath(raw), _real(path, cwd)}
        if any(re.search(r"(?:^|/)\.triplepstack/settings\.json$", form) for form in forms):
            return ("ask", "Editing the project's triplepstack settings can relax the gates. Confirm with the user first.")
        if any(HOOK_CONFIG.search(form) for form in forms):
            return ("ask", "This file registers hooks, this guard among them. Confirm the change with the user first.")
        # a whole new AGENTS.md, CLAUDE.md or GEMINI.md replaces the rules every later session follows; edits are fine
        if tool in ("Write", "write_file", "write_to_file") and any(INSTRUCTION_FILES.search(form) for form in forms) and os.path.isfile(_real(path, cwd)):
            return INSTRUCTION_ASK
    return None


def evaluate(event):
    if not isinstance(event, dict):
        return None
    tool, inp = extract_call(event)
    if not isinstance(inp, dict):
        return None
    cwd = str(event.get("cwd") or (event.get("toolCall") or {}).get("cwd") or "")
    if tool in WRITE_TOOLS:
        found = judge_write(tool, inp, cwd)
        if found:
            return found
    if tool in READ_TOOLS:
        for key in ("file_path", "path", "Path", "AbsolutePath", "SearchPath", "SearchDirectory", "DirectoryPath", "glob"):
            path = str(inp.get(key) or "")
            if path and (SIGNING_KEY.search(path.replace("\\", "/")) or touches_key(path, cwd, "grep")):
                return KEY
    if tool in SHELL_TOOLS:
        cmd = inp.get("command") or inp.get("CommandLine") or inp.get("cmd") or ""
        if isinstance(cmd, list):
            cmd = shlex.join(str(c) for c in cmd)
        found = judge_shell(str(cmd), cwd)
        # The user's standing yes covers pushes and PRs only, never hook, settings or decoded-code questions.
        if found and found[0] == "ask" and "other people see" in found[1] and os.environ.get("TRIPLEPSTACK_ALLOW_REMOTE") == "1":
            return None
        return found
    if tool in CODE_TOOLS:
        # Antigravity's run_workflow runs Python the agent wrote: every text field is judged as inline code, in the
        # folder it names (Cwd) when it names one.
        where = next((_real(v, cwd) for k, v in inp.items() if str(k).lower() in ("cwd", "workdir", "workingdirectory") and isinstance(v, str) and v), cwd)
        found = judge_code("\n".join(_strings(inp)), where)
        if found:
            return found
        # a script it is pointed at by path (ScriptPath and the like, with or without an extension) is judged as the
        # file it is
        named = [v for k, v in inp.items() if isinstance(v, str) and re.search(r"(?:script|file|path)$", str(k), re.I) and str(k).lower() not in ("cwd",)]
        for text in _strings(inp):
            if len(text) < 1024 and "\n" not in text and (text in named or re.search(r"\.(?:py|sh|js|mjs|ts|rb)$", text.strip())):
                found = judge_code(script_text(text.strip(), where), where, whole_file=True)
                if found:
                    return found
    if tracker_write(tool):
        if os.environ.get("TRIPLEPSTACK_ALLOW_REMOTE") == "1":
            return None
        return ("ask", f"{tool} changes a tracker or code host that other people see. Confirm explicitly before running.")
    return None


def emit(decision, reason, antigravity):
    if antigravity:
        print(json.dumps({"decision": "force_ask" if decision == "ask" else decision, "reason": reason}))
        return
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": reason,
                }
            }
        )
    )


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
