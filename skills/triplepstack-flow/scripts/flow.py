#!/usr/bin/env python3
"""triplepstack-flow helper: detects the project, records proof, runs reviews, checks gates.

Standard library only, Python 3.9+. State lives in <repo>/.flow, which is kept out of git.
"""
import argparse
import json
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True  # keeps the skill's folder clean

from gates import GATES, cmd_check, is_noop_cmd, latest, setup_failure, weakened_tests
from git_ops import (
    DEFAULTS,
    MODES,
    NOISE_FILE,
    SEVERITIES,
    SKILL,
    STAGES,
    TEST_FILE,
    TOOLS,
    VERSION_RE,
    cached_tree,
    changed_files,
    chosen_stages,
    detect_base,
    detect_host,
    die,
    git,
    load,
    pick_stacks,
    repo_root,
    save,
    settings,
    settings_files,
    snapshot_tree,
    spots,
    state_dir,
    version,
)
from guard import install_agents, install_hooks
from review import cmd_mark, cmd_prompt, cmd_record_review, cmd_review
from tickets import cmd_ticket, read_ticket

SHELL_META = re.compile(r"[|&;><$`*?()\n]")

__all__ = ["TEST_FILE", "NOISE_FILE", "changed_files", "weakened_tests"]


def cmd_detect(args):
    root = repo_root()
    state_dir(root)
    cfg = settings(root)
    host = cfg["host"] or detect_host(root)
    stacks = pick_stacks(root, cfg)
    print("host flavor:", SKILL / f"flavors/hosts/{host}.md" if host else "unknown, ask the user: github or gitlab")
    print(
        "stack:",
        ", ".join(s.title() + ("" if SKILL in s.path.parents else f" from {s.path}") for s in stacks) + ". Run flow stack for the advice"
        if stacks
        else "none known. Use the project's own commands and tell the user no stack flavor is loaded",
    )
    print("reviewers installed:", ", ".join(c for c in TOOLS if shutil.which(c)) or "none")
    print("current branch:", git("branch", "--show-current", cwd=root) or "detached")
    print("base branch:", detect_base(root, cfg) or "unknown, ask the user")
    changed = {k: v for k, v in cfg.items() if v != DEFAULTS[k]}
    if changed:
        print("settings changed from the defaults:", json.dumps(changed))


def cmd_stack(args):
    root = repo_root()
    cfg = settings(root)
    for pair in args.version:
        name, _, ver = pair.partition("=")
        if not VERSION_RE.fullmatch(ver):
            die(f"'{pair}' must look like vue=3.5")
        cfg["versions"][name] = ver
    stacks = pick_stacks(root, cfg)
    print("\n\n".join(s.advice() for s in stacks) or "no stack flavor fits this project. Use its own commands and tell the user")


def cmd_spots(args):
    root = repo_root()
    with cached_tree():
        left, kept = spots(root, load(root, "brief.json"))
    for hit in left:
        print(f"{hit['file']}:{hit['line']} {hit['id']}: {hit['say']}")
    for hit in kept:
        print(f"{hit['file']}:{hit['line']} {hit['id']}: kept, {hit['reason']}")
    if not left + kept:
        print("no known antipattern in the changed lines")


def cmd_settings(args):
    root = repo_root()
    print(json.dumps(settings(root), indent=2))
    for path in settings_files(root):
        print(("read from " if path.exists() else "not used, no file at ") + str(path))


def cmd_doctor(args):
    """Verify local runtime, git repository, settings validity, and optional CLIs."""
    py_ver = platform.python_version()
    py_ok = sys.version_info >= (3, 9)
    print(f"triplepstack: {version()}")
    print(f"python: {py_ver} ({'ok' if py_ok else 'requires 3.9+'})")
    git_path = shutil.which("git")
    print(f"git: {'ok' if git_path else 'missing'}")
    in_repo = bool(git("rev-parse", "--show-toplevel", check=False)) if git_path else False
    if in_repo:
        root = repo_root()
        settings(root)
        print(f"repo: {root} (settings valid)")
    else:
        print("repo: not inside a git repository")
    for label, cmds in (("pr hosts", ("gh", "glab")), ("jira cli", ("acli",)), ("reviewers", TOOLS)):
        found = [c for c in cmds if shutil.which(c)]
        print(f"{label}: {', '.join(found) if found else 'none installed'}")
    if not py_ok or not git_path:
        sys.exit(1)


