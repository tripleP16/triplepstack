"""Script-verified proof: locked check commands, fail-to-pass repro, and diff-scoped mutation testing.

The agent chooses what to change. The script decides what counts as proof:
- check commands are fixed at `flow start` and kept in .flow/baseline.json, which the guard hook protects;
- `flow repro` runs the repro itself, on the code with the change's source edits taken out and on the current code;
- `flow mutate` breaks the changed lines itself and runs the locked test command against each break.
Every edit of the working tree is journaled in .flow/restore/ first, so an interrupted run is undone on the next call.
"""

import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from git_ops import (
    NOISE_FILE,
    TEST_FILE,
    base_commit,
    die,
    git,
    load,
    private_dir,
    replace_text,
    repo_root,
    settings,
    signing_on,
    snapshot_tree,
    state_dir,
)
from stack import mask_comments

SHELL_META = re.compile(r"[|&;><$`*?()\n]")
CHECK_KINDS = ("test", "lint", "types", "build", "e2e")

# Output that shows a test runner really ran tests and they passed. A project can replace it with the 'test_evidence' setting.
TEST_EVIDENCE = re.compile(
    r"\b[1-9]\d* passed\b"  # pytest, vitest, jest, deno, nextest
    r"|^Ran [1-9]\d* tests? in\b"  # unittest
    r"|^ok\s+\S+\s+[\d.]+s\b|^ok\s+\S+\s+\(cached\)"  # go test
    r"|^--- PASS: "  # go test -v
    r"|\b[1-9]\d* passing\b"  # mocha
    r"|^(?:#|ℹ) pass [1-9]\d*"  # node --test
    r"|^\s*[1-9]\d* pass\b"  # bun test
    r"|test result: ok\. [1-9]\d* passed"  # cargo test
    r"|All tests passed!"  # dart / flutter test
    r"|^OK \([1-9]\d* tests?"  # phpunit
    r"|Tests run: [1-9]\d*, Failures: 0, Errors: 0"  # maven surefire
    r"|\b[1-9]\d* examples?, 0 failures"  # rspec
    r"|\b[1-9]\d* tests?, 0 failures"  # exunit
    r"|Executed [1-9]\d* tests?, with 0 failures"  # swift / xctest
    r"|Passed!\s+-\s+Failed:\s+0, Passed:\s+[1-9]"  # dotnet test
    r"|\b[1-9]\d* tests? completed\b",  # gradle summary
    re.M,
)

# Output of a run that failed before any test could pass or fail: nothing collected, or the code did not load or build.
# Such a failure proves nothing about the bug or the break, so it never counts as a repro or a caught mutation.
SETUP_ERROR = re.compile(
    r"\bno tests ran\b|\bcollected 0 items\b|^_* ?ERROR collecting\b|^Interrupted: \d+ errors? during collection"
    r"|^ERROR: (?:file or directory )?not found:|^INTERNALERROR>|^pytest: error: |^Ran 0 tests?\b|^NO TESTS RAN\b"
    r"|Failed to import test module:|^No tests found\b|^No test files found\b|\bTest suite failed to run\b"
    r"|\[(?:setup|build) failed\]$|^(?:SyntaxError|IndentationError|TabError): |\berror TS\d+:"
    r"|^\s*(?:Error: )?Cannot find module ['\"]|^Error: Failed to (?:resolve import|load url)\b|^error: could not compile\b"
    r"|^\S+: No module named [\w.]+$|^ImportError: |^ModuleNotFoundError: ",
    re.M,
)


def setup_failure(code, output):
    """Whether a failed run failed before it could test anything."""
    return code not in (0, 124, 127) and bool(SETUP_ERROR.search(output))


# A test runner reporting failures. Exit 0 with this in the output means something swallowed the failure.
TEST_FAILURE = re.compile(
    r"^FAILED \((?:failures|errors)=\d+|\b[1-9]\d* (?:failed|errors?)\b(?=.*\b(?:passed|in [\d.]+s)\b)|^=+ [1-9]\d* failed\b"
    r"|^--- FAIL: |^FAIL\s+\S+|\b[1-9]\d* failing\b|^Tests:\s+[1-9]\d* failed|^(?:#|ℹ) fail [1-9]\d*"
    r"|^test result: FAILED\.|^Tests run: \d+, Failures: [1-9]|^Failed!\s+-\s+Failed:\s+[1-9]",
    re.M,
)
# Shell syntax that lets a locked command end in success after a failure: a list (;), an or (||), a background job (&),
# or a second line. Pipes are fine: flow runs commands with pipefail.
MASKING_SHELL = re.compile(r";|\|\||(?<![&>|])&(?![&>])|\n")


def shows_failures(output):
    return bool(TEST_FAILURE.search(output or ""))


def shows_tests(output, cfg):
    custom = (cfg or {}).get("test_evidence") or ""
    pattern = re.compile(custom, re.M) if custom else TEST_EVIDENCE
    return bool(pattern.search(output or ""))


NOOP_CMD = re.compile(
    r"^\s*(?:(?:(?:/usr)?/bin/)?true\b.*|:|exit\s+0\b.*|echo\b.*|printf\b.*)\s*$"
    r"|\|\|\s*(?:(?:(?:/usr)?/bin/)?true\b|:|exit\s+0\b|echo\b|printf\b)"
    r"|;\s*(?:(?:(?:/usr)?/bin/)?true\b|:|exit\s+0\b)\s*$"
    r"|^\s*python3?(?:\.\d+)?\s+(?:-\S+\s+)*-c\s+['\"]\s*(?:pass|\.\.\.|(?:sys\.)?exit\s*\(\s*0?\s*\))?\s*['\"]\s*$"
    r"|^\s*node\s+(?:-\S+\s+)*-e\s+['\"]\s*(?:process\.exit\s*\(\s*0?\s*\))?\s*;?\s*['\"]\s*$"
    r"|^\s*(?:ba|z|da)?sh\s+(?:-\S+\s+)*-c\s+['\"]\s*(?:(?:(?:/usr)?/bin/)?true|:|exit\s+0)\s*['\"]\s*$"
)
_WRAPPER_PREFIX = re.compile(r"^(?:[A-Za-z_]\w*=(?:'[^']*'|\"[^\"]*\"|\S+)\s+|(?:(?:/usr)?/bin/)?(?:env|command)\s+)+")
_TRIVIAL_PYTHON = re.compile(r"^\s*(?:pass|0|None|True|\.\.\.|(?:sys\.)?exit\s*\(\s*0?\s*\))?\s*$")


def is_noop_cmd(command):
    """Whether a recorded check command is a no-op stub (including chained or wrapped stubs)."""
    text = str(command or "").strip()
    if not text:
        return True
    stripped = _WRAPPER_PREFIX.sub("", text).strip()
    if NOOP_CMD.search(stripped):
        return True
    try:
        tokens = shlex.split(stripped)
    except ValueError:
        return False
    while tokens and (re.fullmatch(r"[A-Za-z_]\w*=.*", tokens[0]) or tokens[0] in ("env", "/usr/bin/env", "command")):
        tokens.pop(0)
    if not tokens:
        return True
    prog = tokens[0].rsplit("/", 1)[-1]
    if prog in ("sh", "bash", "zsh", "dash") and len(tokens) >= 3 and tokens[1] in ("-c", "-lc"):
        return is_noop_cmd(tokens[2])
    if prog in ("python", "python3") or re.fullmatch(r"python3\.\d+", prog):
        idx = 1
        while idx < len(tokens) and tokens[idx].startswith("-") and tokens[idx] != "-c":
            idx += 1
        if idx + 1 < len(tokens) and tokens[idx] == "-c":
            return bool(_TRIVIAL_PYTHON.fullmatch(tokens[idx + 1]))
    return False


# --- commands -------------------------------------------------------------------------------------------------------

