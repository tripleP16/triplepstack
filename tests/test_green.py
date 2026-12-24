import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills/triplepstack-greenfield"
GREEN = str(SKILL / "scripts/green.py")
MAPMD = SKILL / "map.md"
# The help of two real versions of gh, so that the stand-in below refuses options that do not exist.
NEW, OLD = (str(Path(__file__).parent / f"data/gh-{v}-help.txt") for v in ("2.99", "2.89"))
FAKE = (
    """#!%s
import json,os,re,subprocess,sys
a=sys.argv[1:]; d=os.environ["FAKE"]; real=open(os.environ["REALGH"]).read()
helptext=next((p for p in real.split("=== ") if p.startswith(" ".join(a[:2])+chr(10))),"")
S=json.load(open(d))
def save(): json.dump(S,open(d,"w"))
if a[-1]=="--help": print(helptext); sys.exit(0)
for f in [x for x in a if x.startswith("--")]:
    if f+" " not in helptext: sys.stderr.write("unknown flag: "+f); sys.exit(1)
if a[:2]==["repo","view"]:
    if S.get("noaccess"): sys.stderr.write("Could not resolve to a Repository"); sys.exit(1)
    print(json.dumps({"visibility":S["vis"],"hasIssuesEnabled":S.get("issues",True)}))
elif a[:2]==["issue","list"]: print(json.dumps([{"number":i["n"],"title":i["title"]} for i in S["made"]]))
elif a[:2]==["issue","create"]:
    if len(S["made"])==S.get("fail_at",-1): S["fail_at"]=-1; save(); sys.stderr.write("HTTP 502"); sys.exit(1)
    g=lambda k:a[a.index(k)+1] if k in a else None
    n=S.get("start",7)+len(S["made"]); S["made"].append(dict(n=n,title=g("--title"),body=open(g("--body-file")).read(),args=a)); lost=len(S["made"])-1==S.get("lost_at",-1); save()
    if lost: sys.stderr.write("timeout"); sys.exit(1)
    print("https://github.com/%%s/issues/%%d"%%(g("--repo"),n))
"""
    % sys.executable
)
ACLI = (
    """#!%s
import json,os,sys
a=sys.argv[1:]; d=os.environ["FAKE"]; S=json.load(open(d)); g=lambda k:a[a.index(k)+1] if k in a else None
assert a[:3]==["jira","workitem","create"],a
OK={"--project","--type","--summary","--description-file","--label","--parent","--json"}
assert not [x for x in a if x.startswith("--") and x not in OK],a
S["made"].append(dict(title=g("--summary"),body=open(g("--description-file")).read(),args=a)); json.dump(S,open(d,"w"))
print(json.dumps({"fields":{"parent":{"key":g("--parent")}},"key":g("--project")+"-"+str(40+len(S["made"]))}))
"""
    % sys.executable
)
# Stands in for 'az boards work-item create'. az reads an argument that starts with @ from that file.
AZ = (
    """#!%s
import json,os,sys
a=sys.argv[1:]; d=os.environ["FAKE"]; S=json.load(open(d)); g=lambda k:a[a.index(k)+1] if k in a else None
if a[:3]==["devops","project","show"]:
    print(json.dumps({"name":g("--project"),"visibility":S.get("vis","private").lower()})); sys.exit(0)
assert a[:3]==["boards","work-item","create"],a
OK={"--org","--project","--type","--title","--description","--fields","--output"}
assert not [x for x in a if x.startswith("--") and x not in OK],a
assert g("--description").startswith("@"),a
n=100+len(S["made"]); S["made"].append(dict(title=g("--title"),body=open(g("--description")[1:]).read(),args=a)); json.dump(S,open(d,"w"))
print(json.dumps({"id":n,"fields":{"System.Title":g("--title")}}))
"""
    % sys.executable
)
# Stands in for 'glab api': project lookup, issue listing, and issue creation through the REST API.
GLAB = (
    """#!%s
import json,os,sys,urllib.parse
a=sys.argv[1:]; d=os.environ["FAKE"]; S=json.load(open(d))
assert a[0]=="api",a
def save(): json.dump(S,open(d,"w"))
pos=[x for i,x in enumerate(a[1:],1) if not x.startswith("-") and a[i-1] not in ("--method","-f","-F")]
end=pos[0]
if "--method" in a:
    f={}
    for i,x in enumerate(a):
        if x in ("-f","-F"): k,_,v=a[i+1].partition("="); f.setdefault(k,v)
    body=open(f["description"][1:]).read() if f["description"].startswith("@") else f["description"]
    n=S.get("start",7)+len(S["made"]); S["made"].append(dict(n=n,title=f["title"],body=body,args=a)); save()
    print(json.dumps({"iid":n,"web_url":"https://gitlab.com/%%s/-/issues/%%d"%%(urllib.parse.unquote(end.split("/")[1]),n)}))
elif "/issues" not in end:
    if S.get("noaccess"): sys.stderr.write("404 Project Not Found"); sys.exit(1)
    print(json.dumps({"id":42,"visibility":S["vis"].lower(),"issues_enabled":S.get("issues",True)}))
else:
    print(json.dumps([{"iid":i["n"],"title":i["title"]} for i in S["made"]]))
"""
    % sys.executable
)
EX = json.loads(re.search(r"```json\n(.*?)```", Path(MAPMD).read_text(), re.S).group(1))