def cmd_summary(args):
    """Print concise run telemetry for the active .flow session."""
    root = repo_root()
    with cached_tree():
        brief = load(root, "brief.json")
        runs = load(root, "proof.json", [])
        fdata = load(root, "findings.json", {"reviews": [], "findings": []})
        tree = snapshot_tree(root)
        stages = chosen_stages(brief)
    print(f"goal: {brief.get('goal') or '(none)'}")
    print(f"kind: {brief.get('kind', 'feature')} ({brief.get('size', 'full')}), stages: {', '.join(stages)}")
    if runs:
        passing = sum(1 for r in runs if r.get("exit") == 0 and r.get("tree") == tree)
        print(f"proof runs: {len(runs)} total ({passing} passing on current tree)")
        seen_kinds = []
        for r in reversed(runs):
            if r["kind"] not in seen_kinds:
                seen_kinds.append(r["kind"])
                state = "current" if r.get("tree") == tree else "older"
                print(f"  latest {r['kind']}: proof {r['n']} exit {r['exit']} ({state}, {r.get('seconds', 0)}s)")
    else:
        print("proof runs: 0")
    reviews = fdata.get("reviews", [])
    findings = fdata.get("findings", [])
    rev_rounds = len({r["tree"] for r in reviews if r.get("mode") == "review"})
    aud_rounds = len({r["tree"] for r in reviews if r.get("mode") == "audit"})
    print(f"reviews: {rev_rounds} review round(s), {aud_rounds} audit round(s)")
    if findings:
        by_status = {}
        for f in findings:
            by_status[f.get("status", "open")] = by_status.get(f.get("status", "open"), 0) + 1
        counts = ", ".join(f"{k}={v}" for k, v in sorted(by_status.items()))
        print(f"findings: {len(findings)} ({counts})")
    else:
        print("findings: 0")


def cmd_install_hooks(args):
    """Install or remove optional PreToolUse guard hooks for Claude Code, Antigravity, and Codex."""
    root = repo_root() if args.scope == "project" else None
    targets = ("claude", "antigravity", "codex") if args.target == "all" else (args.target,)
    try:
        results = install_hooks(targets, scope=args.scope, root=root, dry_run=args.dry_run, uninstall=args.uninstall)
    except ValueError as error:
        die(str(error))
    action = "would remove" if args.uninstall and args.dry_run else "removed" if args.uninstall else "would write" if args.dry_run else "installed"
    for row in results:
        print(f"{action} {row['target']} guard hook -> {row['path']}")
        if args.dry_run:
            print(json.dumps(row["config"], indent=2))


def cmd_install_agents(args):
    """Install or remove the 4 bundled triplepstack subagent definitions."""
    root = repo_root() if args.scope == "project" else None
    targets = ("claude", "antigravity", "codex") if args.target == "all" else (args.target,)
    try:
        results = install_agents(targets, scope=args.scope, root=root, dry_run=args.dry_run, uninstall=args.uninstall)
    except ValueError as error:
        die(str(error))
    action = "would remove" if args.uninstall and args.dry_run else "removed" if args.uninstall else "would install" if args.dry_run else "installed"
    for row in results:
        print(f"{action} {len(row['files'])} {row['target']} subagent(s) -> {row['dir']}")
        for path in row["files"]:
            print(f"  - {path}")


WORKTREE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,48}$")


def _worktree_paths(root, name):
    if not WORKTREE_NAME.fullmatch(name or ""):
        die(f"invalid worktree name '{name}': use letters, digits, '.', '_' or '-'")
    wt_root = state_dir(root) / "worktrees"
    return wt_root / name, f"flow-wt/{name}"


