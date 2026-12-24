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
from test_green import FAKE, ACLI, NEW, OLD

SKILL = Path(__file__).resolve().parent.parent / "skills/triplepstack-migration"
MIG = str(SKILL / "scripts/mig.py")
DOC = (SKILL / "map.md").read_text()
MAP, F1 = [json.loads(x) for x in re.findall(r"```json\n(.*?)```", DOC, re.S)]
T = ("inputs", "defaults", "permissions", "numbers", "time", "repeats", "errors", "effects", "outside", "data", "settings", "links")
F1["looked"] = {t: F1["looked"].get(t, "nothing found") for t in T}
CART = "const db = require('../db')\nfunction add(cart, id, qty) {\n  cart.items.push({ id, qty: qty || 1 })\n  return cart\n}\n\nfunction shipping(total) {\n  // free for good customers\n  if (total >= 50) return 0\n  return 4.95\n}\nconst dbUrl = 'mysql://root:hunter22@db/shop'\n"
FILES = {
    "routes/cart.js": "const app = require('../app')\nconst cart = require('../src/cart')\n\napp.post('/cart', (q, r) => r.json(cart.add(q.cart, q.body.id, q.body.qty)))\n",
    "routes/fax.js": "const app = require('../app')\napp.get('/fax', fax)\n",
    "src/cart.js": CART,
    "tools/seed.js": "x\n",
    "tests/cart.test.js": "x\n",
    "node_modules/x/i.js": "x\n",
    "README.md": "x\n",
    "style.css": "x\n",
}
F2 = lambda: {
    "files": ["src/refund.js"],
    "features": [
        {
            "id": "F2-1",
            "title": "Give money back",
            "entries": ["E3"],
            "used": "yes, the user said",
            "move": "yes",
            "today": "Support returns the money.",
            "rules": [{"text": "Only in the first 30 days", "at": "src/refund.js:2", "code": "days <= 30", "example": "day 30 works, day 31 is refused"}],
            "needs": ["F1-1"],
        }
    ],
    "findings": [
        {
            "id": "F2-C1",
            "feature": "F2-1",
            "kind": "security",
            "topic": "permissions",
            "what": "Anyone can refund any order",
            "at": "src/refund.js:1",
            "code": "function refund",
            "proof": "read",
            "decision": "fix",
            "instead": "Only support can refund",
            "example": "a customer gets 403",
        }
    ],
    "looked": {t: "nothing found" for t in T},
    "decided": True,
}