def full():
    m = copy.deepcopy(EX)
    m["stories"].append(
        dict(
            id="S2",
            title="Offer the next free day",
            flow="F1",
            who="P1",
            want="to see which days are free",
            so="I pick one that works",
            criteria=["A full day cannot be picked"],
            needs=["S1"],
        )
    )
    return m


class Green(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = Path(self.t.name) / "new shop"
        self.d.mkdir()
        self.bin = Path(self.t.name) / "bin"
        self.bin.mkdir()
        self.state = Path(self.t.name) / "s.json"
        self.real = NEW
        self.world()
        os.symlink(shutil.which("git"), self.bin / "git")
        self.tool("gh", FAKE)

    def tearDown(self):
        self.t.cleanup()

    def tool(self, n, text):
        p = self.bin / n
        p.write_text(text)
        p.chmod(0o755)

    def world(self, **k):
        self.state.write_text(json.dumps({"vis": "PRIVATE", "made": [], **k}))

    def made(self):
        return json.loads(self.state.read_text())["made"]

    def run_(self, *a):
        r = subprocess.run(
            [sys.executable, GREEN, *a],
            cwd=self.d,
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": str(self.bin), "FAKE": str(self.state), "REALGH": self.real},
        )
        self.assertNotIn("Traceback", r.stderr)
        return r

    def map(self, m):
        (self.d / ".greenfield").mkdir(exist_ok=True)
        (self.d / ".greenfield/map.json").write_text(json.dumps(m))

    def bad(self, text, **change):
        m = full()
        f = change.pop("edit", None)
        m.update(change)
        f and f(m)
        self.map(m)
        r = self.run_("check")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(text, r.stdout)

    def code(self, *a):
        r = self.run_("export", *a)
        self.assertEqual(r.returncode, 0, r.stderr)
        return re.search(r"--go (\w+)", r.stdout).group(1), r.stdout

    # checks
    def test_no_map(self):
        r = self.run_("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no map yet", r.stderr)

    def test_example_in_the_docs_is_valid(self):
        self.map(full())
        r = self.run_("check")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("READY", r.stdout)
        self.assertIn("unsure (S2): How many orders fit in a day? (guessing 20)", r.stdout)

    def test_check_catches(self):
        self.bad("no 'problem'", problem=" ")
        self.bad("no people yet", people=[])
        self.bad("no stories yet", stories=[])
        self.bad("needs its own id", edit=lambda m: m["stories"][1].update(id="S1"))
        self.bad("no flow is marked", edit=lambda m: m["flows"][0].update(when="later"))
        self.bad("'when' is first or later", edit=lambda m: m["flows"].append({"id": "F2", "name": "x"}))
        self.bad("is missing: goes_wrong", edit=lambda m: m["flows"][0].update(goes_wrong=[]))
        self.bad("is missing: steps", edit=lambda m: m["flows"][0].pop("steps"))
        self.bad("play it back", edit=lambda m: m["flows"][0].update(confirmed="probably"))
        self.bad("no story handles 'the day is full'", edit=lambda m: m["flows"][0]["goes_wrong"][0].update(story="S9"))
        self.bad("say what goes wrong", edit=lambda m: m["flows"][0]["goes_wrong"][0].update(then=""))
        self.bad("flow F2 (Bake) has no story", edit=lambda m: m["flows"].append({**m["flows"][0], "id": "F2", "name": "Bake"}))
        self.bad("has no criteria", edit=lambda m: m["stories"][0].update(criteria=[" "]))
        self.bad("not a first-version flow", edit=lambda m: m["stories"][0].update(flow="F9"))
        self.bad(
            "not a first-version flow",
            edit=lambda m: (m["flows"].append({"id": "F2", "name": "Pay", "when": "later"}), m["stories"][1].update(flow="F2")),
        )
        self.bad("is missing: so", edit=lambda m: m["stories"][0].update(so=""))
        self.bad("story S1 (Order one cake and see its number): 'who' is not", edit=lambda m: m["stories"][0].update(who="P7"))
        self.bad("flow F1 (Order a cake): 'who' is not", edit=lambda m: m["flows"][0].update(who="P7"))
        self.bad("needs S9, which does not exist", edit=lambda m: m["stories"][0].update(needs=["S9"]))
        self.bad("wait for each other: S1, S2", edit=lambda m: m["stories"][0].update(needs=["S2"]))
        self.bad("two stories have the title", edit=lambda m: m["stories"][1].update(title="order one cake and see its number "))
        self.bad("points to S9", unsure=[{"question": "q", "story": "S9"}])
        for part in ("show",):
            self.assertIn("not ready", self.run_(part).stderr)
        self.assertIn("not ready", self.run_("export", "--to", "github", "--where", "a/b").stderr)
        self.assertEqual(self.made(), [])

    def test_notes_do_not_block(self):
        m = full()
        m["stories"][0]["criteria"] = ["The page is fast"]
        m["flows"][0]["goes_wrong"].append({"case": "no network", "then": "nothing", "story": "later"})
        m["flows"].append({"id": "F2", "name": "Pay", "when": "later"})
        m["stories"] += [dict(m["stories"][1], id=f"X{i}", title=f"t{i}") for i in range(11)]
        self.map(m)
        r = self.run_("check")
        self.assertEqual(r.returncode, 0, r.stdout)
        [self.assertIn(x, r.stdout) for x in ("'fast' can mean many things", "left for later: no network", "13 stories is a lot")]

    def test_broken_file(self):
        (self.d / ".greenfield").mkdir()
        (self.d / ".greenfield/map.json").write_text("{")
        self.assertIn("not valid JSON", self.run_("check").stderr)

    def test_hidden_from_git(self):
        self.map(full())
        self.run_("show")
        subprocess.run(["git", "init", "-q"], cwd=self.d)
        self.assertEqual(subprocess.run(["git", "status", "--porcelain"], cwd=self.d, capture_output=True, text=True).stdout, "")
        (self.d / "src").mkdir()
        r = subprocess.run([sys.executable, GREEN, "check"], cwd=self.d / "src", capture_output=True, text=True)
        self.assertIn("READY", r.stdout)
        self.assertFalse((self.d / "src/.greenfield").exists())

    # text
    def test_show(self):
        m = full()
        m["stories"].reverse()
        self.map(m)
        r = self.run_("show")
        self.assertLess(r.stdout.index("S1 "), r.stdout.index("S2 "))
        self.assertIn("after S1", r.stdout)
        s = (self.d / ".greenfield/stories.md").read_text()
        for x in (
            "As **Customer**, I want to order a cake for a day, so that I do not have to call.",
            "- AC1: After sending",
            "- AC1: A full day cannot be picked",
            "- AC2: If the day is full: the page offers the next free day",
            "the page\n\n1. Picks a cake\n2. Picks a day\n3. Leaves a name and phone\n\nEnds: ",
            "Working guess: 20",
            "Paying online",
            "Ready before Easter",
        ):
            self.assertIn(x, s)

    # github
    G = ("--to", "github", "--where", "acme/shop")

    def test_preview_creates_nothing(self):
        self.world(vis="PUBLIC")
        self.map(full())
        c, out = self.code(*self.G)
        self.assertEqual(self.made(), [])
        self.assertIn("anyone can read", out)
        self.assertIn("2 to create", out)
        self.assertIn("nothing was created", out)
        self.world()
        self.assertNotIn("anyone", self.code(*self.G)[1])

    def test_create_in_order(self):
        for real, native in ((NEW, True), (OLD, False)):
            self.real = real
            self.world()
            m = full()
            m["stories"].reverse()
            self.map(m)
            (self.d / ".greenfield/export.json").unlink(missing_ok=True)
            c, _ = self.code(*self.G)
            r = self.run_("export", *self.G, "--go", c)
            self.assertEqual(r.returncode, 0, r.stderr)
            made = self.made()
            self.assertEqual([i["title"] for i in made], ["Order one cake and see its number", "Offer the next free day"])
            self.assertIn("## Needs first\n\n#7", made[1]["body"])
            self.assertEqual("--blocked-by" in made[1]["args"], native)
            self.assertNotIn("--blocked-by", made[0]["args"])
            native and self.assertEqual(made[1]["args"][-1], "7")
            self.assertIn("- #7 Order one cake and see its number https://github.com/acme/shop/issues/7\n- #8 Offer", r.stdout)
            self.assertFalse((self.d / ".greenfield/issue.txt").exists())
            r = self.run_("export", *self.G, "--go", c)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(len(self.made()), 2, "running it again makes no copies")
            self.assertIn("already created: #7", self.code(*self.G)[1])

    def test_wrong_or_old_code(self):
        self.map(full())
        c, _ = self.code(*self.G)
        m = full()
        m["stories"][0]["criteria"].append("new")
        self.map(m)
        r = self.run_("export", *self.G, "--go", c)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not what the user agreed", r.stderr)
        self.assertEqual(self.made(), [])
        c, _ = self.code(*self.G)
        for other in (("--to", "github", "--where", "acme/other"), (*self.G, "--label", "x"), (*self.G, "--parent", "3"), (*self.G, "--type", "Bug")):
            self.assertEqual(self.run_("export", *other, "--go", c).returncode, 1)
        self.assertEqual(self.made(), [])
        self.assertEqual(self.run_("export", *self.G, "--go", c).returncode, 0)

    def test_stops_halfway_and_goes_on(self):
        self.world(fail_at=1)
        self.map(full())
        c, _ = self.code(*self.G)
        r = self.run_("export", *self.G, "--go", c)
        self.assertEqual(r.returncode, 1)
        self.assertIn("HTTP 502", r.stderr)
        self.assertEqual(len(self.made()), 1)
        r = self.run_("export", *self.G, "--go", c)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.made()), 2)

    def test_error_with_a_link_is_not_trusted(self):
        self.map(full())
        c, _ = self.code(*self.G)
        self.tool("gh", FAKE + "    sys.exit(1)\n")
        r = self.run_("export", *self.G, "--go", c)
        self.assertEqual(r.returncode, 1)
        self.assertIn("S1 was not confirmed", r.stderr)
        self.assertIn("green made S1", r.stderr)
        self.assertEqual(json.loads((self.d / ".greenfield/export.json").read_text())["places"]["github:acme/shop"], {})
        self.assertEqual(len(self.made()), 1)

    def test_created_but_answer_lost(self):
        self.world(lost_at=0)
        self.map(full())
        c, _ = self.code(*self.G)
        self.assertEqual(self.run_("export", *self.G, "--go", c).returncode, 1)
        r = self.run_("export", *self.G, "--go", c)
        self.assertEqual(r.returncode, 1)
        self.assertIn("already there as #7", r.stderr)
        self.assertEqual(len(self.made()), 1)
        self.assertEqual(self.run_("made", "S1", "#7").returncode, 0)
        r = self.run_("export", *self.G, "--go", c)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.made()), 2)

    def test_no_access(self):
        self.map(full())
        self.world(noaccess=1)
        self.assertIn("cannot open", self.run_("export", *self.G).stderr)
        self.world(issues=False)
        self.assertIn("issues turned off", self.run_("export", *self.G).stderr)
        for w in ("shop", "a/b/c/d", "a b/c", "https://github.com/a/b"):
            self.assertIn("is not a place", self.run_("export", "--to", "github", "--where", w).stderr)

    def test_options_reach_github(self):
        self.map(full())
        o = (*self.G, "--label", "mvp", "--label", "web", "--parent", "3", "--type", "Feature")
        c, _ = self.code(*o)
        self.assertEqual(self.run_("export", *o, "--go", c).returncode, 0)
        a = " ".join(self.made()[0]["args"])
        self.assertIn("--type Feature --label mvp --label web --parent 3", a)

    def test_two_places(self):
        self.map(full())
        c, _ = self.code(*self.G)
        self.run_("export", *self.G, "--go", c)
        self.world()
        c, out = self.code("--to", "github", "--where", "acme/two")
        self.assertIn("2 to create", out)
        self.assertIn("also exported before to github:acme/shop", out)

    # connector
    def test_linear(self):
        self.map(full())
        L = ("--to", "linear", "--where", "Web team")
        c, _ = self.code(*L)
        r = self.run_("export", *L, "--go", c)
        self.assertIn("title: Order one cake", r.stdout)
        self.assertNotIn("blocked by", r.stdout)
        self.assertIn("green made S1", r.stdout)
        self.assertIn("not a linear key", self.run_("made", "S1", "#4").stderr)
        self.assertIn("no S7 in this export", self.run_("made", "S7", "WEB-1").stderr)
        r = self.run_("made", "S1", "WEB-1", "https://linear.app/a/issue/WEB-1")
        self.assertIn("title: Offer the next free day", r.stdout)
        self.assertIn("blocked by: WEB-1", r.stdout)
        self.assertIn("## Needs first\n\nWEB-1", r.stdout)
        self.assertIn("already the key of S1", self.run_("made", "S2", "WEB-1").stderr)
        r = self.run_("made", "S2", "WEB-2")
        self.assertIn("all created", r.stdout)
        self.assertIn("- WEB-1 Order one cake and see its number https://linear.app/a/issue/WEB-1", r.stdout)
        self.assertIn("no command here", self.run_("export", *L, "--by", "command").stderr)

    def test_linear_change_after_yes(self):
        self.map(full())
        L = ("--to", "linear", "--where", "Web")
        c, _ = self.code(*L)
        self.run_("export", *L, "--go", c)
        m = full()
        m["stories"][1]["criteria"] = ["other"]
        self.map(m)
        r = self.run_("made", "S1", "WEB-1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("changed after the user agreed", r.stderr)
        self.assertNotIn("title:", r.stdout)
        self.assertIn("already created: WEB-1", self.code(*L)[1])

    def test_made_before_a_yes(self):
        self.map(full())
        self.assertIn("nothing is being exported", self.run_("made", "S1", "A-1").stderr)
        self.code("--to", "linear", "--where", "W")
        r = self.run_("made", "S1", "WEB-1")
        self.assertNotIn("title:", r.stdout)

    def test_jira(self):
        J = ("--to", "jira", "--where", "SHOP", "--parent", "SHOP-1")
        self.map(full())
        c, _ = self.code(*J)
        self.assertIn("title:", self.run_("export", *J, "--go", c).stdout, "no acli: connector")
        (self.d / ".greenfield/export.json").unlink()
        self.tool("acli", ACLI)
        c, _ = self.code(*J)
        r = self.run_("export", *J, "--go", c)
        self.assertEqual(r.returncode, 0, r.stderr)
        m = self.made()
        self.assertEqual(len(m), 2)
        self.assertIn("- SHOP-41 blocks SHOP-42", r.stdout)
        self.assertNotIn("#", m[0]["body"])
        self.assertNotIn("**", m[0]["body"])
        self.assertIn("Story", m[0]["args"])
        self.assertIn("SHOP-41", m[1]["body"])
        self.assertIn("use the project key", self.run_("export", "--to", "jira", "--where", "shop").stderr)
        # JSON parsing picks the created issue's key even when the echoed description mentions another key.
        (self.d / ".greenfield/export.json").unlink()
        echo_acli = f"#!{sys.executable}\nimport json, sys\nprint(json.dumps({{'description': 'Depends on SHOP-12', 'key': 'SHOP-99'}}))\n"
        self.tool("acli", echo_acli)
        c2, _ = self.code("--to", "jira", "--where", "SHOP")
        m1 = full()
        m1["stories"] = [m1["stories"][0]]
        m1["flows"][0]["goes_wrong"][0]["story"] = "S1"
        m1["unsure"] = []
        self.map(m1)
        c2, _ = self.code("--to", "jira", "--where", "SHOP")
        r2 = self.run_("export", "--to", "jira", "--where", "SHOP", "--go", c2)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("created SHOP-99 for S1", r2.stdout)

    def test_azure_boards(self):
        A = ("--to", "azure", "--where", "acme/Shop", "--label", "cake")
        self.map(full())
        c, _ = self.code(*A)
        self.assertIn("title:", self.run_("export", *A, "--go", c).stdout, "no az: connector")
        (self.d / ".greenfield/export.json").unlink()
        self.tool("az", AZ)
        self.world(vis="PUBLIC")
        self.assertIn("anyone can read", self.code(*A)[1])
        self.world()
        c, out = self.code(*A)
        self.assertIn("acme/Shop is private", out)
        r = self.run_("export", *A, "--go", c)
        self.assertEqual(r.returncode, 0, r.stderr)
        made = self.made()
        self.assertEqual(len(made), 2)
        self.assertIn("User Story", made[0]["args"])
        self.assertIn("https://dev.azure.com/acme", made[0]["args"])
        self.assertIn("System.Tags=cake", made[0]["args"])
        self.assertIn("AB#100", made[1]["body"], "the second one names the one it needs")
        self.assertIn("- AB#100 blocks AB#101", r.stdout)
        self.assertIn("https://dev.azure.com/acme/Shop/_workitems/edit/100", r.stdout)
        self.assertEqual(self.run_("made", "S1", "123").returncode, 1, "a made key is AB#<id>")
        self.assertIn("use organization/project", self.run_("export", "--to", "azure", "--where", "Shop").stderr)

    def test_gitlab(self):
        L = ("--to", "gitlab", "--where", "acme/web/shop")
        self.map(full())
        c, out = self.code(*L)
        self.assertIn("could not check whether acme/web/shop is public", out, "no glab: connector, and it says so")
        self.assertIn("title:", self.run_("export", *L, "--go", c).stdout)
        (self.d / ".greenfield/export.json").unlink()
        self.tool("glab", GLAB)
        self.world(vis="PUBLIC")
        self.assertIn("anyone can read", self.code(*L)[1])
        self.world()
        c, _ = self.code(*L)
        r = self.run_("export", *L, "--go", c)
        self.assertEqual(r.returncode, 0, r.stderr)
        made = self.made()
        self.assertEqual([i["title"] for i in made], ["Order one cake and see its number", "Offer the next free day"])
        self.assertIn("## Needs first\n\n#7", made[1]["body"])
        self.assertIn("projects/acme%2Fweb%2Fshop/issues", made[0]["args"])
        self.assertIn("- #7 Order one cake and see its number https://gitlab.com/acme/web/shop/-/issues/7", r.stdout)
        self.assertEqual(self.run_("export", *L, "--go", c).returncode, 0)
        self.assertEqual(len(self.made()), 2, "running it again makes no copies")
        self.assertIn("use group/project", self.run_("export", "--to", "gitlab", "--where", "shop").stderr)
        self.world(noaccess=True)
        (self.d / ".greenfield/export.json").unlink()
        self.assertIn("cannot open acme/web/shop on GitLab", self.run_("export", *L).stderr)

    def test_issue_is_readable_by_prod_flow(self):
        self.map(full())
        c, _ = self.code(*self.G)
        r = self.run_("export", *self.G, "--go", c)
        url = re.search(r"https://\S+/7", r.stdout).group(0)
        w = Path(self.t.name) / "w"
        w.mkdir()
        subprocess.run("git init -q -b main && git remote add origin https://github.com/acme/shop.git", shell=True, cwd=w)
        out = subprocess.run(
            [sys.executable, str(SKILL.parent / "triplepstack-flow/scripts/flow.py"), "ticket", url], cwd=w, capture_output=True, text=True
        ).stdout
        self.assertIn("#7: github", out)

    def test_wrong_shape_and_corrupt_export(self):
        (self.d / ".greenfield").mkdir(exist_ok=True)
        (self.d / ".greenfield/map.json").write_text('["not-an-object"]')
        r = self.run_("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("shape of map.md", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.map(full())
        (self.d / ".greenfield/export.json").write_text("{broken")
        r2 = self.run_("export", *self.G)
        self.assertEqual(r2.returncode, 1)
        self.assertIn("export.json is not valid JSON", r2.stderr)
        self.assertNotIn("Traceback", r2.stderr)


if __name__ == "__main__":
    unittest.main()