def cmd_worktree(args):
    """Manage isolated git worktrees under .flow/worktrees/ for parallel Stage 4 tasks or Stage 9 visual baselines."""
    root = repo_root()
    wt_root = state_dir(root) / "worktrees"
    if args.action == "list":
        entries = sorted(p.name for p in wt_root.iterdir() if p.is_dir()) if wt_root.is_dir() else []
        if not entries:
            print("no active flow worktrees")
            return
        for name in entries:
            print(f"- {name}: {(wt_root / name).relative_to(root)} (branch flow-wt/{name})")
        return
    if args.action == "create":
        if not args.name:
            die("give a worktree name, e.g. 'flow worktree create task-a'")
        path, branch = _worktree_paths(root, args.name)
        if path.exists():
            die(f"worktree already exists at {path.relative_to(root)}")
        base = args.base or "HEAD"
        git("rev-parse", "--verify", base + "^{commit}", cwd=root)
        wt_root.mkdir(parents=True, exist_ok=True)
        git("worktree", "add", "-b", branch, str(path), base, cwd=root)
        print(f"created worktree {path.relative_to(root)} on branch {branch} from {base}")
        return
    if args.action == "merge":
        if not args.name:
            die("give a worktree name to merge")
        path, branch = _worktree_paths(root, args.name)
        if not git("rev-parse", "--verify", "--quiet", branch, cwd=root, check=False):
            die(f"no worktree branch '{branch}'")
        if path.is_dir() and git("status", "--porcelain", cwd=path, check=False):
            die(f"worktree {path.relative_to(root)} has uncommitted changes; commit them inside the worktree before merging")
        merged = subprocess.run(
            ["git", "merge", "--no-ff", "--no-edit", branch],
            cwd=root, capture_output=True, text=True, errors="replace",
        )
        if merged.returncode:
            die(f"merge conflict merging {branch}: resolve conflicts or run 'git merge --abort'\n{merged.stdout}{merged.stderr}".strip())
        print(f"merged {branch} into {git('branch', '--show-current', cwd=root) or 'HEAD'}")
        return
    if args.action == "clean":
        names = [args.name] if args.name else (sorted(p.name for p in wt_root.iterdir() if p.is_dir()) if wt_root.is_dir() else [])
        if not names:
            print("no flow worktrees to clean")
            return
        for name in names:
            path, branch = _worktree_paths(root, name)
            if path.exists():
                rm = subprocess.run(["git", "worktree", "remove", "--force", str(path)], cwd=root, capture_output=True, text=True)
                if rm.returncode:
                    die(f"could not remove worktree {name}: {rm.stderr.strip()}")
            if git("rev-parse", "--verify", "--quiet", branch, cwd=root, check=False):
                git("branch", "-D", branch, cwd=root, check=False)
            print(f"cleaned worktree {name}")


_COMPOUND_SECRET = re.compile(
    r"(?i)(?:pass(?:word|wd)?|secret|token|api[_-]?key|private[_-]?key)\s*[:=]\s*['\"]?[^\s'\"]{6,}"
    r"|AKIA[0-9A-Z]{12,}|\b(?:sk|pk|rk)_live_\w+|-----BEGIN\s+[A-Z ]*PRIVATE KEY-----"
)


def _scrub(text):
    return _COMPOUND_SECRET.sub("[REDACTED]", str(text or ""))


