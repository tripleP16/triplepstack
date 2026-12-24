"""Ticket parsing, branch discovery, and acceptance-criteria tracking for triplepstack-flow."""

import re

from git_ops import SKILL, TICKET_KEY, detect_host, die, git, repo_root, settings, state_dir


def read_code_host_issue(root, text):
    """A GitHub or GitLab issue. One of this repository is '#12'; one of another is 'owner/repo#12' ('group/sub/project#12'
    on GitLab). GitLab links have '/-/issues/'; a bare '#12' belongs to whichever host this repository is on."""
    gitlab_link = re.fullmatch(r"https?://([^/]+)/((?:[^/]+/)+?[^/]+)/-/issues/(\d+)(?:[/?#].*)?", text)
    legacy = re.fullmatch(r"https?://([^/]+)/((?:[^/]+/)+?[^/]+)/issues/(\d+)(?:[/?#].*)?", text)
    if legacy and "gitlab" not in legacy.group(1).lower() and legacy.group(2).count("/") != 1:
        legacy = None  # GitHub links have exactly owner/repo
    link = gitlab_link or legacy
    short = re.fullmatch(r"((?:[\w.-]+/)+[\w.-]+)?#(\d+)", text)
    host = detect_host(root)
    if link:
        repo, number = link.group(2), link.group(3)
        tracker = "gitlab" if gitlab_link or "gitlab" in link.group(1).lower() else "github"
    elif short:
        repo, number = short.group(1), short.group(2)
        tracker = "gitlab" if host == "gitlab" else "github"
        if tracker == "github" and repo and repo.count("/") > 1:
            return None  # GitHub has no nested groups
    else:
        return None
    here = re.search(r"[:/]((?:[^/:]+/)+[^/]+?)(?:\.git)?/?$", git("remote", "get-url", "origin", cwd=root, check=False))
    remote = here.group(1).lower() if here else ""
    mine = not repo or bool(remote) and (remote == repo.lower() or remote.endswith("/" + repo.lower()))
    return {"key": f"#{number}" if mine else f"{repo}#{number}", "tracker": tracker, "url": text if link else ""}


AZURE_LINK = re.compile(r"https?://(?:dev\.azure\.com/[^/]+|[\w-]+\.visualstudio\.com)/[^/]+/_workitems/edit/(\d+)(?:[/?#].*)?")


def read_azure_item(text):
    """An Azure Boards work item: 'AB#123' (how Azure Repos links one from a commit or PR text) or its link."""
    short = re.fullmatch(r"AB#(\d+)", text, re.I)
    link = AZURE_LINK.fullmatch(text)
    found = short or link
    return {"key": f"AB#{found.group(1)}", "tracker": "azure", "url": text if link else ""} if found else None


def names_ticket(key, text):
    """Whether a PR text names this ticket, and not one whose key only starts the same."""
    if key.upper().startswith("AB#"):
        return re.search(rf"(?<![\w])AB#{key[3:]}(?!\d)|_workitems/edit/{key[3:]}(?!\d)", text, re.I)
    if key.startswith("#"):
        return re.search(rf"(?<![\w])(?:#|GH-){key[1:]}(?!\d)|/issues/{key[1:]}(?!\d)", text, re.I)  # /-/issues/ too
    other = re.escape(key).replace(r"\#", "#")
    link = re.escape(key.replace("#", "/issues/")) if "#" in key else other
    return re.search(rf"(?<![A-Za-z0-9])(?:{other}|{link})(?!\d)", text, re.I)


def ticket_branches(root, key):
    """Branches that look like work on this ticket."""
    number = key.rpartition("#")[2] if "#" in key else ""
    pattern = rf"(?:^|/|issue-|gh-|ab-?){number}(?:[-_]|$)" if number else rf"(?<![A-Za-z0-9]){re.escape(key)}(?!\d)"
    names = [b.strip("*+ ") for b in git("branch", "--all", cwd=root, check=False).splitlines()]
    return [name for name in names if re.search(pattern, name, re.I)]


def read_ticket(root, text, cfg):
    """Key and tracker from a ticket key or link."""
    text = text.strip().strip("<>")
    issue = read_azure_item(text) or read_code_host_issue(root, text)
    if issue:
        return issue
    if "://" in text:
        host, _, rest = text.split("://", 1)[1].partition("/")
        host = host.lower()
        linear = re.match(r"[^/]+/issue/([^/?#]+)", rest) if host in ("linear.app", "www.linear.app") else None
        jira = re.search(r"(?:^|/)browse/([^/?#]+)|[?&]selectedIssue=([^&#]+)|/issues/([^/?#]+)", rest) if not linear else None
        found = linear.group(1) if linear else next((g for g in jira.groups() if g), "") if jira else ""
        tracker = "linear" if linear else "jira" if jira else ""
    else:
        found, tracker = text, cfg["tracker"]
    if not TICKET_KEY.fullmatch(found):
        die(f"'{text}' is not a Jira, Linear, GitHub, GitLab or Azure Boards ticket. Use a key such as ABC-123, '#12' or 'AB#12', or the ticket's link")
    return {"key": found.upper(), "tracker": tracker, "url": text if "://" in text else ""}


def ticket_gaps(root, brief):
    """Every acceptance criterion of the ticket is either covered or left out on purpose."""
    if not brief.get("tickets"):
        return []
    criteria, dropped, problems = brief.get("criteria"), brief.get("dropped") or {}, []
    if not (root / ".flow/ticket.md").exists():
        problems.append("no copy of the ticket in .flow/ticket.md: read the ticket first, as stages/0-ticket.md says")
    if criteria is None:
        return problems + ["the ticket's acceptance criteria are not in the brief yet"]
    covered = set()
    for item in brief.get("done_when", []):
        source = item.get("from") if isinstance(item, dict) else None
        covered |= set(source if isinstance(source, list) else [source] if source else [])
    for name, text in criteria.items():
        if name not in covered and not str(dropped.get(name) or "").strip():
            problems.append(f"ticket criterion {name} is neither covered by done_when nor in 'dropped' with a reason: {text}")
    for name in sorted(covered - set(criteria)):
        problems.append(f"done_when points to '{name}', which is not a criterion in the ticket")
    if not brief.get("done_when"):
        problems.append("nothing says when the ticket is done: agree on done_when with the user")
    return problems


def cmd_ticket(args):
    root = repo_root()
    state_dir(root)
    cfg = settings(root)
    for text in args.ticket:
        ticket = read_ticket(root, text, cfg)
        print(f"{ticket['key']}: {ticket['tracker'] or 'tracker unknown'}")
        if ticket["tracker"]:
            print("  how to read it:", SKILL / f"flavors/trackers/{ticket['tracker']}.md")
        else:
            print("  use the tracker you are connected to. If you have both or none, ask the user: linear or jira")
        names = ticket_branches(root, ticket["key"])
        if names:
            print("  branches already exist:", ", ".join(names))
    print("then do the Read part of:", SKILL / "stages/0-ticket.md")
