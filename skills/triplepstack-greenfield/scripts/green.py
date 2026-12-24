#!/usr/bin/env python3
"""greenfield helper: checks the map of flows and stories, and creates each issue only once.

Standard library only, Python 3.9+. State lives in .greenfield, which hides itself from git.
"""

import argparse
import json
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keeps the skill's folder clean
from issues import Export, build_order, write

MAIN_STORIES = 12
VAGUE = re.compile(r"\b(fast|quick(?:ly)?|eas(?:y|ily)|simple|intuitive|user.friendly|modern|robust|secure|scalable|nice|properly|correctly|etc)\b", re.I)


def die(message):
    sys.exit(f"green: {message}")


def folder():
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip() if shutil.which("git") else ""
    path = Path(top or ".") / ".greenfield"
    path.mkdir(exist_ok=True)
    (path / ".gitignore").write_text("*\n")
    return path


def read(name, default):
    path = folder() / name
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        die(f".greenfield/{name} is not valid JSON: {error}")


def load_map():
    data = read("map.json", None)
    if data is None:
        die("there is no map yet. Start the interview, and read map.md before the first save")
    return data


# --- checks -------------------------------------------------------------------


def said(value):
    return bool(str(value or "").strip())


def check(data):
    """What must be fixed before the stories can leave, and what the user should hear."""
    problems, notes = [], []
    for field, ask in (("name", "a name"), ("problem", "the problem it solves"), ("result", "what is different once it works")):
        if not said(data.get(field)):
            problems.append(f"the map has no '{field}': ask for {ask}")
    people, flows, stories = data.get("people", []), data.get("flows", []), data.get("stories", [])
    for kind, items in (("people", people), ("flows", flows), ("stories", stories)):
        ids = [item.get("id") for item in items]
        if not items:
            problems.append(f"the map has no {kind} yet")
        if len(set(ids)) != len(ids) or not all(map(said, ids)):
            return problems + [f"every one of the {kind} needs its own id"], notes
    person = {p["id"] for p in people}
    first = [f for f in flows if f.get("when") == "first"]
    if flows and not first:
        problems.append("no flow is marked for the first version: ask which one it cannot live without")
    known = {s["id"] for s in stories}
    for flow in flows:
        name = f"flow {flow['id']} ({flow.get('name') or 'no name'})"
        if flow.get("when") not in ("first", "later"):
            problems.append(f"{name}: 'when' is first or later")
        if flow not in first:
            continue
        if flow.get("who") not in person:
            problems.append(f"{name}: 'who' is not one of the people")
        missing = [part for part in ("name", "starts", "steps", "ends", "goes_wrong") if not flow.get(part)]
        if missing:
            problems.append(f"{name} is missing: {', '.join(missing)}")
        if flow.get("confirmed") is not True:
            problems.append(f"{name}: play it back and ask the user what is wrong or missing")
        for bad in flow.get("goes_wrong", []):
            if not said(bad.get("case")) or not said(bad.get("then")):
                problems.append(f"{name}: say what goes wrong and what happens then")
            elif bad.get("story") == "later":
                notes.append(f"left for later: {bad['case']}")
            elif bad.get("story") not in known:
                problems.append(f"{name}: no story handles '{bad['case']}'")
        if stories and not any(s.get("flow") == flow["id"] for s in stories):
            problems.append(f"{name} has no story")
    for story in stories:
        name = f"story {story['id']} ({story.get('title') or 'no title'})"
        missing = [part for part in ("title", "want", "so") if not said(story.get(part))]
        if missing:
            problems.append(f"{name} is missing: {', '.join(missing)}")
        if not any(map(said, story.get("criteria", []))):
            problems.append(f"{name} has no criteria: how would someone see that it works?")
        if story.get("flow") not in {f["id"] for f in first}:
            problems.append(f"{name}: 'flow' is not a first-version flow. Move the story to not_now, or the flow to first")
        if story.get("who") not in person:
            problems.append(f"{name}: 'who' is not one of the people")
        for need in story.get("needs", []):
            if need not in known:
                problems.append(f"{name} needs {need}, which does not exist")
        for text in story.get("criteria", []):
            word = VAGUE.search(str(text))
            if word:
                notes.append(f"{story['id']}: '{word.group(0)}' can mean many things. Ask for a number or an example: {text}")
    titles = [str(s.get("title")).strip().lower() for s in stories]
    for title in sorted({t for t in titles if titles.count(t) > 1}):
        problems.append(f"two stories have the title '{title}'")
    circle = build_order(stories)[1] if not any("which does not exist" in p for p in problems) else []
    if circle:
        problems.append(f"these stories wait for each other: {', '.join(circle)}")
    if len(stories) > MAIN_STORIES:
        notes.append(f"{len(stories)} stories is a lot for the main ones. Ask which can wait")
    for item in data.get("unsure", []):
        if said(item.get("story")) and item["story"] not in known:
            problems.append(f"unsure: '{item.get('question')}' points to {item['story']}, which does not exist")
        guess = f"guessing {item['guess']}" if said(item.get("guess")) else "no answer yet"
        notes.append(f"unsure ({item.get('story') or 'whole product'}): {item.get('question')} ({guess})")
    return problems, notes