def cmd_compound(args):
    """Distill lessons, root causes, threats, and fixed findings from the active .flow session for institutional memory."""
    root = repo_root()
    brief = load(root, "brief.json")
    fdata = load(root, "findings.json", {"reviews": [], "findings": []})
    runs = load(root, "proof.json", [])
    today = time.strftime("%Y-%m-%d")
    goal = _scrub(brief.get("goal") or "Untitled change")
    slug = re.sub(r"[^a-z0-9]+", "-", goal.lower()).strip("-")[:48] or "solution"
    kind = brief.get("kind", "feature")
    fixed = [
        f for f in fdata.get("findings", [])
        if f.get("status") == "fixed" and f.get("severity") in ("blocker", "hard", "medium")
    ]
    threats = brief.get("threats") or []
    decisions = [c for c in brief.get("checklist", []) if c.get("status") in ("decided", "known") and c.get("answer")]
    changed = [p for p, _, _ in changed_files(root, brief) if not NOISE_FILE.search(p)]
    lines = [
        "---",
        f"date: {today}",
        f"kind: {kind}",
        f"title: {json.dumps(goal)}",
        f"risk: {json.dumps(brief.get('risk') or [])}",
        "---",
        "",
        f"# {goal}",
        "",
        "## Context & Files Touched",
        *(f"- `{p}`" for p in changed[:20]),
        "",
    ]
    if decisions:
        lines.append("## Settled Invariants & Decisions")
        for c in decisions:
            src = f" (`{c['source']}`)" if c.get("source") else ""
            lines.append(f"- **{c.get('topic')}**: {_scrub(c.get('answer'))}{src}")
        lines.append("")
    if threats:
        lines.append("## Security / Risk Mitigations")
        for t in threats:
            lines.append(f"- **{_scrub(t.get('threat'))}** — check: `{_scrub(t.get('check'))}`")
        lines.append("")
    if fixed:
        lines.append("## Review & Audit Lessons Captured")
        for f in fixed:
            lines.append(f"- **[{f.get('severity')}] `{f.get('file')}:{f.get('line')}`**: {_scrub(f.get('claim'))} — *Fix:* {_scrub(f.get('note'))}")
        lines.append("")
    repro = [r for r in runs if r.get("kind") == "repro" and r.get("exit") == 0]
    if repro:
        lines.append("## Repro & Verification Command")
        lines.append(f"- `{_scrub(repro[-1].get('command'))}`")
        lines.append("")
    lines += [
        "## Reusable Rule Candidate (for AGENTS.md / CLAUDE.md / .triplepstack/flavors/)",
        "<!-- Review with the user before keeping; delete if this was a one-off task. -->",
        f"- When touching `{changed[0] if changed else 'this area'}`, verify the invariants above before opening a PR.",
        "",
    ]
    doc = "\n".join(lines)
    if args.write:
        target = Path(args.write)
        target = target if target.is_absolute() else root / target
        resolved = target.resolve()
        if root.resolve() not in resolved.parents and resolved != root.resolve():
            die(f"--write path must stay inside the repository: {args.write}")
        resolved.parent.mkdir(parents=True, exist_ok=True)
        resolved.write_text(doc, encoding="utf-8")
        print(f"wrote compound note to {resolved.relative_to(root.resolve())}")
    else:
        print(doc, end="")
        print(f"\n# Suggested path (write only after user approval): docs/solutions/{today}-{slug}.md")


def stage_file(stage):
    return SKILL / "stages" / f"{STAGES.index(stage) + 1}-{stage}.md"


def eval_gate_safe(root, gate):
    if gate == "plan" and not (root / ".flow/plan.json").exists():
        return [".flow/plan.json is missing"]
    return list(dict.fromkeys(GATES[gate](root)))


