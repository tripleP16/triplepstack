"""Creates issues in GitHub, Jira or Linear, each only once. Shared by green.py and mig.py.

A source says what to create. It has:
  prog, word            the command's name, and what it creates ("stories")
  folder()              where export.json lives
  ready()               (data, notes), or stops when the map is not ready
  options(args)         the options that change what is created
  items(data, now)      [{id, title, needs, under}], in build order. 'under' is the id of the parent item
  text(data, item, keys, now, plain)
  listing(data, items, made)
  kind(item, now)       the work type, or ""
  warnings(data, now)   lines for the preview
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

PLACE = {"github": r"(?:[\w.-]+/)?[\w.-]+/[\w.-]+", "jira": r"[A-Z][A-Z0-9_]+", "linear": r".*\S.*"}
KEY = {"github": r"#\d+", "jira": r"[A-Z][A-Z0-9_]+-\d+", "linear": r"[A-Z][A-Z0-9_]*-\d+"}
HOW = {"github": "use owner/repo", "jira": "use the project key, such as ABC", "linear": "use the team's name"}


def call(*command, prog="flow", cwd=None):
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
    try:
        return subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=90, env=env, cwd=cwd, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        sys.exit(f"{prog}: {command[0]} is not installed")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, 1, "", "no answer after 90 seconds")


def write(path, text):
    spare = path.with_suffix(".tmp")
    spare.write_text(text, encoding="utf-8")
    spare.replace(path)


def build_order(items):
    """Items in the order they can be built, and the ones caught in a circle."""
    left, done, order = list(items), set(), []
    while left:
        ready = next((i for i in left if set(i.get("needs", [])) <= done), None)
        if ready is None:
            return order, [i["id"] for i in left]
        left.remove(ready)
        done.add(ready["id"])
        order.append(ready)
    return order, []


def jira_key_from_output(stdout, project_key, parent=""):
    """Extract the newly created Jira key from acli --json output, falling back to regex."""
    pattern = re.compile(rf"^{re.escape(project_key)}-\d+$")

    def walk(obj):
        if isinstance(obj, dict):
            key = obj.get("key")
            if isinstance(key, str) and pattern.fullmatch(key) and key != parent:
                return key
            for nested in ("issue", "workitem", "data"):
                if nested in obj:
                    found = walk(obj[nested])
                    if found:
                        return found
            for value in obj.values():
                if isinstance(value, (dict, list)):
                    found = walk(value)
                    if found:
                        return found
        elif isinstance(obj, list):
            for item in obj:
                found = walk(item)
                if found:
                    return found
        return None

    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError:
        parsed = None
    if parsed is not None:
        key = walk(parsed)
        if key:
            return key
    found = [k for k in re.findall(rf"\b{re.escape(project_key)}-\d+\b", stdout) if k != parent]
    return found[0] if found else None


class Export:
    def __init__(self, source):
        self.source = source
        self._gh_help = None

    def die(self, message):
        sys.exit(f"{self.source.prog}: {message}")

    def load(self):
        path = self.source.folder() / "export.json"
        if not path.exists():
            return {"places": {}}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            self.die(f"{path.parent.name}/export.json is not valid JSON: {error}")

    def save(self, state):
        write(self.source.folder() / "export.json", json.dumps(state, indent=2) + "\n")

    def code(self, data, items, now):
        """Changes whenever anything the user would agree to changes."""
        options = {k: v for k, v in now.items() if k not in ("code", "agreed")}
        texts = [[i["id"], i["title"], self.source.text(data, i, {}, now, False)] for i in items]
        return hashlib.sha256(json.dumps([options, texts], sort_keys=True).encode()).hexdigest()[:6]

    def say_visibility(self, now, visibility):
        """Security findings never go to a public repository, whichever way the issues are created."""
        public = visibility == "PUBLIC"
        if public and now.get("security"):
            self.die(f"{now['where']} is public: security findings cannot go there")
        print(f"{now['where']} is {visibility.lower()}" + (f": anyone can read these {self.source.word}" if public else ""))

    def look_at_connector_github(self, now):
        """A connector creates the issues, but gh can still tell whether the repository is public."""
        where = now["where"]
        seen = call("gh", "repo", "view", where, "--json", "visibility", prog=self.source.prog) if shutil.which("gh") else None
        if seen is None or seen.returncode:
            why = "gh is not installed" if seen is None else seen.stderr.strip() or "gh could not open it"
            if now.get("security"):
                self.die(f"cannot check whether {where} is public ({why}), so security findings cannot go there. "
                         "Sign in to gh with access to it, or leave out --with-security")
            print(f"could not check whether {where} is public ({why}): tell the user that in a public repository "
                  f"anyone can read these {self.source.word}")
            return
        self.say_visibility(now, json.loads(seen.stdout)["visibility"])

    def look_at_github(self, now, made, items):
        """Stops for the things that would make a mess: no access, issues turned off, titles that exist."""
        where, prog = now["where"], self.source.prog
        seen = call("gh", "repo", "view", where, "--json", "visibility,hasIssuesEnabled", prog=prog)
        if seen.returncode:
            self.die(f"cannot open {where} on GitHub: {seen.stderr.strip()}")
        repo = json.loads(seen.stdout)
        if not repo["hasIssuesEnabled"]:
            self.die(f"{where} has issues turned off")
        self.say_visibility(now, repo["visibility"])
        listed = call("gh", "issue", "list", "--repo", where, "--state", "all", "--limit", "1000", "--json", "number,title", prog=prog)
        if listed.returncode:
            self.die(f"cannot list the issues in {where}: {listed.stderr.strip()}")
        there = {i["title"].strip().lower(): i["number"] for i in json.loads(listed.stdout)}
        twins = [(i, there[i["title"].strip().lower()]) for i in items if i["id"] not in made and i["title"].strip().lower() in there]
        lines = [f"- {i['id']} '{i['title']}' is already there as #{n}. If it is the same one: {prog} made {i['id']} \"#{n}\"" for i, n in twins]
        return f"some {self.source.word} already exist, so nothing was created:\n" + "\n".join(lines) if twins else ""

    def parent(self, item, keys, now):
        return keys.get(item.get("under"), "") or now.get("parent", "")

    def create(self, now, data, item, keys):
        """Makes one issue with gh or acli and returns its key and link."""
        prog, kind, parent = self.source.prog, self.source.kind(item, now), self.parent(item, keys, now)
        file = self.source.folder() / "issue.txt"
        file.write_text(self.source.text(data, item, keys, now, now["to"] == "jira"), encoding="utf-8")
        options = (["--type", kind] if kind else []) + [part for label in now["label"] for part in ("--label", label)]
        try:
            if now["to"] == "github":
                if self._gh_help is None:
                    self._gh_help = call("gh", "issue", "create", "--help", prog=prog).stdout
                able = self._gh_help
                needs = [keys[n].lstrip("#") for n in item.get("needs", [])]
                options += ["--parent", parent.lstrip("#")] if parent and (now.get("parent") or "--parent" in able) else []
                options += ["--blocked-by", ",".join(needs)] if needs and "--blocked-by" in able else []
                done = call("gh", "issue", "create", "--repo", now["where"], "--title", item["title"], "--body-file", str(file), *options, prog=prog)
                found = re.search(r"https?://\S+/issues/(\d+)", done.stdout)
                result = {"key": "#" + found.group(1), "url": found.group(0)} if found else None
            else:
                options += ["--parent", parent] if parent else []
                done = call("acli", "jira", "workitem", "create", "--project", now["where"], "--summary", item["title"],
                            "--description-file", str(file), *options, "--json", prog=prog)
                key = jira_key_from_output(done.stdout, now["where"], parent)
                result = {"key": key, "url": ""} if key else None
        finally:
            try:
                file.unlink()
            except OSError:
                pass
        if done.returncode or not result:
            self.die(f"{item['id']} was not confirmed: {(done.stderr or done.stdout).strip()}\n"
                     f"Look in {now['where']} first. If it is there: {prog} made {item['id']} <its key>. Then run the same command again to go on.")
        return result

    def finish(self, state, items):
        made = state["places"][state["now"]["place"]]
        print("all created, in build order:")
        for item in items:
            print(f"- {made[item['id']]['key']} {item['title']} {made[item['id']]['url']}".rstrip())
        links = [(need, item["id"]) for item in items for need in item.get("needs", [])]
        if links and state["now"]["to"] == "jira":
            print("links still to add:")
            for need, item in links:
                print(f"- {made[need]['key']} blocks {made[item]['key']}")

    def hand_over(self, state, data, items):
        """For connectors: prints the next issue for the agent to create."""
        now, made = state["now"], state["places"][state["now"]["place"]]
        item = next((i for i in items if i["id"] not in made), None)
        if not item:
            return self.finish(state, items)
        keys = {k: v["key"] for k, v in made.items()}
        print(f"create this one in {now['to']}, {now['where']}")
        print("title:", item["title"])
        for name, value in (("type", self.source.kind(item, now)), ("label", ", ".join(now["label"])), ("parent", self.parent(item, keys, now)),
                            ("blocked by", ", ".join(keys[n] for n in item.get("needs", [])))):
            if value:
                print(f"{name}: {value}")
        print("text:\n-----")
        print(self.source.text(data, item, keys, now, False), end="")
        print(f"-----\nthen run: {self.source.prog} made {item['id']} <key> <link>")

    def export(self, args):
        data, notes = self.source.ready()
        if not re.fullmatch(PLACE[args.to], args.where):
            self.die(f"'{args.where}' is not a place in {args.to}: {HOW[args.to]}")
        tool = {"github": "gh", "jira": "acli"}.get(args.to)
        by = args.by or ("command" if tool and shutil.which(tool) else "connector")
        if by == "command" and not tool:
            self.die("Linear has no command here: use its connector")
        place, state = f"{args.to}:{args.where}", self.load()
        made = state["places"].setdefault(place, {})
        now = {"to": args.to, "where": args.where, "place": place, "by": by, "type": args.type, "label": args.label, **self.source.options(args)}
        items = self.source.items(data, now)
        code = self.code(data, items, now)
        state["now"] = {**now, "code": code, "agreed": False}
        twins = ""
        if args.to == "github" and by == "command":
            twins = self.look_at_github(now, made, items)
        elif args.to == "github":
            self.look_at_connector_github(now)
        if args.go and args.go != code:
            self.die(f"this is not what the user agreed to: the {self.source.word}, the place or the options changed. Run it without --go and ask again")
        if twins:
            self.save(state)
            self.die(twins)
        left = [i for i in items if i["id"] not in made]
        if not args.go:
            self.save(state)
            print(f"{len(left)} to create in {args.to}, {args.where}:")
            self.source.listing(data, items, made)
            others = [p for p, there in state["places"].items() if there and p != place]
            if others:
                print("note: also exported before to", ", ".join(others))
            for note in self.source.warnings(data, now) + notes:
                print("note:", note)
            print(f"nothing was created. After the user says yes, run the same command with --go {code}")
            return
        state["now"]["agreed"] = True
        self.save(state)
        if by == "connector":
            return self.hand_over(state, data, items)
        for item in left:
            made[item["id"]] = self.create(now, data, item, {k: v["key"] for k, v in made.items()})
            self.save(state)
            print(f"created {made[item['id']]['key']} for {item['id']}")
        self.finish(state, items)

    def made(self, args):
        data, _ = self.source.ready()
        state = self.load()
        now = state.get("now") or self.die("nothing is being exported: run export first")
        items = self.source.items(data, now)
        if args.item not in {i["id"] for i in items}:
            self.die(f"there is no {args.item} in this export")
        if not re.fullmatch(KEY[now["to"]], args.key):
            self.die(f"'{args.key}' is not a {now['to']} key")
        made = state["places"][now["place"]]
        taken = next((i for i, m in made.items() if m["key"] == args.key and i != args.item), None)
        if taken:
            self.die(f"{args.key} is already the key of {taken}")
        made[args.item] = {"key": args.key, "url": args.url}
        self.save(state)
        print(f"noted: {args.item} is {args.key}")
        if now["by"] == "connector" and now["agreed"]:
            if now["code"] != self.code(data, items, now):
                self.die(f"the {self.source.word} changed after the user agreed. Run export again and ask")
            self.hand_over(state, data, items)

    def add_commands(self, commands):
        """Adds 'export' and 'made', and returns the parser of 'export' for more options."""
        export = commands.add_parser("export", help="previews the issues, and creates them with --go")
        export.add_argument("--to", required=True, choices=sorted(PLACE))
        export.add_argument("--where", required=True, help="owner/repo, project key or team name")
        export.add_argument("--by", choices=("command", "connector"), help="how to create them. Default: command if it is installed")
        export.add_argument("--type", default="", help="work type, such as Story or Task")
        export.add_argument("--label", action="append", default=[])
        export.add_argument("--go", metavar="CODE", help="the code from the preview, once the user has said yes")
        export.set_defaults(run=self.export)
        made = commands.add_parser("made", help="notes the key of an issue that exists now")
        made.add_argument("item")
        made.add_argument("key")
        made.add_argument("url", nargs="?", default="")
        made.set_defaults(run=self.made)
        return export