def cmd_check(args):
    problems, notes = check(load_map())
    for note in notes:
        print("note:", note)
    print("NOT READY" if problems else "READY")
    for problem in problems:
        print("-", problem)
    sys.exit(bool(problems))


# --- text ---------------------------------------------------------------------


def body(data, story, keys, plain=False):
    """The text of one issue. 'plain' is for places that show markdown signs as they are."""
    head = (lambda t: f"\n{t}\n") if plain else (lambda t: f"\n## {t}\n")
    strong = (lambda t: t) if plain else (lambda t: f"**{t}**")
    flow = next(f for f in data["flows"] if f["id"] == story["flow"])
    who = next(p["name"] for p in data["people"] if p["id"] == story["who"])
    lines = [f"As {strong(who)}, I want {story['want']}, so that {story['so']}."]
    lines += [head("Acceptance criteria")]
    bad = [f"If {b['case']}: {b['then']}" for f in data["flows"] for b in f.get("goes_wrong", []) if b.get("story") == story["id"]]
    lines += [f"- AC{n}: {text}" for n, text in enumerate([c for c in story["criteria"] if said(c)] + bad, 1)]
    lines += [head(f"The whole flow: {flow['name']}"), f"Starts: {flow['starts']}", ""]
    lines += [f"{n}. {step}" for n, step in enumerate(flow["steps"], 1)] + ["", f"Ends: {flow['ends']}"]
    unsure = [u for u in data.get("unsure", []) if u.get("story") == story["id"]]
    if unsure:
        lines += [head("Not decided yet")]
        lines += [f"- {u['question']}" + (f" Working guess: {u['guess']}" if said(u.get("guess")) else "") for u in unsure]
    if story.get("needs"):
        lines += [head("Needs first"), ", ".join(keys.get(n, n) for n in story["needs"])]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def cmd_show(args):
    data = load_map()
    problems, _ = check(data)
    if problems:
        die("the map is not ready. Run check first")
    order = build_order(data["stories"])[0]
    text = [f"# {data['name']}", "", f"**Problem:** {data['problem']}", "", f"**Result:** {data['result']}", ""]
    for title, items in (("Limits", data.get("limits")), ("Not now", data.get("not_now"))):
        if items:
            text += [f"**{title}:**", ""] + [f"- {i}" for i in items] + [""]
    for story in order:
        text += [f"# {story['id']}. {story['title']}", "", body(data, story, {})]
    write(folder() / "stories.md", "\n".join(text))
    listing(data, order)
    print("full text: .greenfield/stories.md")


def listing(data, order, made=None):
    names = {f["id"]: f["name"] for f in data["flows"]}
    for number, story in enumerate(order, 1):
        needs = f", after {', '.join(story['needs'])}" if story.get("needs") else ""
        done = f" [already created: {made[story['id']]['key']}]" if made and story["id"] in made else ""
        print(f"{number}. {story['id']} {story['title']} ({names[story['flow']]}{needs}){done}")


# --- export -------------------------------------------------------------------


class Stories:
    """What issues.py needs to know to export the stories."""

    prog, word, folder = "green", "stories", staticmethod(folder)

    def ready(self):
        data = load_map()
        problems, notes = check(data)
        if problems:
            die("the map is not ready. Run check first")
        return data, notes

    def options(self, args):
        return {"parent": args.parent}

    def items(self, data, now):
        return build_order(data["stories"])[0]

    def text(self, data, item, keys, now, plain):
        return body(data, item, keys, plain)

    def listing(self, data, items, made):
        listing(data, items, made)

    def kind(self, item, now):
        return now["type"] or {"jira": "Story", "azure": "User Story"}.get(now["to"], "")

    def warnings(self, data, now):
        return []


def main():
    parser = argparse.ArgumentParser(prog="green", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(required=True)
    commands.add_parser("check", help="what is missing in the map").set_defaults(run=cmd_check)
    commands.add_parser("show", help="writes stories.md and lists the stories in build order").set_defaults(run=cmd_show)
    export = Export(Stories()).add_commands(commands)
    export.add_argument("--parent", default="", help="key of an epic or issue to put them under")
    args = parser.parse_args()
    try:
        args.run(args)
    except (AttributeError, KeyError, TypeError) as error:
        die(f"the map does not have the shape of map.md ({type(error).__name__}: {error})")


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # agents often pipe this into head
    main()