def cmd_status(args):
    """Print current stage, completed gates, open findings, and next stage file for session resumption."""
    root = repo_root()
    if not (root / ".flow/brief.json").exists():
        print("no active flow (.flow/brief.json is missing). Run 'flow start' to begin.")
        return
    with cached_tree():
        brief = load(root, "brief.json")
        cfg = settings(root)
        stages = chosen_stages(brief)
        runs = load(root, "proof.json", [])
        findings_data = load(root, "findings.json", {"reviews": [], "findings": []})
        findings = findings_data.get("findings", [])
        reviews = findings_data.get("reviews", [])
        tree = snapshot_tree(root)

        gate_problems = {s: eval_gate_safe(root, s) for s in stages if s in GATES}
        completed_gates = [s for s in stages if s in gate_problems and not gate_problems[s]]
        pending_gates = [s for s in stages if s in gate_problems and gate_problems[s]]

        diff_exists = bool(changed_files(root, brief))
        has_review = any(r.get("mode") == "review" for r in reviews)
        has_checklist = bool(brief.get("checklist"))
        has_repro = any(r.get("kind") == "repro" for r in runs)
        needed_checks = brief.get("checks", [])
        fresh_checks = sum(
            1 for kind in needed_checks
            if (run := latest(runs, kind)) and not run["exit"] and run["tree"] == tree and not is_noop_cmd(run.get("command"))
        )
        has_check_run = any(r.get("kind") in needed_checks for r in runs)

    current_stage = None
    for stage in stages:
        if stage in gate_problems:
            if gate_problems[stage]:
                current_stage = stage
                break
        elif stage == "explore":
            done = ("refine" in completed_gates or "plan" in completed_gates or has_checklist or diff_exists
                    or has_repro or (root / ".flow/plan.json").exists())
            if not done:
                current_stage = stage
                break
        elif stage == "implement":
            done = diff_exists and ("proof" in completed_gates or has_check_run or has_review or "proof" not in stages)
            if not done:
                current_stage = stage
                break
        elif stage == "review":
            if not has_review:
                current_stage = stage
                break

    open_items = [f for f in findings if f.get("status") == "open"]
    if open_items:
        counts = ", ".join(f"{sum(f.get('severity') == sev for f in open_items)} {sev}"
                           for sev in SEVERITIES if any(f.get("severity") == sev for f in open_items))
        open_summary = f"{len(open_items)} ({counts})"
    else:
        open_summary = "0"

    tickets = [t.get("key") for t in brief.get("tickets", []) if isinstance(t, dict) and t.get("key")]
    meta = f"kind: {brief.get('kind', 'feature')} | size: {brief.get('size', 'full')} | base: {brief.get('base', '')}"
    if tickets:
        meta += f" | tickets: {', '.join(tickets)}"
    print(f"goal: {brief.get('goal', '')}")
    print(meta)
    print(f"stages: {', '.join(stages)}")
    print(f"completed gates: {', '.join(completed_gates) if completed_gates else 'none'}")
    print(f"pending gates: {', '.join(pending_gates) if pending_gates else 'none'}")
    print(f"proof: {fresh_checks}/{len(needed_checks)} required check(s) fresh on current tree")
    print(f"open findings: {open_summary}")
    if current_stage:
        stop_note = " (stop for user after this stage)" if current_stage in cfg["stops"] else ""
        print(f"current stage: {current_stage}")
        print(f"next stage file: {stage_file(current_stage)}{stop_note}")
        if current_stage in gate_problems and gate_problems[current_stage]:
            for reason in gate_problems[current_stage][:3]:
                print(f"  next to fix: {reason}")
    else:
        print("current stage: complete")
        print("next stage file: none (all chosen stages ready)")


def cmd_start(args):
    root = repo_root()
    cfg = settings(root)
    if not git("rev-parse", "--verify", "--quiet", "HEAD", cwd=root, check=False):
        die("this project has no commit yet. Ask the user for a yes to make a first one on the main branch, then start again on a work branch")
    tickets = [read_ticket(root, t, cfg) for t in args.ticket]
    if args.stages:
        names = [s.strip().lower() for s in args.stages.split(",") if s.strip()]
        stages = chosen_stages({"stages": names or die("give at least one stage")})
    else:
        stages = list(MODES[args.mode])
    base = args.base or detect_base(root, cfg) or die("cannot tell the base branch: add --base")
    git("rev-parse", "--verify", base + "^{commit}", cwd=root)
    folder = state_dir(root)
    old = [p for p in folder.iterdir() if p.is_file()]
    if old:
        archive = folder / "old" / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000000:06d}"
        archive.mkdir(parents=True)
        for path in old:
            path.rename(archive / path.name)
        print(f"kept the previous work in {archive.relative_to(root)}")
        if tickets and any(p.name == "ticket.md" for p in old):
            print("  it held a .flow/ticket.md. If that is this ticket, it was written before this start: move it back")
    size = "small" if args.mode == "small" and not args.stages else "full"
    save(root, "brief.json", {
        "stages": stages, "size": size, "kind": args.kind, "base": base, "goal": args.goal, "done_when": [], "out_of_scope": [],
        "checklist": [], "checks": args.check, "risk": args.risk, "threats": [], "performance": None, "test_changes": {},
        **({"tickets": tickets, "criteria": None, "dropped": {}} if tickets else {})})
    save(root, "baseline.json", {
        "stages": stages, "size": size, "kind": args.kind, "base": base,
        "checks": list(args.check), "risk": list(args.risk), "tickets": [t["key"] for t in tickets],
    })
    print("brief written to .flow/brief.json")
    if tickets:
        print("now do the Record part of stages/0-ticket.md: write .flow/ticket.md and fill 'criteria' in the brief")
    for stage in stages:
        stop = ", then stop for the user" if stage in cfg["stops"] else ""
        print(f"- {stage}: {SKILL / 'stages' / (str(STAGES.index(stage) + 1) + '-' + stage + '.md')}{stop}")