TRIVIAL_PROGRAMS = {
    "ls",
    "cat",
    "echo",
    "printf",
    "pwd",
    "true",
    "false",
    "date",
    "head",
    "tail",
    "wc",
    "stat",
    "test",
    "[",
    "which",
    "whoami",
    "env",
    "printenv",
    "sleep",
    "touch",
    "file",
    "du",
    "df",
    "uname",
    "hostname",
    # text tools: they print or match text, they never run the code under test
    "grep",
    "egrep",
    "fgrep",
    "rg",
    "sed",
    "cut",
    "tr",
    "sort",
    "uniq",
    "tee",
    "yes",
    "seq",
    "find",
    "basename",
    "dirname",
    "readlink",
    "realpath",
    "expr",
    "diff",
    "cmp",
    "md5sum",
    "shasum",
    "sha256sum",
}
# Programs that take their code on the command line: (flags that take the code, short flags that can sit before them).
INLINE_CODE = {
    "python": (("-c",), "bBdEhiIOqsSuvVx"),
    "node": (("-e", "-p", "--eval", "--print"), ""),
    "ruby": (("-e",), "wWdvn"),
    "perl": (("-e", "-E"), "wWlnaps"),
    "php": (("-r",), ""),
    "deno": (("eval",), ""),
    "bun": (("-e", "--eval", "-p", "--print"), ""),
}
# Options that take the next word as their value, so that word is not yet the program's own argument.
VALUE_FLAGS = {
    "python": ("-W", "-X"),
    "node": ("-r", "--require", "--import", "--loader", "-C", "--conditions"),
    "ruby": ("-I", "-r", "-C", "-E"),
    "perl": ("-I", "-M", "-m"),
    "php": ("-d", "-c", "-n"),
    "deno": (),
    "bun": (),
}
AWK = {"awk", "gawk", "mawk", "nawk", "busybox"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
# Variables that load code into every process started: an agent could set one to make any test run pass.
INJECTING_ENV = (
    "PYTHONSTARTUP",
    "PYTHONINSPECT",
    "PYTHONPATH",
    "PYTHONHOME",
    "BASH_ENV",
    "ENV",
    "NODE_OPTIONS",
    "NODE_PATH",
    "PERL5OPT",
    "PERL5LIB",
    "RUBYOPT",
    "RUBYLIB",
    "LD_PRELOAD",
    "DYLD_INSERT_LIBRARIES",
    "JAVA_TOOL_OPTIONS",
    "_JAVA_OPTIONS",
    "JDK_JAVA_OPTIONS",
    "MAVEN_OPTS",
    "GRADLE_OPTS",
    "GIT_CONFIG_PARAMETERS",
    "GIT_CONFIG_COUNT",
    # test runners' own hooks: extra options, plugins or startup code for every run
    "PYTEST_ADDOPTS",
    "PYTEST_PLUGINS",
    "PYTHONUSERBASE",
    "GOFLAGS",
    "DOTNET_STARTUP_HOOKS",
    "BUNDLE_GEMFILE",
    "NODE_TEST_CONTEXT",
)
INJECTING_PREFIXES = ("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_", "npm_config_node_options", "NPM_CONFIG_NODE_OPTIONS")


def run_env():
    """The environment a recorded command runs in: no variable that injects code or options into every run, and no PATH
    folder that is relative or temporary, where a stand-in for the runner would be put."""
    env = {k: v for k, v in os.environ.items() if k not in INJECTING_ENV and not k.startswith(INJECTING_PREFIXES)}
    temp = {os.path.realpath(p) for p in (tempfile.gettempdir(), "/tmp", "/var/tmp")}  # noqa: S108 - folders refused, not used
    kept = []
    for folder in env.get("PATH", "").split(os.pathsep):
        real = os.path.realpath(folder) if folder and os.path.isabs(folder) else ""
        if real and not any(real == t or real.startswith(t + os.sep) for t in temp) and "/var/folders/" not in real:
            kept.append(folder)
    env["PATH"] = os.pathsep.join(kept)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


# Programs that run another one: (options that take a value, words before the command). 'timeout 300 pytest' runs pytest.
WRAPPERS = {
    "nice": ({"-n", "--adjustment"}, 0),
    "nohup": (set(), 0),
    "time": ({"-f", "--format", "-o", "--output"}, 0),
    "timeout": ({"-s", "--signal", "-k", "--kill-after"}, 1),
    "gtimeout": ({"-s", "--signal", "-k", "--kill-after"}, 1),
    "stdbuf": ({"-i", "-o", "-e", "--input", "--output", "--error"}, 0),
    "ionice": ({"-c", "-n", "-p", "--class", "--classdata"}, 0),
    "command": (set(), 0),
    "builtin": (set(), 0),
    "setsid": (set(), 0),
    "exec": ({"-a"}, 0),
    "xvfb-run": ({"-n", "--server-num", "-s", "--server-args", "-f", "--auth-file", "-e", "--error-file", "-p"}, 0),
    "caffeinate": ({"-t", "-w"}, 0),
    "chronic": (set(), 0),
    "sudo": ({"-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U"}, 0),
}
# Package runners: 'uv run pytest', 'npx jest' and the like run the program named after them.
RUNNERS = {
    "uv": {"run"},
    "poetry": {"run"},
    "pdm": {"run"},
    "pipenv": {"run"},
    "hatch": {"run"},
    "rye": {"run"},
    "bundle": {"exec"},
    "pnpm": {"exec", "dlx"},
    "yarn": {"exec", "dlx"},
    "mise": {"exec", "x"},
    "asdf": {"exec"},
    "npx": {""},
    "bunx": {""},
    "uvx": {""},
    "pipx": {"run"},
}
RUNNER_VALUES = {"--with", "--python", "-p", "--package", "--group", "--extra", "--env-file", "--directory", "--project", "-C", "--dir", "--filter"}
RUNNER_MODULES = {"timeit", "cProfile", "profile", "trace", "pdb", "runpy", "code"}
REDIRECT = re.compile(r"^\d*(?:>>?|<|&>>?|>&|<&)")


def strip_wrappers(tokens):
    """The words of the command a wrapper, runner or env prefix runs: 'env -i FOO=1 timeout 300 uv run pytest -q' gives
    'pytest -q'. Redirections (2>&1, > log) are left out."""
    words, n = [], 0
    while n < len(tokens):
        redirect = REDIRECT.match(tokens[n])
        if redirect:
            n += 1 if tokens[n][redirect.end() :] else 2  # '2>&1' and '>log' are one word, '> log' two
            continue
        words.append(tokens[n])
        n += 1
    for _ in range(10):
        while words and re.fullmatch(r"[A-Za-z_]\w*=.*", words[0]):
            words = words[1:]
        if not words:
            break
        prog = words[0].rsplit("/", 1)[-1]
        if prog == "env":
            i, split = 1, None
            while i < len(words):
                word = words[i]
                if word in ("-S", "--split-string") and i + 1 < len(words):
                    split, i = words[i + 1], i + 2
                    break
                if word.startswith(("-S", "--split-string=")) and word not in ("-S",):
                    split, i = word.split("=", 1)[1] if word.startswith("--") else word[2:], i + 1
                    break
                if word in ("-u", "--unset", "-C", "--chdir"):
                    i += 2
                elif word == "--":
                    i += 1
                    break
                elif word.startswith("-") or re.fullmatch(r"[A-Za-z_]\w*=.*", word):
                    i += 1
                else:
                    break
            words = (command_tokens(split) if split is not None else []) + words[i:]
            continue
        if prog in WRAPPERS:
            takes_value, before = WRAPPERS[prog]
            i = 1
            while i < len(words) and words[i].startswith("-"):
                i += 2 if words[i] in takes_value else 1
            words = words[i + before :]
            continue
        if prog in RUNNERS and (len(words) > 1 and words[1] in RUNNERS[prog] or "" in RUNNERS[prog]):
            i = 1 if "" in RUNNERS[prog] else 2
            while i < len(words) and words[i].startswith("-"):
                i += 2 if words[i] in RUNNER_VALUES else 1
            words = words[i:]
            continue
        break
    return words


def _program(tokens):
    tokens = strip_wrappers(tokens)
    return tokens, (tokens[0].rsplit("/", 1)[-1] if tokens else "")


def command_steps(command):
    """The command's && steps, each as the stages of its | pipeline, split outside quotes."""
    text, steps, stages, start, i, quote = str(command or ""), [], [], 0, 0, ""
    while i < len(text):
        char = text[i]
        if quote:
            if char == "\\" and quote == '"':
                i += 2
                continue
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "\\" or text.startswith("||", i):
            i += 2  # an escaped character, or '||' (refused on its own as able to hide a failure)
            continue
        elif text.startswith("&&", i):
            stages.append(text[start:i])
            steps.append(stages)
            stages, i = [], i + 2
            start = i
            continue
        elif char == "|":
            stages.append(text[start:i])
            i += 2 if text.startswith("|&", i) else 1
            start = i
            continue
        i += 1
    stages.append(text[start:])
    steps.append(stages)
    return [[stage.strip() for stage in step] for step in steps]


# Steps that only set up the shell for the next one, and filters that pass a check's output on unchanged.
SETUP_STEPS = {"cd", "pushd", "popd", "export", "set", "source", ".", "ulimit", "umask", "unset"}
PASS_THROUGH = {"tee", "cat", "tail", "head"}


SUBSTITUTION = re.compile(r"\$\(|`|<\(|>\(")
# Variables that choose which program or module runs: set in the command itself, they can swap the runner.
PATH_VARS = re.compile(r"^(?:PATH|PYTHONPATH|PYTHONHOME|NODE_PATH|RUBYLIB|PERL5LIB|GEM_PATH|GEM_HOME|LD_LIBRARY_PATH|DYLD_LIBRARY_PATH|CLASSPATH)$")


def foreign_path(root, part):
    """Whether one entry of a PATH-like value points away from the project and the installed programs: a temporary or
    outside folder ('/tmp/fake', '../x', '~/.cache/x'). '$PATH', 'src' and '/usr/local/bin' are fine."""
    if not part or re.fullmatch(r"\$\{?\w+\}?", part):
        return False
    home = os.path.realpath(str(root))
    real = os.path.realpath(os.path.expanduser(part) if part.startswith(("/", "~")) else os.path.join(home, part))
    if real == home or real.startswith(home + os.sep):
        return False
    return not any(real.startswith(os.path.realpath(os.path.expanduser(p.rstrip("/"))) + os.sep) for p in PROGRAM_ROOTS) or any(
        real == t or real.startswith(t + os.sep)
        for t in {os.path.realpath(p) for p in (tempfile.gettempdir(), "/tmp", "/var/tmp")}  # noqa: S108
    )


def env_problem(command, root="."):
    """Why a command's own setup can swap what runs, or '': a command substitution ($(...) or backticks), a variable as
    the program ('X=echo && $X ...'), a variable that injects code (PYTEST_ADDOPTS, NODE_OPTIONS), or a PATH-like one
    pointed at a temporary or outside folder ('export PATH=/tmp/fake:$PATH', 'PYTHONPATH=../x'), set by an export or
    in front of a step. 'PYTHONPATH=src pytest' is fine."""
    if SUBSTITUTION.search(re.sub(r"'[^']*'", "''", str(command or ""))):
        return "it runs a command substitution ($(...) or backticks), so what runs cannot be read from the command"
    for step in command_steps(command):
        for stage in step:
            words = command_tokens(stage)
            assigned = []
            if words and words[0] in ("export", "declare", "typeset", "readonly", "local", "set"):
                assigned = [w for w in words[1:] if "=" in w and not w.startswith("-")]
            else:
                for word in words:
                    if not re.fullmatch(r"[A-Za-z_]\w*=.*", word):
                        break
                    assigned.append(word)
            for pair in assigned:
                name, value = pair.split("=", 1)
                if PATH_VARS.match(name):
                    if any(foreign_path(root, part) for part in value.split(os.pathsep)):
                        return f"it sets {name} to a folder outside the project, which can swap the program that runs"
                elif name in INJECTING_ENV or name.startswith(INJECTING_PREFIXES):
                    return f"it sets {name}, which can inject code into the run"
            program = strip_wrappers(words)
            if program and "$" in program[0]:
                return f"it runs a program named by a variable ('{program[0]}'), so what runs cannot be read from the command"
    return ""


def chain_problem(command):
    """Why a command chained with && or piped with | could stand in for a real check, or '': a step that only prints,
    lists or runs code written inline ('python3 --version && echo 1 passed'), or a filter that can rewrite the output
    ('pytest | sed s/failed/passed/')."""
    steps = command_steps(command)
    if len(steps) == 1 and len(steps[0]) == 1:
        return ""
    real = False
    for stages in steps:
        first = stages[0]
        prog = _program(command_tokens(first))[1]
        if prog in SETUP_STEPS and len(stages) == 1:
            continue
        if is_noop_cmd(first) or is_trivial_cmd(first) or inline_program(first):
            return f"its step '{first}' only prints, lists or runs code written inline, which can stand in for a real result"
        real = True
        for stage in stages[1:]:
            if _program(command_tokens(stage))[1] not in PASS_THROUGH:
                return f"it pipes the output through '{stage}', which can rewrite what the check printed"
    return "" if real else "none of its steps runs a check"


def is_trivial_cmd(command):
    """A command that cannot show a result works: it only lists, prints or waits, asks a tool its version or help
    (python3 --version, go version), or reads git's own state (git status, git log). '-v' alone is a runner's verbose
    flag (pytest -v), so it is not counted."""
    tokens, prog = _program(command_tokens(command))
    rest = [t for t in tokens[1:] if t]
    if rest and all(t in ("--version", "-V", "version", "--help", "help") for t in rest):
        return True
    if (
        prog == "git"
        and rest[:1]
        and rest[0] in ("status", "log", "show", "diff", "branch", "rev-parse", "describe", "remote", "config", "ls-files", "version")
    ):
        return True
    return is_noop_cmd(command) or prog in TRIVIAL_PROGRAMS


def _shell_script(tokens):
    """The script a shell runs with -c, after any options (bash -o errexit -ec '...'), or None for a script file."""
    i = 1
    while i < len(tokens):
        token = tokens[i]
        if token in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
            i += 2
        elif re.fullmatch(r"[-+][A-Za-z]+", token):
            if "c" in token[1:]:
                return tokens[i + 1] if i + 1 < len(tokens) else ""
            i += 1
        elif token.startswith("--"):
            i += 1
        else:
            return None
    return None


def inline_program(command):
    """Whether a check command is a program written inline (python -c, python3 -uc, node -e"...", awk 'BEGIN{...}',
    a shell -c running one), not a runner the project keeps: such a line can print '3 passed' without testing anything."""
    tokens, prog = _program(command_tokens(command))
    if prog in SHELLS:
        script = _shell_script(tokens)
        return script is not None and (inline_program(script) or is_trivial_cmd(script))
    if prog in AWK:
        return not any(t == "-f" or t.startswith("-f") and not t.startswith("-F") for t in tokens[1:])
    family = "python" if re.match(r"^(?:python|pypy)", prog) else re.sub(r"[\d.]+$", "", prog)
    if family == "python" and any(a == "-m" and b in RUNNER_MODULES for a, b in zip(tokens, tokens[1:])):
        return True  # python -m timeit runs a statement written inline; cProfile, trace, pdb and runpy wrap code
    flags, clusters = INLINE_CODE.get(family, ((), ""))
    takes_value, skip = VALUE_FLAGS.get(family, ()), False
    for token in tokens[1:]:
        if skip:
            skip = False
            continue
        if token in takes_value:
            skip = True
            continue
        if token in flags or any(token.startswith(f + "=") for f in flags if f.startswith("--")):
            return True
        short = [f[1] for f in flags if re.fullmatch(r"-[A-Za-z]", f)]
        # attached or clustered: -c"code", -uc, -we'code'
        if re.match(r"-[A-Za-z]", token) and not token.startswith("--"):
            body = token[1:]
            lead = len(body) - len(body.lstrip(clusters)) if clusters else 0
            if lead < len(body) and body[lead] in short:
                return True
        if not token.startswith("-"):
            break  # the program's own arguments start here: a script file, not inline code
    return False


def runs_locked_test(command, locked_test):
    """Whether a command is the locked test command, or that command followed by arguments that pick tests (a file, a
    test name), with no shell syntax added that could replace, chain or mask the run."""
    if not locked_test or not str(command or "").strip():
        return False
    if same_command(command, locked_test):
        return True
    base, full = command_tokens(locked_test), command_tokens(command)
    if len(full) <= len(base) or full[: len(base)] != base:
        return False
    return picks_tests(full[len(base) :])


# Options that only pick which tests run or how much is printed. Anything else after the locked command could point the
# runner somewhere else: 'discover -s /tmp/fake', 'pytest -c evil.ini', 'go test -exec /tmp/x', '-p plugin'.
SELECT_WITH_VALUE = {"-k", "-t", "--testNamePattern", "--grep", "-g", "-run", "--filter", "--tests", "--test", "-p"}
# '-p' picks test files in 'unittest discover' but loads a plugin in pytest, so it only counts with a .py file pattern.
SELECT_VALUE = {"-p": re.compile(r"[\w*?\[\]./-]*\.py")}
SELECT_BARE = {"-v", "-vv", "-vvv", "-q", "-qq", "-x", "--verbose", "--quiet", "--failfast", "--exitfirst"}


def picks_tests(extra):
    """Whether the words added after the locked test command only pick tests: files or folders inside the project, test
    names, or the options above. No shell syntax, no path outside the project, no option that changes the runner."""
    waiting_for_value = ""  # the option whose value comes next

    def leaves_project(path):
        return path.startswith(("/", "~", "\\")) or bool(re.match(r"[A-Za-z]:[\\/]", path)) or ".." in re.split(r"[\\/]", path)

    def value_ok(option, value):
        # '-t' is unittest's top-level folder and '-p' a file pattern: neither may point outside the project
        shape = SELECT_VALUE.get(option)
        return not value.startswith("-") and not leaves_project(value) and (shape is None or bool(shape.fullmatch(value)))

    for token in extra:
        if re.search(r"[;&|<>`\n]|\$\(", token):
            return False
        if waiting_for_value:
            if not value_ok(waiting_for_value, token):
                return False
            waiting_for_value = ""
            continue
        if token.startswith("-"):
            name, has_value, value = token.partition("=")
            if name in SELECT_WITH_VALUE:
                if has_value and not value_ok(name, value):
                    return False
                waiting_for_value = "" if has_value else name
                continue
            if token in SELECT_BARE:
                continue
            return False
        if leaves_project(token.split("::", 1)[0]):
            return False
    return not waiting_for_value


def command_tokens(command):
    text = str(command or "").strip()
    try:
        return shlex.split(text)
    except ValueError:
        return [text]


def same_command(a, b):
    return bool(str(a or "").strip()) and command_tokens(a) == command_tokens(b)


def to_argv(command):
    """A command string becomes an argument list, or stays a string for the shell when it uses shell syntax."""
    text = str(command).strip()
    if SHELL_META.search(text):
        return text, True
    try:
        argv = shlex.split(text)
    except ValueError as error:
        die(f"cannot parse command: {error}")
    if not argv:
        die("give a command after --")
    return argv, False


def display_of(parts):
    """The command as recorded: the string the user gave, or the arguments joined so they split back the same way."""
    command = parts[1:] if parts[:1] == ["--"] else list(parts)
    if not command:
        die("give a command after --")
    return command[0] if len(command) == 1 else shlex.join(command)


def execute(root, command, timeout):
    """Run a recorded command in the project. Returns (exit code, output, seconds).

    Shell commands run under bash with pipefail, so 'pytest | tee log' fails when pytest fails."""
    argv, use_shell = to_argv(command)
    if use_shell and shutil.which("bash"):
        argv, use_shell = ["bash", "-o", "pipefail", "-c", argv], False
    # A stale Python cache can hide an edit made within the same second. Variables that inject code into every
    # process are dropped: a command that needs one names it in the command itself, where the lock sees it.
    env = run_env()
    started = time.time()
    try:
        done = subprocess.run(
            argv, shell=use_shell, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=timeout
        )
        code, output = done.returncode, done.stdout
    except FileNotFoundError:
        missing = argv.split()[0] if isinstance(argv, str) else argv[0]
        code, output = 127, f"command not found: {missing}"
    except subprocess.TimeoutExpired as error:
        partial = error.stdout or b""
        code, output = 124, (partial.decode(errors="replace") if isinstance(partial, bytes) else partial) + "\ntimed out"
    return code, output, round(time.time() - started, 2)


def _package_scripts(root):
    path = root / "package.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    scripts = data.get("scripts") if isinstance(data, dict) else None
    return scripts if isinstance(scripts, dict) else {}


def _node_runner(root):
    for lock, runner in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun"), ("bun.lockb", "bun")):
        if (root / lock).exists():
            return runner
    return "npm"


def _text(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore") if path.is_file() else ""
    except OSError:
        return ""


def _node_workspaces(root):
    """The package folders the root package.json, pnpm-workspace.yaml or lerna.json lists, as globs."""
    patterns = []
    for name in ("package.json", "lerna.json"):
        try:
            data = json.loads(_text(root / name) or "{}")
        except json.JSONDecodeError:
            continue
        listed = data.get("workspaces") or data.get("packages") if isinstance(data, dict) else None
        listed = listed.get("packages") if isinstance(listed, dict) else listed
        patterns += [p for p in listed or [] if isinstance(p, str)]
    block = re.search(r"(?m)^packages:[ \t]*\n((?:[ \t]+.*\n?|[ \t]*\n)+)", _text(root / "pnpm-workspace.yaml"))
    if block:
        patterns += re.findall(r"(?m)^[ \t]+-[ \t]*['\"]?([^'\"#\n]+?)['\"]?[ \t]*(?:#.*)?$", block.group(1))
    return patterns


def _cargo_members(root):
    found = re.search(r"(?ms)^\[workspace\][^\[]*?^members\s*=\s*\[(.*?)\]", _text(root / "Cargo.toml"))
    return re.findall(r"['\"]([^'\"]+)['\"]", found.group(1)) if found else []


def _go_work_modules(root):
    text = re.sub(r"//[^\n]*", "", _text(root / "go.work"))
    modules = re.findall(r"(?m)^\s*use\s+([^\s(]+)\s*$", text)
    for block in re.findall(r"(?ms)^\s*use\s*\((.*?)\)", text):
        modules += block.split()
    return modules


def workspace_packages(root):
    """The packages a monorepo's own manifests list, as folders relative to the root: package.json or lerna.json
    workspaces, pnpm-workspace.yaml, Cargo.toml [workspace] members, go.work, settings.gradle include and Maven
    modules. Globs are expanded; '!' patterns leave folders out; nothing outside the project is listed."""
    patterns = _node_workspaces(root) + _cargo_members(root) + _go_work_modules(root)
    gradle = _text(root / "settings.gradle") + _text(root / "settings.gradle.kts")
    for line in re.findall(r"(?m)^\s*include\b(.*)$", gradle):
        patterns += [name.strip(":").replace(":", "/") for name in re.findall(r"['\"]([^'\"]+)['\"]", line)]
    patterns += re.findall(r"<module>\s*([^<\s]+)\s*</module>", _text(root / "pom.xml"))
    base, found, skipped = root.resolve(), [], set()
    for raw in patterns:
        pattern = raw.strip()
        negate = pattern.startswith("!")
        pattern = pattern.lstrip("!").rstrip("/")
        pattern = pattern[2:] if pattern.startswith("./") else pattern
        if not pattern or pattern == ".":
            continue
        paths = sorted(root.glob(pattern)) if any(c in pattern for c in "*?[") else [root / pattern]
        for path in paths[:200]:
            try:
                rel = path.resolve().relative_to(base).as_posix()
            except ValueError:
                continue
            if negate:
                skipped.add(rel)
            elif path.is_dir() and rel != "." and "node_modules" not in rel.split("/") and rel not in found:
                found.append(rel)
    return [rel for rel in found if rel not in skipped][:200]


def _workspace_runner(root, runner, script, packages):
    """One command that runs a package.json script in every workspace package that has it, or ''."""
    if not any(script in _package_scripts(root / rel) for rel in packages):
        return ""
    turbo = _text(root / "turbo.json")
    if re.search(rf'"{re.escape(script)}"\s*:', turbo):
        return f"npx turbo run {script}"
    if (root / "nx.json").is_file():
        return f"npx nx run-many -t {script}"
    if runner == "pnpm":
        return f"pnpm -r --if-present run {script}"
    if runner == "yarn":
        return f"yarn workspaces foreach -A run {script}" if (root / ".yarnrc.yml").is_file() else f"yarn workspaces run {script}"
    if runner == "bun":
        return f"bun run --filter '*' {script}"
    return f"npm run {script} --workspaces --if-present"


def detect_commands(root):
    """The usual command for each check kind, read from the project's own files. Only what the project shows it has."""
    found = {}
    scripts, runner = _package_scripts(root), _node_runner(root)
    node_packages = workspace_packages(root) if _node_workspaces(root) else []
    if node_packages:
        # A JavaScript monorepo: a script the root lacks runs in each workspace package that has it.
        for kind, names in (("test", ("test",)), ("lint", ("lint",)), ("types", ("typecheck", "type-check", "types", "tsc")), ("build", ("build",))):
            if not any(name in scripts and "no test specified" not in str(scripts[name]) for name in names):
                command = next((c for c in (_workspace_runner(root, runner, name, node_packages) for name in names) if c), "")
                if command:
                    found[kind] = command
    run = (lambda name: f"{runner} run {name}") if runner != "yarn" else (lambda name: f"yarn {name}")
    if "test" in scripts and "no test specified" not in str(scripts["test"]):
        found["test"] = f"{runner} test" if runner != "bun" else "bun run test"
    if "lint" in scripts:
        found["lint"] = run("lint")
    for name in ("typecheck", "type-check", "types", "tsc"):
        if name in scripts:
            found["types"] = run(name)
            break
    if "types" not in found and (root / "tsconfig.json").is_file():
        found["types"] = "npx tsc --noEmit"
    if "build" in scripts:
        found["build"] = run("build")
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8", errors="ignore") if (root / "pyproject.toml").is_file() else ""
    py_tests = any((root / name).exists() for name in ("pytest.ini", "conftest.py", "tests/conftest.py")) or "[tool.pytest" in pyproject
    requirements = " ".join(f.read_text(encoding="utf-8", errors="ignore") for f in root.glob("requirements*.txt") if f.is_file())
    py_tests = py_tests or bool(re.search(r"(?m)^\s*[\"']?pytest\b", pyproject + "\n" + requirements))
    # A project managed by uv, Poetry or PDM runs its tools inside its own environment, not the system's python3.
    managed = next((tool for lock, tool in (("uv.lock", "uv run"), ("poetry.lock", "poetry run"), ("pdm.lock", "pdm run")) if (root / lock).is_file()), "")
    py = f"{managed} " if managed else ""
    if "test" not in found and py_tests:
        found["test"] = f"{py}pytest -q" if managed else "python3 -m pytest -q"
    if "test" not in found:
        # No pytest anywhere: the standard library's runner, on the folder that holds the test_*.py files.
        folder = next((name for name in ("tests", "test") if any((root / name).glob("test*.py"))), None)
        if folder:
            top = " -t ." if (root / folder / "__init__.py").is_file() else ""
            found["test"] = f"{py}python -m unittest discover -s {folder}{top}" if managed else f"python3 -m unittest discover -s {folder}{top}"
    if "lint" not in found and ("[tool.ruff" in pyproject or (root / "ruff.toml").is_file() or (root / ".ruff.toml").is_file()):
        found["lint"] = f"{py}ruff check ."
    if "types" not in found and ("[tool.mypy" in pyproject or (root / "mypy.ini").is_file()):
        found["types"] = f"{py}mypy ."
    if (root / "go.mod").is_file():
        found.setdefault("test", "go test ./...")
        found.setdefault("lint", "go vet ./...")
        found.setdefault("build", "go build ./...")
    elif (root / "go.work").is_file():
        # A Go workspace with no module at the root: each module it uses, by path.
        modules = [rel for rel in workspace_packages(root) if (root / rel / "go.mod").is_file()]
        if modules:
            paths = " ".join(f"./{rel}/..." for rel in modules)
            found.setdefault("test", f"go test {paths}")
            found.setdefault("lint", f"go vet {paths}")
            found.setdefault("build", f"go build {paths}")
    if (root / "Cargo.toml").is_file():
        every = " --workspace" if _cargo_members(root) else ""  # all members, not only the root package
        found.setdefault("test", f"cargo test{every}")
        found.setdefault("lint", f"cargo clippy{every} -- -D warnings")
        found.setdefault("build", f"cargo build{every}")
    if (root / "Package.swift").is_file():
        # a Swift package; an Xcode-only app has no command line that is the same on every machine, so it is asked for
        found.setdefault("test", "swift test")
        found.setdefault("build", "swift build")
        if (root / ".swiftlint.yml").is_file():
            found.setdefault("lint", "swiftlint lint --strict")
    pubspec = (root / "pubspec.yaml").read_text(encoding="utf-8", errors="ignore") if (root / "pubspec.yaml").is_file() else ""
    if pubspec:
        flutter = re.search(r"^\s*flutter:\s*$", pubspec, re.M) or "sdk: flutter" in pubspec
        found.setdefault("test", "flutter test" if flutter else "dart test")
        found.setdefault("lint", "flutter analyze" if flutter else "dart analyze")
    if (root / "mvnw").is_file() or (root / "pom.xml").is_file():
        mvn = "./mvnw" if (root / "mvnw").is_file() else "mvn"
        found.setdefault("test", f"{mvn} -q test")
        found.setdefault("build", f"{mvn} -q -DskipTests package")
    elif any((root / name).is_file() for name in ("gradlew", "build.gradle", "build.gradle.kts")):
        gradle = "./gradlew" if (root / "gradlew").is_file() else "gradle"
        found.setdefault("test", f"{gradle} test")
        found.setdefault("build", f"{gradle} build -x test")
    if any(root.glob("*.sln")) or any(root.glob("*.slnx")) or any(root.glob("*.csproj")):
        found.setdefault("test", "dotnet test")
        found.setdefault("build", "dotnet build -warnaserror")
        found.setdefault("lint", "dotnet format --verify-no-changes")
    gemfile = (root / "Gemfile").read_text(encoding="utf-8", errors="ignore") if (root / "Gemfile").is_file() else ""
    if gemfile:
        if (root / "bin/rails").is_file() and not (root / "spec").is_dir():
            found.setdefault("test", "bin/rails test")
        elif "rspec" in gemfile:
            found.setdefault("test", "bundle exec rspec")
        if "rubocop" in gemfile:
            found.setdefault("lint", "bundle exec rubocop")
    scanner = detect_scanner(root)
    if scanner:
        found.setdefault("security", scanner)
    return found


# A scanner counts only when the project configures it (or its lockfile is there) and its program is installed.
# Each row: (files that show the project uses it, program that must be on PATH, command; {file} is the file found).
# (files, program, command, what it scans): "code" for code, secrets and config, "deps" for known-vulnerable dependencies.
SCANNERS = (
    ((".semgrep.yml", ".semgrep.yaml"), "semgrep", "semgrep scan --error --config {file}", "code"),
    ((".gitleaks.toml",), "gitleaks", "gitleaks detect --no-banner --redact", "code"),
    (("osv-scanner.toml",), "osv-scanner", "osv-scanner scan source --config {file} -r .", "deps"),
    (("bin/brakeman",), "ruby", "bin/brakeman --no-pager -q", "code"),
    (("config/brakeman.yml",), "brakeman", "brakeman --no-pager -q", "code"),
    ((".bandit", "bandit.yaml"), "bandit", "bandit -q -r . -c {file}", "code"),
    (("Cargo.lock",), "cargo-audit", "cargo audit", "deps"),
    (("go.sum",), "govulncheck", "govulncheck ./...", "deps"),
    (("requirements.txt", "uv.lock", "poetry.lock"), "pip-audit", "pip-audit", "deps"),
    (("pnpm-lock.yaml",), "pnpm", "pnpm audit --audit-level high", "deps"),
    (("package-lock.json", "npm-shrinkwrap.json"), "npm", "npm audit --audit-level=high", "deps"),
    ((".trivyignore", "trivy.yaml"), "trivy", "trivy fs --exit-code 1 --scanners vuln,secret,misconfig .", "code deps"),
    ((".checkov.yml", ".checkov.yaml"), "checkov", "checkov -d . --quiet", "code"),
    # Last: one scanner for any lockfile, when nothing more specific to the ecosystem is installed.
    (
        ("yarn.lock", "bun.lock", "Gemfile.lock", "composer.lock", "pubspec.lock", "gradle.lockfile", "packages.lock.json", "mix.lock", "Pipfile.lock"),
        "osv-scanner",
        "osv-scanner scan source -r .",
        "deps",
    ),
)


def detect_scanner(root):
    """The security scanners this project configures and this machine has, as one command, or '': the first that
    scans the code and the first that scans the dependencies, so a SAST config does not hide a lockfile's audit."""
    picked, covered = [], set()
    for files, program, command, kinds in SCANNERS:
        present = next((f for f in files if (root / f).exists()), None)
        if present and shutil.which(program) and set(kinds.split()) - covered:
            picked.append(command.format(file=present))
            covered |= set(kinds.split())
    return " && ".join(picked)


# Where installed programs live: the system's folders and the ones package managers install into.
PROGRAM_ROOTS = (
    "/usr/",
    "/bin/",
    "/sbin/",
    "/opt/",
    "/nix/",
    "/snap/",
    "/Library/",
    "/Applications/",
    "/System/",
    "~/.local/bin/",
    "~/.cargo/bin/",
    "~/go/bin/",
    "~/.volta/",
    "~/.asdf/",
    "~/.local/share/mise/",
    "~/.local/pipx/",
    "~/.local/share/pipx/",
    "~/.pyenv/",
    "~/.rbenv/",
    "~/.nvm/",
    "~/.bun/",
    "~/.deno/",
    "~/.npm-global/",
    "~/.local/share/pnpm/",
    "~/Library/pnpm/",
    "~/.sdkman/",
    "~/.dotnet/",
)
DEPENDENCY_DIRS = {"node_modules", ".venv", "venv", "vendor", "site-packages", ".tox", ".nox"}


def installed_program(word, real):
    """Whether a program named by its path is installed: in the system's or a package manager's folders, the Python
    running flow, or what PATH finds under that name (a CI tool cache)."""
    if any(real.startswith(os.path.realpath(os.path.expanduser(p.rstrip("/"))) + os.sep) for p in PROGRAM_ROOTS):
        return True
    if real == os.path.realpath(sys.executable):
        return True
    found = shutil.which(os.path.basename(word))
    return bool(found) and os.path.realpath(found) == real


def ignored_script(home, real):
    """Whether git ignores a script in the project (dist/fake.py), outside dependency folders (node_modules, .venv)."""
    rel = os.path.relpath(real, home)
    if any(part in DEPENDENCY_DIRS for part in Path(rel).parts):
        return False
    return subprocess.run(["git", "check-ignore", "-q", "--", rel], cwd=home, capture_output=True).returncode == 0


def outside_project(root, command):
    """A path a check command runs that is not the project's own, or '' when there is none: a script, test folder or
    config outside the project ('python3 /tmp/fake.py', 'python3 ../fake.py', '-s /tmp/tests'), anything in flow's own
    folders (.flow, .git), or the program itself when it sits in a temporary folder. Installed programs named by full
    path (/usr/bin/python3) and output files that do not exist yet (--junitxml=/tmp/r.xml) are fine."""
    home = os.path.realpath(str(root))
    temp = {os.path.realpath(p) for p in (tempfile.gettempdir(), "/tmp", "/var/tmp")}  # noqa: S108 - folders refused, not used
    own = [os.path.join(home, ".flow"), os.path.join(home, ".git")]
    tokens = command_tokens(command)
    # the program each step runs, once wrappers are stripped ('timeout 300 /usr/bin/python3 x.py' runs python3)
    programs = {words[0] for step in command_steps(command) for stage in step for words in [strip_wrappers(command_tokens(stage))] if words}
    # each word a path can hide in: an option's value (--config=/tmp/x), and each part of a variable's value
    # (CONFIG=/tmp/x, LIB=a:/tmp/b), judged like any other argument
    pieces = []
    for index, token in enumerate(tokens):
        if re.fullmatch(r"[A-Za-z_]\w*=.*", token):
            parts = token.split("=", 1)[1].split(os.pathsep)
            pieces += [(index, token, p.partition("=")[2] if p.startswith("-") and "=" in p else p) for p in parts if p]
        else:
            pieces.append((index, token, token.partition("=")[2] if token.startswith("-") and "=" in token else token))
    for index, token, word in pieces:
        absolute = word.startswith(("/", "~")) or bool(re.match(r"[A-Za-z]:[\\/]", word))
        script = bool(re.search(r"\.(?:py|js|mjs|cjs|ts|sh|rb|pl|php)$", word))
        if not word or "://" in word or not (absolute or script or "/" in word or word.startswith(".")):
            continue
        real = os.path.realpath(os.path.expanduser(word) if absolute else os.path.join(home, word))
        in_temp = any(real == t or real.startswith(t + os.sep) for t in temp) or "/var/folders/" in real
        if any(real == o or real.startswith(o + os.sep) for o in own):
            return word
        inside = real == home or real.startswith(home + os.sep)
        if inside and script and ignored_script(home, real):
            return word  # a script git ignores is no part of the project's code: no one reviews it
        if index == 0 or token in programs:
            if in_temp:
                return word
            if inside or bool(re.match(r"[A-Za-z]:[\\/]", word)) or installed_program(word, real):
                continue  # the project's own (./gradlew) or an installed program (/usr/bin/python3, ~/.local/bin/pytest)
            return word  # ../fake.sh, ~/.cache/fake.sh: a program no one installed or reviews
        if inside:
            continue
        # outside the project: a file or folder that is there, or a script that is not there yet
        if os.path.exists(real) or script:
            return word
    return ""


def resolve_checks(root, cfg, raw):
    """'--check test' or '--check test=<command>' into (kinds, {kind: command}).

    An explicit command wins, then the project's 'commands' setting, then what the project's files show.
    A kind nobody can name a command for stops the start: proof only counts for a command fixed now.
    """
    kinds, commands, detected = [], {}, None
    configured = cfg.get("commands") or {}
    for item in raw:
        kind, sep, command = str(item).partition("=")
        kind, command = kind.strip(), command.strip()
        if not kind:
            die(f"'--check {item}' needs a kind, such as --check test or --check test='pytest -q'")
        if sep and not command:
            die(f"'--check {item}' has an empty command")
        if kind not in kinds:
            kinds.append(kind)
        if command and kind in configured and not same_command(command, configured[kind]):
            die(
                f"the project's settings name '{configured[kind]}' as the {kind} command, so flow runs that, not '{command}'. "
                "To change it, edit .triplepstack/settings.json with the user"
            )
        if command:
            commands[kind] = command
        elif kind in configured:
            commands[kind] = configured[kind]
        else:
            detected = detect_commands(root) if detected is None else detected
            if kind in detected:
                commands[kind] = detected[kind]
    for kind, command in configured.items():  # every check the project's settings name is part of every flow
        if kind not in kinds and str(command or "").strip():
            kinds.append(kind)
            commands[kind] = str(command).strip()
    missing = [k for k in kinds if k not in commands]
    if missing:
        # In a monorepo the checks live in the packages. When the project's manifests list its packages, the check
        # runs in each one that has it; otherwise the top folders' commands are offered for the agent to choose.
        listed = workspace_packages(root)
        folders = listed or sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != "node_modules")
        near = {rel: detect_commands(root / rel) for rel in folders[:40]}
        hints = []
        for kind in list(missing):
            parts = [f"(cd {shlex.quote(rel)} && {found[kind]})" for rel, found in near.items() if kind in found][:12]
            if parts and listed:
                commands[kind] = " && ".join(parts)
                missing.remove(kind)
                print(f"flow: the {kind} check runs in each workspace package that has one: {commands[kind]}")
            elif parts:
                hints.append(f"--check {kind}='{' && '.join(parts)}'")
    if missing:
        die(
            "no command known for "
            + ", ".join(missing)
            + ". Name it, such as --check "
            + missing[0]
            + "='<the command this project runs>', or set 'commands' in .triplepstack/settings.json"
            + (". Folders here have their own: " + ", ".join(hints[:5]) if hints else "")
        )
    for kind, command in commands.items():
        problem = command_problem(root, kind, command)
        if problem:
            die(problem)
    return kinds, commands


def command_problem(root, kind, command):
    """Why a command cannot be a check: it does nothing, is a program written inline, runs a file outside the project
    or in flow's own folders, only prints or matches text, or chains steps so one can hide another's failure."""
    if is_noop_cmd(command):
        return f"the {kind} command '{command}' does nothing. Name the real command this project runs"
    if inline_program(command):
        return f"the {kind} command '{command}' is a program written inline, not a tool the project keeps. Name the command that runs the project's own check"
    swapped = env_problem(command, root)
    if swapped:
        return f"the {kind} command '{command}' cannot check anything: {swapped}. Name the command that runs the project's own check"
    outside = outside_project(root, command)
    if outside:
        return (
            f"the {kind} command '{command}' runs {outside}, which is outside the project or in flow's own folders, so the "
            "check would not be the project's own. Name the command that runs the project's own check, or put that script in the project"
        )
    if is_trivial_cmd(command):
        return f"the {kind} command '{command}' only lists, prints or matches text, so it cannot check anything. Name the command that runs the project's own check"
    if MASKING_SHELL.search(_without_quotes(command)):
        return (
            f"the {kind} command '{command}' chains commands with ;, ||, & or a new line, which can hide a failure. "
            "Use && between steps, or put the steps in a script the project keeps"
        )
    chained = chain_problem(command)
    if chained:
        return f"the {kind} command '{command}' cannot check anything: {chained}. Name the command that runs the project's own check"
    return ""


def overridden_checks(root, cfg, commands):
    """{kind: what the project's files show} for each command given at start that differs from it, when no setting
    names one: the user should hear that the agent chose another command than the project's own."""
    configured, detected = cfg.get("commands") or {}, detect_commands(root)
    return {k: detected[k] for k, c in commands.items() if k not in configured and k in detected and not same_command(c, detected[k])}


def _without_quotes(command):
    """The command with quoted text blanked, so a ; inside an argument is not taken for shell syntax."""
    return re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", "''", str(command))


def locked_commands(root, brief):
    """Commands fixed at flow start. baseline.json wins, because only flow writes it."""
    base = load(root, "baseline.json", {})
    if isinstance(base, dict) and isinstance(base.get("commands"), dict) and base["commands"]:
        return dict(base["commands"])
    found = brief.get("commands") if isinstance(brief, dict) else None
    return dict(found) if isinstance(found, dict) else {}


# --- the diff ---------------------------------------------------------------------------------------------------------


def diff_status(root, base, tree):
    """[(status, path)] between two trees, without rename detection."""
    raw = subprocess.run(["git", "diff", "--no-ext-diff", "--no-renames", "--name-status", "-z", base, tree], cwd=root, capture_output=True).stdout.decode(
        "utf-8", errors="surrogateescape"
    )
    fields = [f for f in raw.split("\0") if f]
    return [(fields[i], fields[i + 1]) for i in range(0, len(fields) - 1, 2)]


def split_changes(root, brief):
    """(source changes, test files) in the change. Lockfiles and generated files are neither."""
    base, tree = base_commit(root, brief), snapshot_tree(root)
    source, tests = [], []
    for status, path in diff_status(root, base, tree):
        if NOISE_FILE.search(path):
            continue
        if TEST_FILE.search(path):
            if status != "D":
                tests.append(path)
        else:
            source.append((status, path))
    return base, tree, source, tests


# --- journaled edits of the working tree -------------------------------------------------------------------------------

RESTORE_DIR = "restore"


def _restore_entries(root, folder, entries):
    for entry in reversed(entries):
        target = root / entry["path"]
        if entry.get("backup"):
            if target.is_symlink() or target.exists():
                target.unlink()
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(folder / entry["backup"], target, follow_symlinks=False)
        elif target.is_symlink() or target.exists():
            target.unlink()


def journal_dir(root):
    """The journal lives in flow's folder inside .git, out of the working tree: a test run cannot look for it there to
    tell a repro base run or a mutant run from a normal one."""
    return private_dir(root) / RESTORE_DIR


def recover(root):
    """Undo a journaled edit that a killed run left behind. Returns the paths it put back."""
    put_back = []
    for folder in (journal_dir(root), root / ".flow" / RESTORE_DIR):  # the second is where older versions kept it
        put_back += _recover_from(root, folder)
    return put_back


def _recover_from(root, folder):
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        return []
    try:
        entries = json.loads(manifest.read_text(encoding="utf-8")).get("entries", [])
    except (json.JSONDecodeError, OSError):
        die(f"{manifest} is damaged. Restore the files it names by hand (git diff shows them), then delete {folder}")
    _restore_entries(root, folder, entries)
    shutil.rmtree(folder, ignore_errors=True)
    return [e["path"] for e in entries]


class Journal:
    """Every file is backed up before its first edit; leaving the block puts all of them back, even on Ctrl+C or kill -TERM."""

    def __init__(self, root):
        self.root, self.folder, self.entries, self.seen = root, journal_dir(root), [], set()
        self._old_term = None

    def __enter__(self):
        put_back = recover(self.root)
        if put_back:
            print("[flow] put back files an interrupted run had changed: " + ", ".join(put_back))
        self.folder.mkdir(parents=True, exist_ok=True)
        self._write()
        try:
            self._old_term = signal.signal(signal.SIGTERM, self._on_term)
        except ValueError:  # not the main thread
            self._old_term = None
        return self

    @staticmethod
    def _on_term(signum, frame):
        raise SystemExit(143)

    def _write(self):
        replace_text(self.folder / "manifest.json", json.dumps({"entries": self.entries}, indent=2))

    def keep(self, rel):
        if rel in self.seen:
            return
        target = self.root / rel
        entry = {"path": rel, "backup": None}
        if target.is_symlink() or target.exists():
            entry["backup"] = f"{len(self.entries):05d}.bak"
            shutil.copy2(target, self.folder / entry["backup"], follow_symlinks=False)
        self.entries.append(entry)
        self.seen.add(rel)
        self._write()

    def write(self, rel, data, mode=None, link=None):
        self.keep(rel)
        target = self.root / rel
        if target.is_symlink() or target.exists():
            target.unlink()
        target.parent.mkdir(parents=True, exist_ok=True)
        if link is not None:
            os.symlink(link, target)
            return
        target.write_bytes(data)
        if mode:
            os.chmod(target, mode)

    def remove(self, rel):
        self.keep(rel)
        target = self.root / rel
        if target.is_symlink() or target.exists():
            target.unlink()

    def put_back(self, rel=None):
        """Put back one file (and forget it), or every file."""
        chosen = [e for e in self.entries if rel is None or e["path"] == rel]
        _restore_entries(self.root, self.folder, chosen)
        if rel is not None:
            self.entries = [e for e in self.entries if e["path"] != rel]
            self.seen.discard(rel)
            self._write()

    def __exit__(self, *exc):
        try:
            self.put_back()
        finally:
            shutil.rmtree(self.folder, ignore_errors=True)
            if self._old_term is not None:
                signal.signal(signal.SIGTERM, self._old_term)
        return False


def _blob(root, base, path):
    """(bytes, mode, link target) of a path in a commit."""
    listed = git("ls-tree", base, "--", path, cwd=root, check=False).split()
    mode = listed[0] if listed else "100644"
    data = subprocess.run(["git", "cat-file", "blob", f"{base}:{path}"], cwd=root, capture_output=True).stdout
    if mode == "120000":
        return b"", None, data.decode("utf-8", errors="surrogateescape")
    return data, (0o755 if mode == "100755" else 0o644), None


def take_out_source(journal, root, base, source):
    """Make every source file as it was at the base. Test files stay as they are now."""
    for status, path in source:
        if status == "A":
            journal.remove(path)
        else:
            data, mode, link = _blob(root, base, path)
            journal.write(path, data, mode=mode, link=link)


# --- flow repro ---------------------------------------------------------------------------------------------------------


def repro_verdict(entry, locked_test):
    """Why a recorded repro does not prove the fix yet, or '' when it does."""
    if entry.get("exit") != 0:
        return "it fails on the current code"
    if not entry.get("source"):
        return "the change has no source edits yet, so there is nothing to take out and fail on"
    if not entry.get("tests"):
        return "the change adds or edits no test file: write the test that shows the bug"
    if not locked_test:
        return "no test command is locked for this flow: a repro runs the locked test command"
    if not runs_locked_test(entry.get("command"), locked_test):
        return (
            "the command is not the locked test command (it may add arguments that pick the new test, such as its "
            "file): another command can pass without testing anything"
        )
    if entry.get("shows_tests") is False:
        return "its output on the current code shows no test results, so it may not run any test"
    if entry.get("base_exit") in (0, None):
        return "it also passes with the source edits taken out, so it does not show the bug"
    if entry.get("base_exit") in (124, 127):
        return "with the source edits taken out it timed out or could not start, which proves nothing"
    if entry.get("base_setup_error"):
        return (
            "with the source edits taken out it failed before testing anything (an import or compile error): a repro must call code that exists before the fix"
        )
    if entry.get("changed_files"):
        return "the command changed files while it ran, such as updating snapshots"
    return ""


def cmd_repro(args):
    from git_ops import repo_root
    from git_ops import settings

    root = repo_root()
    brief = load(root, "brief.json")
    command = display_of(args.command)
    locked = locked_commands(root, brief)
    base, tree, source, tests = split_changes(root, brief)
    code, output, seconds = execute(root, command, args.timeout)
    entry = {
        "shows_tests": shows_tests(output, settings(root)) if code == 0 else None,
        "kind": "repro",
        "command": command,
        "exit": code,
        "seconds": seconds,
        "tree": tree,
        "verified_by": "flow repro",
        "source": [p for _, p in source],
        "tests": tests,
        "setup_error": setup_failure(code, output),
        "base_exit": None,
        "base_setup_error": False,
        "changed_files": False,
    }
    base_output = ""
    if source:
        with Journal(root) as journal:
            take_out_source(journal, root, base, source)
            base_code, base_output, base_seconds = execute(root, command, args.timeout)
        entry.update(base_exit=base_code, base_setup_error=setup_failure(base_code, base_output), base_seconds=base_seconds)
    after = snapshot_tree(root)
    entry["changed_files"] = after != tree
    entry["verified"] = not repro_verdict(entry, locked.get("test"))
    number = _record(root, entry, output, base_output)
    print("\n".join(output.rstrip().splitlines()[-args.tail :]))
    print(f"\n[proof {number}] repro on the current code: exit {code} in {seconds}s, log .flow/proof-{number:03d}-repro.log")
    if source:
        print(f"[proof {number}] repro with {len(source)} source file(s) taken out: exit {entry['base_exit']} (log .flow/proof-{number:03d}-repro-base.log)")
    reason = repro_verdict(entry, locked.get("test"))
    if reason:
        print(f"[proof {number}] not a proof of the fix yet: {reason}")
    else:
        print(f"[proof {number}] verified: it fails without the fix and passes with it")
    if entry["changed_files"]:
        print("[proof] this command changed files, so earlier proof is out of date")
    raise SystemExit(0 if args.keep_going or not reason else 1)


def _median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def _measure(root, command, metric, runs, timeout):
    """Run the benchmark 'runs' times and read the number from each output. Stops at the first failed run."""
    samples, outputs = [], []
    for _ in range(runs):
        code, output, _seconds = execute(root, command, timeout)
        outputs.append(output)
        found = metric.search(output or "")
        try:
            value = float(found.group(1) if found and found.groups() else found.group(0)) if found else None
        except ValueError:
            value = None
        if code or value is None:
            return samples, "\n".join(outputs), code or 1, "exited " + str(code) if code else "printed no number the --metric matches"
        samples.append(value)
    return samples, "\n".join(outputs), 0, ""


def cmd_perf(args):
    """Benchmark the code without this change's source edits and with them, several runs each, and record the medians."""
    from git_ops import repo_root

    root = repo_root()
    brief = load(root, "brief.json")
    command = display_of(args.command)
    problem = command_problem(root, "benchmark", command)
    if problem:
        die(problem)
    try:
        metric = re.compile(args.metric)
    except re.error as error:
        die(f"--metric is not a valid regular expression: {error}")
    if args.runs < 3:
        die("--runs needs at least 3 runs, to tell a change from noise")
    base, tree, source, _tests = split_changes(root, brief)
    if not source:
        die("the change has no source edits yet, so there is no old code to compare with: run it once the change is in")
    with Journal(root) as journal:
        take_out_source(journal, root, base, source)
        old_tree = snapshot_tree(root)
        started = time.time()
        before, before_out, before_code, before_why = _measure(root, command, metric, args.runs, args.timeout)
        before_seconds = round(time.time() - started, 2)
    started = time.time()
    after, after_out, after_code, after_why = ([], "", 1, "not run") if before_code else _measure(root, command, metric, args.runs, args.timeout)
    after_seconds = round(time.time() - started, 2)
    changed = snapshot_tree(root) != tree
    numbers = []
    for kind, samples, output, code, why, at, seconds in (
        ("perf-before", before, before_out, before_code, before_why, old_tree, before_seconds),
        ("perf-after", after, after_out, after_code, after_why, tree, after_seconds),
    ):
        entry = {
            "kind": kind,
            "command": command,
            "exit": code,
            "seconds": seconds,
            "tree": at,
            "verified_by": "flow perf",
            "value": _median(samples) if samples and not code else None,
            "samples": samples,
            "spread": (max(samples) - min(samples)) if samples else None,
            "value_in_output": True,
            "metric": args.metric,
            "changed_files": changed,
            "source": [p for _, p in source],
        }
        numbers.append(_record(root, entry, output))
        state = f"median {entry['value']} of {samples}" if entry["value"] is not None else f"no measurement ({why})"
        print(f"[proof {numbers[-1]}] {kind}: {state}")
    if changed:
        print("[proof] the benchmark changed files, so earlier proof is out of date")
    raise SystemExit(0 if args.keep_going or not (before_code or after_code) else 1)


def _record(root, entry, output, extra_output=""):
    runs = load(root, "proof.json", [])
    number = len(runs) + 1
    folder = state_dir(root)
    log = folder / f"proof-{number:03d}-{entry['kind']}.log"
    log.write_text(output, encoding="utf-8")
    if extra_output:
        (folder / f"proof-{number:03d}-{entry['kind']}-base.log").write_text(extra_output, encoding="utf-8")
    entry = {"n": number, **entry, "log": log.name}
    entry.setdefault("value", None)
    runs.append(entry)
    from git_ops import save

    save(root, "proof.json", runs)
    return number


# --- flow mutate ---------------------------------------------------------------------------------------------------------

C_LIKE = {
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".mts",
    ".cts",
    ".vue",
    ".svelte",
    ".go",
    ".dart",
    ".java",
    ".kt",
    ".kts",
    ".swift",
    ".rs",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".hpp",
    ".cs",
    ".php",
    ".scala",
}
HASH_LIKE = {".py", ".pyi", ".rb", ".ex", ".exs"}
_C_TOKEN = re.compile(r'("(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\])*`)|(/\*[\s\S]*?\*/|//[^\n]*)')
_HASH_TOKEN = re.compile(r'("""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')|(#[^\n]*)')


def _blank(match):
    return "".join("\n" if ch == "\n" else " " for ch in match.group(0))


def masked_code(text, name):
    """The file with comments and string literals blanked, line and column positions kept."""
    suffix = Path(name).suffix.lower()
    if suffix in (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".dart", ".vue", ".go"):
        return mask_comments(text, name, skip_strings=True)
    if suffix in C_LIKE:
        return _C_TOKEN.sub(_blank, text)
    if suffix in HASH_LIKE:
        return _HASH_TOKEN.sub(_blank, text)
    return None


_SP = r"(?<=\s)"
_EP = r"(?=\s)"
_NS = r"(?<=[\w)\]])"
_NE = r"(?=[\w(\-])"
OPERATORS = (
    # (group, pattern on masked code, replacement, suffixes or None for all). Spaces around binary operators keep
    # generics, arrows, shifts and unary signs out.
    ("boundary", _SP + r"<=" + _EP, "<", None),
    ("boundary", _SP + r">=" + _EP, ">", None),
    ("boundary", _SP + r"<" + _EP, "<=", None),
    ("boundary", _SP + r">" + _EP, ">=", None),
    ("equality", _SP + r"===" + _EP, "!==", None),
    ("equality", _SP + r"!==" + _EP, "===", None),
    ("equality", _SP + r"==" + _EP, "!=", None),
    ("equality", _SP + r"!=" + _EP, "==", None),
    ("logic", _SP + r"&&" + _EP, "||", None),
    ("logic", _SP + r"\|\|" + _EP, "&&", None),
    ("logic", _SP + r"and" + _EP, "or", HASH_LIKE),
    ("logic", _SP + r"or" + _EP, "and", HASH_LIKE),
    ("constant", r"\bTrue\b", "False", {".py", ".pyi"}),
    ("constant", r"\bFalse\b", "True", {".py", ".pyi"}),
    ("constant", r"\btrue\b", "false", C_LIKE | {".rb", ".ex", ".exs"}),
    ("constant", r"\bfalse\b", "true", C_LIKE | {".rb", ".ex", ".exs"}),
    ("arithmetic", _SP + r"\+" + _EP, "-", None),
    ("arithmetic", _SP + r"-" + _EP, "+", None),
    ("arithmetic", _SP + r"\*" + _EP, "/", None),
    ("arithmetic", _SP + r"/" + _EP, "*", None),
    # Unspaced comparisons (a<=b, x==y): none of these can be a generic, an arrow or <=>.
    ("boundary", _NS + r"<=" + _NE, "<", None),
    ("boundary", _NS + r">=" + _NE, ">", None),
    ("equality", _NS + r"===" + _NE, "!==", None),
    ("equality", _NS + r"!==" + _NE, "===", None),
    ("equality", _NS + r"==" + _NE, "!=", None),
    ("equality", _NS + r"!=" + _NE, "==", None),
    # A dropped or added negation.
    ("negation", r"\bis not\b", "is", {".py", ".pyi"}),
    ("negation", r"\bis\b(?! not\b)", "is not", {".py", ".pyi"}),
    ("negation", r"\bnot in\b", "in", {".py", ".pyi"}),
    ("negation", r"(?<!\bis )\bnot\s+(?!in\b)", "", HASH_LIKE),
    ("negation", r"(?<![!=\w)\]])!(?=[\w(])", "", C_LIKE | {".rb"}),
    # Off-by-one constants.
    ("constant", r"(?<![\w.])0(?![\w.])", "1", None),
    ("constant", r"(?<![\w.])1(?![\w.])", "0", None),
)
GROUP_ORDER = ("boundary", "equality", "negation", "logic", "constant", "arithmetic")


def candidates(root, changed_lines, source_paths):
    """Every single-operator break on a changed source line: dicts with file, line, column, old and new text."""
    found = []
    for path in sorted(source_paths):
        lines = changed_lines.get(path)
        target = root / path
        if not lines or not target.is_file():
            continue
        suffix = target.suffix.lower()
        try:
            text = target.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        masked = masked_code(text, path)
        if masked is None or len(masked) != len(text):
            continue
        rows, masked_rows = text.split("\n"), masked.split("\n")
        for number in sorted(lines):
            if number < 1 or number > len(rows):
                continue
            row, mrow = rows[number - 1], masked_rows[number - 1]
            for group, pattern, new, suffixes in OPERATORS:
                if suffixes is not None and suffix not in suffixes:
                    continue
                for match in re.finditer(pattern, mrow):
                    found.append(
                        {
                            "file": path,
                            "line": number,
                            "column": match.start() + 1,
                            "group": group,
                            "old": row[match.start() : match.end()],
                            "new": new,
                            "start": match.start(),
                            "end": match.end(),
                        }
                    )
    return found


def pick_mutants(found, limit):
    """Up to 'limit' breaks, spread over files and lines, the most telling kinds first."""
    ordered = sorted(found, key=lambda c: (GROUP_ORDER.index(c["group"]), c["file"], c["line"], c["column"]))
    chosen, used_lines = [], set()
    for spread in (True, False):
        for cand in ordered:
            if len(chosen) >= limit:
                return chosen
            key = (cand["file"], cand["line"])
            if cand in chosen or (spread and key in used_lines):
                continue
            chosen.append(cand)
            used_lines.add(key)
    return chosen


def apply_mutant(root, cand):
    text = (root / cand["file"]).read_text(encoding="utf-8")
    rows = text.split("\n")
    row = rows[cand["line"] - 1]
    rows[cand["line"] - 1] = row[: cand["start"]] + cand["new"] + row[cand["end"] :]
    return "\n".join(rows).encode("utf-8")


def cmd_mutate(args):
    from git_ops import added_lines, repo_root, settings

    root = repo_root()
    brief, cfg = load(root, "brief.json"), settings(root)
    locked = locked_commands(root, brief)
    base, tree, source, tests = split_changes(root, brief)
    command = display_of(args.command) if args.command else locked.get("test")
    if not command:
        die("no test command is locked for this flow: start it with --check test='<command>', or give one after --")
    if not runs_locked_test(command, locked.get("test")):
        die("the command must be the locked test command, optionally followed by arguments that pick tests")
    code, output, seconds = execute(root, command, args.timeout)
    if code != 0 or not shows_tests(output, cfg):
        print("\n".join(output.rstrip().splitlines()[-args.tail :]))
        die(
            "the tests must pass on the current code, and show that they ran, before they can be tested: "
            f"exit {code}" + ("" if shows_tests(output, cfg) else ", no test results in the output")
        )
    if args.max and args.max < cfg["mutants"]:
        die(f"--max can raise the number of breaks, not lower it below the 'mutants' setting ({cfg['mutants']}): fewer breaks would test the tests less")
    limit = max(args.max or 0, cfg["mutants"])
    # Only code can be broken by an operator flip: a changed config, lock file or doc leaves nothing to break.
    source_paths = [p for status, p in source if status != "D" and Path(p).suffix.lower() in C_LIKE | HASH_LIKE]
    found = candidates(root, added_lines(root, brief), source_paths)
    chosen = pick_mutants(found, limit)
    per_run = max(60, int(seconds * 5) + 10) if args.timeout is None else args.timeout
    results, logs = [], []
    if chosen:
        with Journal(root) as journal:
            for cand in chosen:
                journal.write(cand["file"], apply_mutant(root, cand))
                m_code, m_out, m_seconds = execute(root, command, per_run)
                journal.put_back(cand["file"])
                if m_code == 0:
                    outcome = "survived"
                elif m_code in (127,) or setup_failure(m_code, m_out):
                    outcome = "invalid"
                else:
                    outcome = "killed"  # a timeout counts as caught: the break made the code hang
                results.append(
                    {**{k: cand[k] for k in ("file", "line", "column", "group", "old", "new")}, "outcome": outcome, "exit": m_code, "seconds": m_seconds}
                )
                logs.append(
                    f"### {cand['file']}:{cand['line']} {cand['old']} -> {cand['new']}: {outcome} (exit {m_code})\n"
                    + "\n".join(m_out.rstrip().splitlines()[-40:])
                )
    after = snapshot_tree(root)
    if after != tree:
        die("the files are not as they were after the mutation run. Check git diff before going on")
    valid = [r for r in results if r["outcome"] != "invalid"]
    killed = sum(r["outcome"] == "killed" for r in valid)
    score = round(killed / len(valid), 3) if valid else None
    entry = {
        "kind": "mutation",
        "auto": True,
        "command": command,
        "exit": 1 if killed else 0,
        "seconds": seconds,
        "tree": tree,
        "source": source_paths,
        "candidates": len(found),
        "limit": limit,
        "tried": len(results),
        "mutants": len(valid),
        "invalid": len(results) - len(valid),
        "killed": killed,
        "score": score,
        "survived": [f"{r['file']}:{r['line']} {r['old']} -> {r['new']}" for r in valid if r["outcome"] == "survived"],
        "setup_error": False,
        "changed_files": False,
    }
    number = _record(root, entry, "\n\n".join(logs) or "no mutants\n")
    print(
        f"[proof {number}] mutation: {len(found)} candidate break(s) on changed lines, {len(results)} tried, "
        f"{killed} caught, {len(valid) - killed} survived, {len(results) - len(valid)} did not load"
    )
    for line in entry["survived"]:
        print(f"  survived: {line}")
    if not source_paths:
        print("[proof] the change edits no source file, so there is nothing to break")
    elif not found:
        print(
            "[proof] no operator to break on the changed lines: flip the most important new condition by hand and run "
            "flow run --kind mutation --keep-going -- <the locked test command>"
        )
    elif score is not None:
        print(f"[proof] mutation score {score:.0%}, the setting asks for {cfg['mutation_score']:.0%}")
    raise SystemExit(0)


# --- verify -----------------------------------------------------------------------------------------------------------


def verify_commands(root, cfg):
    """The commands to rerun: the ones locked at flow start, or the committed 'commands' setting (as in CI)."""
    configured = dict(cfg.get("commands") or {})
    commands = {}
    if (root / ".flow/brief.json").is_file():
        commands = locked_commands(root, load(root, "brief.json", {}))
    # the committed settings win for every kind they name: they are what CI runs
    return {**commands, **configured} if commands else configured


def cmd_verify(args):
    """Rerun every locked check on the committed code and judge the output afresh. Inside a flow it adds the result to
    the signed proof (kind "verify"), so the PR gate can ask for a pass on the commit it judges.

    Local proof files can be forged by a determined agent with shell access; this reruns the real commands, so the
    user, a reviewer or CI can check the claim without trusting any file flow wrote."""
    root = repo_root()
    cfg = settings(root)
    trusted = getattr(args, "settings_from", "")
    if trusted:
        # CI on a pull request: the branch under review may have weakened its own checks, so take them from the base
        text = git("show", f"{trusted}:.triplepstack/settings.json", cwd=root, check=False)
        if not text:
            die(f"{trusted} has no .triplepstack/settings.json, so there are no trusted checks to rerun (is that commit fetched?)")
        with tempfile.TemporaryDirectory(prefix="flow-settings-") as copy:
            (Path(copy) / ".triplepstack").mkdir()
            (Path(copy) / ".triplepstack/settings.json").write_text(text + "\n", encoding="utf-8")
            cfg = settings(Path(copy))
        print(f"checks from {trusted}'s .triplepstack/settings.json, not this commit's")
    commands = verify_commands(root, cfg)
    if args.kind:
        commands = {k: v for k, v in commands.items() if k in args.kind}
    if not commands:
        die("nothing to verify: run it inside a flow, or set 'commands' in .triplepstack/settings.json")
    if getattr(args, "json", "") and (root / ".flow").resolve() in [Path(args.json).resolve(), *Path(args.json).resolve().parents]:
        die("--json cannot write inside .flow: name a file outside it")
    for kind, command in commands.items():
        # the same rules as at flow start: settings.json can be edited after it, and verify trusts no flow file
        problem = command_problem(root, kind, command)
        if problem:
            die(problem.replace("cannot check anything", "cannot verify anything"))
    commit = git("rev-parse", "--verify", "HEAD^{commit}", cwd=root)
    dirty = git("status", "--porcelain", cwd=root, check=False)
    if dirty and not args.clean_copy:
        die(
            "there are uncommitted or untracked files, so the run would not be of the commit. Commit them, "
            "or run 'flow verify --clean-copy' to check the commit in a fresh worktree"
        )
    failed, logs, total, report = [], [], 0.0, []
    with tempfile.TemporaryDirectory(prefix="flow-verify-") as tmp:
        where = root
        if args.clean_copy:
            where = Path(tmp) / "tree"
            git("worktree", "add", "--detach", str(where), commit, cwd=root)
        try:
            for kind, command in commands.items():
                code, output, seconds = execute(where, command, args.timeout)
                total += seconds or 0
                problems = [f"exit {code}"] if code else []
                if kind == "test" and not shows_tests(output, cfg):
                    problems.append("the output shows no tests ran")
                if kind == "test" and shows_failures(output):
                    problems.append("the output reports failing tests")
                line = f"{kind}: {command} ({seconds}s) " + ("passed" if not problems else "FAILED: " + ", ".join(problems))
                print(line)
                logs.append(line + "\n" + output)
                report.append(
                    {"kind": kind, "command": command, "exit": code, "seconds": seconds, "problems": problems, "tail": output.splitlines()[-args.tail :]}
                )
                if problems:
                    failed.append(kind)
                    print("\n".join(output.splitlines()[-args.tail :]))
        finally:
            if args.clean_copy:
                subprocess.run(["git", "worktree", "remove", "--force", str(where)], cwd=root, capture_output=True)
    if trusted and (root / ".flow/brief.json").is_file():
        print("not kept in the flow's proof: --settings-from ran another commit's checks, not the ones locked at flow start")
    elif (root / ".flow/brief.json").is_file() and signing_on(root) and not args.kind:
        # Inside a flow, the result is kept (signed) so 'flow check pr' can ask for a pass on the commit it judges.
        _record(
            root,
            {
                "kind": "verify",
                "command": "flow verify",
                "exit": 1 if failed else 0,
                "seconds": round(total, 2),
                "commit": commit,
                "tree": git("rev-parse", f"{commit}^{{tree}}", cwd=root),
                "kinds": list(commands),
                "clean_copy": bool(args.clean_copy),
                "verified_by": "flow verify",
            },
            "\n\n".join(logs),
        )
    if getattr(args, "json", ""):
        result = {"verified": not failed, "commit": commit, "clean_copy": bool(args.clean_copy), "failed": failed, "checks": report}
        Path(args.json).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if failed:
        print(f"NOT VERIFIED {commit[:12]}: {', '.join(failed)} failed")
        sys.exit(1)
    print(f"VERIFIED {commit[:12]}: {', '.join(commands)} passed on the commit" + (" in a fresh worktree" if args.clean_copy else ""))