class Mig(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        b = Path(self.t.name)
        self.old = b / "old-shop"
        self.d = b / "new shop"
        self.d.mkdir()
        self.bin = b / "bin"
        self.bin.mkdir()
        self.state = b / "s.json"
        self.real = NEW
        for n, x in FILES.items():
            self.file(n, x)
        os.symlink(shutil.which("git"), self.bin / "git")
        self.tool("gh", FAKE)
        self.world()
        self.map()

    def tearDown(self):
        self.t.cleanup()

    def file(self, n, x):
        p = self.old / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(x)

    def tool(self, n, x):
        p = self.bin / n
        p.write_text(x)
        p.chmod(0o755)

    def world(self, **k):
        self.state.write_text(json.dumps({"vis": "PRIVATE", "made": [], **k}))

    def made(self):
        return json.loads(self.state.read_text())["made"]

    def run_(self, *a, cwd=None):
        r = subprocess.run(
            [sys.executable, MIG, *a],
            cwd=cwd or self.d,
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": str(self.bin), "FAKE": str(self.state), "REALGH": self.real},
        )
        self.assertNotIn("Traceback", r.stderr)
        return r

    def map(self, m=None, **flows):
        f = self.d / ".migration/flows"
        f.mkdir(parents=True, exist_ok=True)
        (self.d / ".migration/map.json").write_text(json.dumps(m or MAP))
        for k, v in ({"F1": F1} | flows).items():
            (f / f"{k}.json").write_text(json.dumps(v))

    def two(self):
        self.file("src/refund.js", "function refund(order, days) {\n  if (days <= 30) return pay(order)\n}\n")
        m = copy.deepcopy(MAP)
        m["entries"].append({"id": "E3", "what": "Support page", "at": "told", "flow": "F2"})
        m["flows"].append({"id": "F2", "name": "Refund an order", "who": "Support", "steps": ["Opens the order"], "confirmed": True})
        self.map(m, F2=F2())

    def ok(self, *a):
        r = self.run_("check", *a)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def bad(self, text, part=(), top=None, flow=None):
        m, f = copy.deepcopy(MAP), copy.deepcopy(F1)
        top and top(m)
        flow and flow(f)
        self.map(m, F1=f)
        r = self.run_("check", *part)
        self.assertEqual(r.returncode, 1, text + "\n" + r.stdout + r.stderr)
        self.assertIn(text, r.stdout + r.stderr)

    def code(self, *a):
        r = self.run_("export", *a)
        self.assertEqual(r.returncode, 0, r.stderr)
        return re.search(r"--go (\w+)", r.stdout).group(1), r.stdout

    def test_docs_example(self):
        self.ok()
        self.ok("F1")
        out = self.ok("inventory")
        self.assertIn("4 source files to look at, 1 test files, 1 files of others left out", out)
        self.assertIn("every source file", self.run_("files").stdout)

    def test_no_map(self):
        e = self.d.parent / "empty"
        e.mkdir()
        self.assertIn("no map yet", self.run_("check", cwd=e).stderr)

    def test_inventory(self):
        I = ("inventory",)
        e = lambda i, **k: lambda m: m["entries"][i].update(k)
        f = lambda **k: lambda m: m["flows"][0].update(k)
        self.bad("no 'why'", I, lambda m: m.update(why=""))
        self.bad("no entries yet", I, lambda m: m.update(entries=[]))
        self.bad("needs its own id", I, e(1, id="E1"))
        self.bad("needs its own id", (), lambda m: m["entries"][0].pop("id"))
        self.bad("no file routes/x.js", I, e(0, at="routes/x.js:1"))
        self.bad("has only 2 lines", I, e(1, at="routes/fax.js:9"))
        self.bad("must be file:line, or told", I, e(0, at="somewhere"))
        self.bad("no file ../new shop/.migration/map.json", I, e(0, at="../new shop/.migration/map.json:1"))
        self.bad("a flow, or a reason", I, e(0, flow=""))
        self.bad("a flow, or a reason", I, e(0, skip="and this"))
        self.bad("no flow F7", I, e(0, flow="F7"))
        self.bad("play it back", I, f(confirmed="yes"))
        self.bad("is missing: who, steps", I, f(who="", steps=[]))
        self.bad("has no entry", I, lambda m: m["flows"].append({**m["flows"][0], "id": "F2"}))
        self.bad("not a folder", I, lambda m: m.update(old="../nowhere"))
        self.bad("ask how they switch", (), lambda m: m.update(switch=""))
        self.bad("what must not break", (), lambda m: m.update(must_keep=[]))

    def test_flow_ids_with_a_dash(self):
        self.bad(
            "flow F-9 is not explored yet",
            (),
            lambda m: (
                m["flows"].append({**m["flows"][0], "id": "F-9", "name": "x"}),
                m["entries"].append({"id": "E9", "what": "x", "at": "told", "flow": "F-9"}),
            ),
        )

    def test_features(self):
        P = ("F1",)
        g = lambda **k: lambda f: f["features"][0].update(k)
        r = lambda **k: lambda f: f["features"][0]["rules"][0].update(k)
        self.bad("no features", P, None, lambda f: f.update(features=[]))
        self.bad("starts with F1-", P, None, g(id="A1"))
        self.bad("entry E1 belongs to F1, but no feature", P, None, g(entries=[]))
        self.bad("has the entry E2, which is not", P, None, g(entries=["E1", "E2"]))
        self.bad("does anyone still use it", P, None, g(used=""))
        self.bad("'move' is yes or no", P, None, g(move="maybe"))
        self.bad("say why in 'why_not'", P, None, g(move="no"))
        self.bad("what it does today", P, None, g(today=""))
        self.bad("has no rules", P, None, g(rules=[]))
        self.bad("needs a text and an example", P, None, r(example=""))
        self.bad("no 'files'", P, None, lambda f: f.update(files=[]))
        self.bad("matches nothing", P, None, lambda f: f["files"].append("src/nope/*"))
        self.bad("too wide", P, None, lambda f: f["files"].append("*.js"))
        self.bad("too wide", P, None, lambda f: f["files"].append("./*"))
        self.bad("nobody looked at time, links", P, None, lambda f: (f["looked"].pop("time"), f["looked"].update(links=" ")))
        self.bad("let them decide", P, None, lambda f: f.update(decided=False))
        self.assertIn("no flow F8", self.run_("check", "F8").stderr)
        (self.d / ".migration/flows/F1.json").unlink()
        self.assertIn("not explored yet", self.run_("check").stdout)

    def test_evidence(self):
        P = ("F1",)
        r = lambda **k: lambda f: f["features"][0]["rules"][0].update(k)
        c = lambda **k: lambda f: f["findings"][1].update(k)
        self.bad("is not at src/cart.js:1, it is at line 9", P, None, r(at="src/cart.js:1"))
        self.bad("nor anywhere else", P, None, r(code="total > 50"))
        self.bad("too short to show anything", P, None, r(code="tal"))
        self.bad("too short to show anything", P, None, r(code="total"))
        self.bad("nor anywhere else", P, None, r(code="otal >= 5"))
        self.bad("must quote", P, None, r(code=""))
        self.bad("no file src/basket.js", P, None, c(at="src/basket.js:3"))
        self.bad("password or key", P, None, r(at="src/cart.js:12", code="'mysql://root:hunter22@db/shop'"))
        f = copy.deepcopy(F1)
        f["features"][0]["rules"][0].update(at="src/cart.js:8", code="if (total >= 50)   return 0\n  return 4.95")
        self.map(F1=f)
        self.ok("F1")

    def test_secrets(self):
        import importlib.util

        sys.path.insert(0, str(Path(MIG).parent))
        s = importlib.util.spec_from_file_location("mig", MIG)
        sys.dont_write_bytecode = True
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        for x in (
            "password = 'abc12345'",
            "'api_key' => \"zzzzzzzz\"",
            "apiKey: 'zzzzzzzz'",
            "DB_PASSWORD='zzzzzzzz'",
            "AKIAABCDEFGHIJKLMNOP",
            "sk_live_abc123",
            "https://u:pw@h/x",
            "process.env.JWT_SECRET || 'superSecret'",
            'token = conf.token ?? "zzzzzzzz"',
            "os.getenv('API_KEY') or 'zzzzzzzz'",
        ):
            self.assertTrue(m.SECRET.search(x), x)
        for x in ("if (password.length < 8)", "token = req.headers.token", "const url = 'https://a.b/c'", "secret == ''"):
            self.assertFalse(m.SECRET.search(x), x)
        # Every token shape the flow skill redacts is refused in a migration quote too.
        sys.path.insert(0, str(SKILL.parent / "triplepstack-flow/scripts"))
        import git_ops

        for token in (
            "ghp_" + "a" * 36,
            "github_pat_" + "a" * 30,
            "glpat-" + "a" * 20,
            "xoxb-" + "1" * 20,
            "sk-ant-" + "a" * 30,
            "AIza" + "a" * 35,
            "ya29." + "a" * 30,
            "Authorization: Bearer " + "a" * 30,
            "eyJ" + "a" * 20 + "." + "b" * 20 + "." + "c" * 20,
            "ASIA" + "A" * 16,
            "whsec_" + "a" * 24,
            "lin_api_" + "a" * 30,
            "ATATT" + "a" * 30,
            "npm_" + "a" * 36,
            "pypi-" + "a" * 40,
            "hf_" + "a" * 34,
        ):
            self.assertTrue(git_ops.SECRET_TEXT.search(token), token)
            self.assertTrue(m.SECRET.search(f"const key = {token}"), token)

    def test_findings(self):
        P = ("F1",)
        c = lambda **k: lambda f: f["findings"][1].update(k)
        [self.bad(f"'{k}' is one of", P, None, c(**{k: "x"})) for k in ("kind", "topic", "proof", "decision")]
        self.bad("not a feature of this flow", P, None, c(feature="F1-7"))
        self.bad("say what happens", P, None, c(what=""))
        self.bad("say in 'instead'", P, None, c(instead=""))
        self.bad("needs an example", P, None, c(example=""))
        for change, note in (
            (dict(proof="read"), "not reproduced, only read: F1-C2"),
            (dict(decision="later"), "not decided yet: F1-C2"),
            (dict(kind="security", decision="keep"), "would be carried over: F1-C2"),
            (dict(kind="security"), "tell the user now: F1-C2"),
        ):
            f = copy.deepcopy(F1)
            f["findings"][1].update(change)
            self.map(F1=f)
            self.assertIn(note, self.ok("F1"))
        f = copy.deepcopy(F1)
        f["findings"][1].update(proof="user")
        f["findings"][1].pop("at")
        f["findings"][1].pop("code")
        self.map(F1=f)
        self.ok()

    def test_unseen_files(self):
        self.file("src/late/fees.php", "<?php\n")
        r = self.run_("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("1 source files that nobody looked at", r.stdout)
        self.assertIn("src/late/fees.php", self.run_("files").stdout)
        f = copy.deepcopy(F1)
        f["files"].append("src/late")
        self.map(F1=f)
        self.ok()
        m = copy.deepcopy(MAP)
        m["ignored"].append({"files": "src/late/*"})
        self.map(m)
        self.assertEqual(self.run_("check").returncode, 1, "no reason given")
        m["ignored"][-1]["why"] = "dead"
        self.map(m)
        self.ok()
        self.file("abc/x.4gl", "x")
        self.file("Makefile", "x")
        out = self.ok("inventory")
        self.assertIn("not counted as source: .4gl, Makefile", out)
        m["also"] = ["*.4gl"]
        self.map(m)
        self.assertIn("abc/x.4gl", self.run_("files").stdout)
        m["scope"] = ["src", "routes"]
        self.map(m)
        self.ok()

    def test_build_folder_in_git_counts(self):
        self.file("build/tax.js", "x\n")
        self.ok()
        subprocess.run("git init -q && printf 'node_modules\\nhidden.js\\n' > .gitignore && git add -A", shell=True, cwd=self.old)
        self.file("hidden.js", "x")
        out = self.run_("files").stdout
        self.assertIn("build/tax.js", out)
        self.assertNotIn("hidden", out)

    def test_never_touches_the_old_project(self):
        look = lambda: {str(p): (p.stat().st_mtime_ns, p.read_bytes()) for p in self.old.rglob("*") if p.is_file()}
        a = look()
        self.ok()
        self.run_("files")
        self.run_("show")
        self.code("--to", "linear", "--where", "x")
        self.assertEqual(a, look())

    def test_between_flows(self):
        self.two()
        self.ok()
        f = F2()
        f["features"][0]["needs"] = ["F9-1"]
        self.map(json.loads((self.d / ".migration/map.json").read_text()), F2=f)
        self.assertIn("needs F9-1, which", self.run_("check").stdout)
        a = copy.deepcopy(F1)
        a["features"][0]["needs"] = ["F2-1"]
        m = json.loads((self.d / ".migration/map.json").read_text())
        self.map(m, F1=a, F2=F2())
        self.assertIn("wait for each other: F1-1, F2-1", self.run_("check").stdout)
        f = F2()
        f["features"][0]["title"] = "add a product to the CART"
        self.map(m, F2=f)
        self.assertIn("are called", self.run_("check").stdout)
        a = copy.deepcopy(F1)
        a["features"][0].update(move="no", why_not="dead")
        (self.old / "src/refund.js").unlink()
        self.map(MAP, F1=a)
        self.assertIn("nothing moves", self.run_("check").stdout)

    def test_wrong_shape(self):
        (self.d / ".migration/flows/F1.json").write_text('["x"]')
        self.assertIn("shape of map.md", self.run_("check").stderr)
        (self.d / ".migration/flows/F1.json").write_text("{")
        self.assertIn("not valid JSON", self.run_("check").stderr)

    def test_files_cannot_escape_old_root(self):
        outside = Path(self.t.name) / "secret.txt"
        outside.write_text("top-secret\n")
        f = copy.deepcopy(F1)
        f["files"] = ["routes/cart.js", "src/cart.js", "../secret.txt"]
        self.map(MAP, F1=f)
        r = self.run_("check", "F1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("matches nothing", r.stdout)

    def test_specs(self):
        self.two()
        f = copy.deepcopy(F1)
        f["findings"] += [
            {**f["findings"][0], "id": "F1-C3", "decision": "drop", "what": "Keeps a fax copy"},
            {**f["findings"][0], "id": "F1-C4", "decision": "later", "what": "Nobody knows why 50"},
            {**f["findings"][0], "id": "F1-C5", "kind": "bug", "proof": "read", "what": "Total is off!"},
        ]
        f["features"].append({"id": "F1-2", "title": "Print labels", "entries": ["E1"], "used": "no", "move": "no", "why_not": "nobody prints"})
        self.map(json.loads((self.d / ".migration/map.json").read_text()), F1=f, F2=F2())
        r = self.run_("show")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(r.stdout.index("F1-1 Add"), r.stdout.index("F2-1 Give"))
        d = self.d / ".migration/specs"
        s = (d / "F1-buy-something.md").read_text()
        i = (d / "index.md").read_text()
        z = (d / "F2-refund-an-order.md").read_text()
        for x in (
            "- AC1: Shipping is free from 50 euros. Example: 49.99 pays 4.95, 50.00 pays 0\n",
            "- AC2: Same as today: An empty amount is saved as 1. Example: no amount saves 1\n",
            "- AC3: Same as today: Total is off! Example: no amount saves 1 (only read in the code, not reproduced)",
            "- AC4: Changed on purpose: Amount 0 removes the product. Today: Amount 0 also saves 1. Example",
            "## Left behind on purpose\n\n- Keeps a fax copy",
            "## Not decided yet\n\n- Nobody knows why 50",
            "- POST /cart: routes/cart.js:4",
            "- AC1: src/cart.js:9 `` total >= 50 ``",
            "- Print labels: nobody prints",
            "Links in old emails",
        ):
            self.assertIn(x, s)
        self.assertNotIn("# F1-2.", s)
        self.assertIn("Anyone can refund", z)
        self.assertIn("1 feature, 3 caveats, 2 bugs, 0 security", i)
        [self.assertIn(x, i) for x in ("GET /fax: not used since 2019", "tools/*: only used by developers", "0 bugs, 1 security")]
        self.run_("show", "--out", "docs/spec")
        self.assertTrue((self.d / "docs/spec/index.md").is_file())
        (self.d / "docs/spec/mine.md").write_text("x")
        self.run_("show", "--out", "docs/spec")
        self.assertTrue((self.d / "docs/spec/mine.md").is_file())
        (self.d / "docs/spec/index.md").write_text("# Our own index\n")
        r = self.run_("show", "--out", "docs/spec")
        self.assertEqual(r.returncode, 1)
        self.assertIn("index.md in docs/spec was not written by mig show", r.stderr)
        self.assertEqual((self.d / "docs/spec/index.md").read_text(), "# Our own index\n")

    G = ("--to", "github", "--where", "acme/shop")

    def test_github(self):
        for real, native in ((NEW, True), (OLD, False)):
            self.real = real
            self.world()
            self.two()
            (self.d / ".migration/export.json").unlink(missing_ok=True)
            c, out = self.code(*self.G)
            self.assertEqual(self.made(), [])
            self.assertIn("4 to create", out)
            self.assertIn("F2-C1 are left out", out)
            r = self.run_("export", *self.G, "--go", c)
            self.assertEqual(r.returncode, 0, r.stderr)
            m = self.made()
            self.assertEqual([i["title"] for i in m], ["Buy something", "Add a product to the cart", "Refund an order", "Give money back"])
            a = " ".join(m[3]["args"])
            self.assertEqual("--parent 9 --blocked-by 8" in a, native)
            self.assertEqual("--parent" in a, native)
            self.assertIn("(#9)", m[3]["body"])
            self.assertIn("## Needs first\n\n#8", m[3]["body"])
            self.assertNotIn("refund any order", m[3]["body"])
            self.assertNotIn("ecurity", m[3]["body"])
            self.assertIn("about F2-C1", m[3]["body"])
            self.assertEqual(self.run_("export", *self.G, "--go", c).returncode, 0)
            self.assertEqual(len(self.made()), 4)

    def test_security_and_public(self):
        self.two()
        c, out = self.code(*self.G, "--with-security")
        self.assertIn("written in full", out)
        self.run_("export", *self.G, "--with-security", "--go", c)
        self.assertIn("Anyone can refund any order", self.made()[3]["body"])
        self.world(vis="PUBLIC")
        r = self.run_("export", *self.G, "--with-security")
        self.assertIn("is public", r.stderr)
        self.assertEqual(r.returncode, 1)
        (self.d / ".migration/export.json").unlink()
        self.assertIn("anyone can read", self.code(*self.G)[1])
        self.assertEqual(self.made(), [])

    def test_public_check_with_a_connector(self):
        # The agent creates connector issues itself, so the script must still refuse a public repository for security.
        self.two()
        self.world(vis="PUBLIC")
        r = self.run_("export", *self.G, "--by", "connector", "--with-security")
        self.assertEqual(r.returncode, 1)
        self.assertIn("is public", r.stderr)
        self.world(vis="PUBLIC", noaccess=True)
        r = self.run_("export", *self.G, "--by", "connector", "--with-security")
        self.assertEqual(r.returncode, 1)
        self.assertIn("cannot check whether acme/shop is public (Could not resolve", r.stderr)
        r = self.run_("export", *self.G, "--by", "connector")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("could not check whether acme/shop is public", r.stdout)
        (self.bin / "gh").unlink()
        self.assertIn("(gh is not installed), so security", self.run_("export", *self.G, "--by", "connector", "--with-security").stderr)

    def test_only_what_was_agreed(self):
        c, _ = self.code(*self.G)
        f = copy.deepcopy(F1)
        f["findings"][0]["decision"] = "drop"
        self.map(F1=f)
        self.assertIn("not what the user agreed", self.run_("export", *self.G, "--go", c).stderr)
        self.map()
        for o in (("--flat",), ("--label", "x"), ("--type", "Bug"), ("--flow-type", "Epic"), ("--with-security",)):
            self.assertEqual(self.run_("export", *self.G, *o, "--go", c).returncode, 1, o)
        self.assertEqual(self.made(), [])
        self.assertEqual(self.run_("export", *self.G, "--go", c).returncode, 0)

    def test_flat(self):
        self.two()
        c, out = self.code(*self.G, "--flat")
        self.assertIn("2 to create", out)
        self.run_("export", *self.G, "--flat", "--go", c)
        m = self.made()
        self.assertEqual(len(m), 2)
        self.assertNotIn("--parent", m[1]["args"])

    def test_halfway(self):
        self.two()
        self.world(fail_at=2)
        c, _ = self.code(*self.G)
        r = self.run_("export", *self.G, "--go", c)
        self.assertEqual(r.returncode, 1)
        self.assertIn("F2 was not confirmed", r.stderr)
        self.assertEqual(self.run_("export", *self.G, "--go", c).returncode, 0)
        self.assertEqual(len(self.made()), 4)
        self.world(lost_at=0)
        (self.d / ".migration/export.json").unlink()
        c, _ = self.code(*self.G)
        self.run_("export", *self.G, "--go", c)
        r = self.run_("export", *self.G, "--go", c)
        self.assertIn('mig made F1 "#7"', r.stderr)
        self.run_("made", "F1", "#7")
        self.assertEqual(self.run_("export", *self.G, "--go", c).returncode, 0)
        self.assertEqual(len(self.made()), 4)

    def test_linear(self):
        self.two()
        L = ("--to", "linear", "--where", "Web team")
        c, _ = self.code(*L)
        r = self.run_("export", *L, "--go", c)
        self.assertIn("title: Buy something", r.stdout)
        self.assertNotIn("parent:", r.stdout)
        r = self.run_("made", "F1", "WEB-1")
        self.assertIn("title: Add a product", r.stdout)
        self.assertIn("parent: WEB-1", r.stdout)
        self.run_("made", "F1-1", "WEB-2")
        r = self.run_("made", "F2", "WEB-3")
        self.assertIn("parent: WEB-3\nblocked by: WEB-2", r.stdout)
        self.assertIn('"Refund an order" (WEB-3)', r.stdout)
        self.assertIn("already the key", self.run_("made", "F2-1", "WEB-3").stderr)
        self.assertIn("no F9", self.run_("made", "F9", "WEB-9").stderr)
        self.assertIn("not a linear key", self.run_("made", "F2-1", "#9").stderr)
        r = self.run_("made", "F2-1", "WEB-4", "https://linear.app/x/issue/WEB-4")
        self.assertIn("all created", r.stdout)
        self.assertEqual(re.findall(r"- (WEB-\d)", r.stdout), ["WEB-1", "WEB-2", "WEB-3", "WEB-4"])
        self.assertIn("issue/WEB-4", r.stdout)

    def test_linear_changed_after_yes(self):
        L = ("--to", "linear", "--where", "W")
        c, _ = self.code(*L)
        self.run_("export", *L, "--go", c)
        f = copy.deepcopy(F1)
        f["findings"].pop()
        self.map(F1=f)
        r = self.run_("made", "F1", "W-1")
        self.assertIn("changed after the user agreed", r.stderr)
        self.assertNotIn("title:", r.stdout)

    def test_made_before_a_yes(self):
        self.assertIn("nothing is being exported", self.run_("made", "F1", "W-1").stderr)
        self.code("--to", "linear", "--where", "W")
        r = self.run_("made", "F1", "W-1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("title:", r.stdout)

    def test_jira(self):
        self.two()
        J = ("--to", "jira", "--where", "SHOP")
        c, _ = self.code(*J)
        r = self.run_("export", *J, "--go", c)
        self.assertIn("type: Epic", r.stdout, "no acli: connector")
        (self.d / ".migration/export.json").unlink()
        self.tool("acli", ACLI)
        c, _ = self.code(*J)
        r = self.run_("export", *J, "--go", c)
        self.assertEqual(r.returncode, 0, r.stderr)
        m = self.made()
        self.assertEqual([i["args"][i["args"].index("--type") + 1] for i in m], ["Epic", "Story", "Epic", "Story"])
        self.assertEqual(m[3]["args"][m[3]["args"].index("--parent") + 1], "SHOP-43")
        self.assertIn("- SHOP-42 blocks SHOP-44", r.stdout)
        self.assertNotIn("##", m[1]["body"])
        self.assertNotIn("`", m[1]["body"])
        (self.d / ".migration/export.json").unlink()
        self.world()
        o = (*J, "--flow-type", "Épica", "--type", "Tarea")
        c, _ = self.code(*o)
        self.run_("export", *o, "--go", c)
        self.assertIn("Épica", self.made()[0]["args"])
        self.assertIn("Tarea", self.made()[1]["args"])

    def test_hidden_from_git_and_from_below(self):
        subprocess.run(["git", "init", "-q"], cwd=self.d)
        self.ok()
        self.assertEqual(subprocess.run(["git", "status", "--porcelain"], cwd=self.d, capture_output=True, text=True).stdout, "")
        (self.d / "src").mkdir()
        self.assertIn("READY", self.run_("check", cwd=self.d / "src").stdout)
        self.assertFalse((self.d / "src/.migration").exists())

    def test_flow_files_respects_scope(self):
        m = copy.deepcopy(MAP)
        m["scope"] = ["routes/*", "src/*"]
        f = copy.deepcopy(F1)
        f["files"] = ["routes/cart.js", "src/cart.js", "tools/*"]
        self.map(m, F1=f)
        r = self.run_("check", "F1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("matches nothing", r.stdout)


class SharedPatterns(unittest.TestCase):
    def test_test_files_are_named_as_flow_names_them(self):
        """mig.py ships on its own, so it keeps its own copy of flow's test-file pattern, plus fixtures/."""
        sys.path.insert(0, str(SKILL / "scripts"))
        sys.path.insert(0, str(SKILL.parent / "triplepstack-flow/scripts"))
        try:
            import git_ops
            import mig
        finally:
            del sys.path[:2]
        for path in (
            "tests/a.py",
            "src/cart.test.ts",
            "src/cart_test.go",
            "test_cart.py",
            "tests.py",
            "Test.java",
            "integration_test/a.dart",
            "src/cart.py",
            "fixtures/a.json",
        ):
            with self.subTest(path=path):
                expected = bool(git_ops.TEST_FILE.search(path)) or path.startswith("fixtures/")
                self.assertEqual(bool(mig.TEST_FILE.search(path)), expected)


if __name__ == "__main__":
    unittest.main()