def cmd_run(args):
    root = repo_root()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        die("give a command after --")
    use_shell = len(command) == 1 and bool(SHELL_META.search(command[0]))
    if use_shell:
        argv = command[0]
    elif len(command) == 1:
        try:
            argv = shlex.split(command[0])
        except ValueError as error:
            die(f"cannot parse command: {error}")
    else:
        argv = command
    if not argv:
        die("give a command after --")
    display = command[0] if len(command) == 1 else " ".join(command)
    tree = snapshot_tree(root)
    # A stale Python cache can hide an edit made within the same second.
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    started = time.time()
    try:
        done = subprocess.run(argv, shell=use_shell, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors="replace", timeout=args.timeout)
        code, output = done.returncode, done.stdout
    except FileNotFoundError:
        missing = argv.split()[0] if isinstance(argv, str) else argv[0]
        code, output = 127, f"command not found: {missing}"
    except subprocess.TimeoutExpired as error:
        partial = error.stdout or b""
        code, output = 124, (partial.decode(errors="replace") if isinstance(partial, bytes) else partial) + "\ntimed out"
    seconds = round(time.time() - started, 2)
    runs = load(root, "proof.json", [])
    number = len(runs) + 1
    log = state_dir(root) / f"proof-{number:03d}-{args.kind}.log"
    log.write_text(output, encoding="utf-8")
    changed = snapshot_tree(root) != tree
    setup = setup_failure(code, output)
    runs.append({
        "n": number, "kind": args.kind, "command": display, "exit": code, "seconds": seconds,
        "tree": tree, "log": log.name, "value": args.value, "changed_files": changed, "setup_error": setup,
    })
    save(root, "proof.json", runs)
    lines = output.rstrip().splitlines()
    print("\n".join(lines[-args.tail:]))
    print(f"\n[proof {number}] {args.kind}: exit {code} in {seconds}s, full log .flow/{log.name}")
    if changed:
        print("[proof] this command changed files, so earlier proof is out of date")
    if setup:
        print("[proof] it failed before testing anything (no tests collected, or an import or compile error), "
              "so it does not count as a repro or a caught mutation")
    sys.exit(0 if args.keep_going else min(code, 125) if code > 0 else 1 if code else 0)


def main():
    parser = argparse.ArgumentParser(prog="flow.py", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="name", required=True)
    commands.add_parser("detect", help="find the host, stack and reviewers").set_defaults(run=cmd_detect)
    stacks = commands.add_parser("stack", help="advice for the languages and frameworks here, for the versions they use")
    stacks.add_argument("--version", action="append", default=[], metavar="NAME=VERSION", help="use this version instead, such as vue=3.5")
    stacks.set_defaults(run=cmd_stack)
    commands.add_parser("spots", help="advisory antipattern scan on the changed lines").set_defaults(run=cmd_spots)
    commands.add_parser("version", help="the version of this skill").set_defaults(run=lambda args: print(f"triplepstack {version()}"))
    commands.add_parser("settings", help="show the settings in use and where they come from").set_defaults(run=cmd_settings)
    commands.add_parser("doctor", help="check local runtime, git, settings, and optional CLIs").set_defaults(run=cmd_doctor)
    commands.add_parser("status", help="show current stage, completed gates, open findings and next stage file").set_defaults(run=cmd_status)
    commands.add_parser("summary", help="show concise run telemetry for the active .flow session").set_defaults(run=cmd_summary)
    hooks = commands.add_parser("install-hooks", help="install or remove optional PreToolUse guard hooks for Claude Code, Antigravity, or Codex")
    hooks.add_argument("--target", choices=("claude", "antigravity", "codex", "all"), default="all")
    hooks.add_argument("--scope", choices=("project", "user"), default="project")
    hooks.add_argument("--dry-run", action="store_true", help="preview merged hook config without writing files")
    hooks.add_argument("--uninstall", action="store_true", help="remove triplepstack guard hook entries")
    hooks.set_defaults(run=cmd_install_hooks)
    agents_cmd = commands.add_parser("install-agents", help="install or remove the 4 bundled triplepstack subagent definitions")
    agents_cmd.add_argument("--target", choices=("claude", "antigravity", "codex", "all"), default="claude")
    agents_cmd.add_argument("--scope", choices=("project", "user"), default="project")
    agents_cmd.add_argument("--dry-run", action="store_true", help="preview subagent installs without writing files")
    agents_cmd.add_argument("--uninstall", action="store_true", help="remove triplepstack subagent files")
    agents_cmd.set_defaults(run=cmd_install_agents)
    wt = commands.add_parser("worktree", help="manage isolated git worktrees under .flow/worktrees/")
    wt.add_argument("action", choices=("create", "merge", "clean", "list"))
    wt.add_argument("name", nargs="?", default="", help="worktree name (e.g. task-a or visual-base)")
    wt.add_argument("--base", default="", help="base branch or commit for create (default: HEAD)")
    wt.set_defaults(run=cmd_worktree)
    comp = commands.add_parser("compound", help="distill finished flow lessons into a Markdown note for institutional memory")
    comp.add_argument("--write", default="", help="write the compound note to a repo-relative file after user approval")
    comp.set_defaults(run=cmd_compound)
    ticket = commands.add_parser("ticket", help="recognise a Jira, Linear or GitHub ticket and say how to read it")
    ticket.add_argument("ticket", nargs="+", help="a key such as ABC-123 or '#12', or a link")
    ticket.set_defaults(run=cmd_ticket)
    start = commands.add_parser("start", help="begin a piece of work and list its stages")
    start.add_argument("--goal", required=True, help="one sentence")
    start.add_argument("--ticket", action="append", default=[], help="key or link. Repeat it for several")
    start.add_argument("--mode", choices=MODES, default="full")
    start.add_argument("--stages", help="any stages, comma separated, instead of a mode: " + ",".join(STAGES))
    start.add_argument("--kind", choices=("feature", "bug", "refactor"), default="feature")
    start.add_argument("--base", help="branch or commit the work starts from")
    start.add_argument("--check", action="append", default=[], help="a kind of check this project has, such as test. Repeat it")
    start.add_argument("--risk", action="append", default=[], help="a risk from SKILL.md. Repeat it")
    start.set_defaults(run=cmd_start)
    run = commands.add_parser("run", help="run a command and record the real result")
    run.add_argument("--kind", required=True, help="lint, types, test, build, e2e, repro, perf-before, perf-after, mutation")
    run.add_argument("--value", type=float, help="measured number for a perf run")
    run.add_argument("--timeout", type=int, default=1800)
    run.add_argument("--tail", type=int, default=30, help="lines of output to show")
    run.add_argument("--keep-going", action="store_true", help="exit 0 even if the command fails, for expected failures")
    run.add_argument("command", nargs=argparse.REMAINDER)
    run.set_defaults(run=cmd_run)
    review = commands.add_parser("review", help="get a read-only review from another provider in an isolated snapshot")
    review.add_argument("reviewer", choices=TOOLS)
    review.add_argument("--mode", choices=("review", "audit"), default="review")
    review.add_argument("--flavor", action="append", default=[], help="stack flavor file to include")
    review.add_argument("--timeout", type=int, default=1200)
    review.set_defaults(run=cmd_review)
    prompt = commands.add_parser("prompt", help="write the reviewer or auditor prompt (guide, goal, schema, filtered diff) for a fresh subagent")
    prompt.add_argument("mode", choices=("review", "audit"))
    prompt.add_argument("--flavor", action="append", default=[], help="stack flavor file to include")
    prompt.set_defaults(run=cmd_prompt)
    rec = commands.add_parser("record-review", help="record a fresh subagent review/audit JSON payload")
    rec.add_argument("--reviewer", default="subagent", help="reviewer label (e.g. subagent, claude, codex)")
    rec.add_argument("--mode", choices=("review", "audit"), default="review")
    rec.add_argument("--file", default="", help="path to JSON file (default: read stdin)")
    rec.set_defaults(run=cmd_record_review)
    mark = commands.add_parser("mark", help="update a finding's status and proof note")
    mark.add_argument("id", help="finding id such as F1")
    mark.add_argument("status", choices=("fixed", "rejected", "skipped"))
    mark.add_argument("--note", required=True, help="how the fix or rejection was proven")
    mark.set_defaults(run=cmd_mark)
    check = commands.add_parser("check", help="check a gate")
    check.add_argument("gate", choices=GATES)
    check.set_defaults(run=cmd_check)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # agents often pipe this into head
    main()
