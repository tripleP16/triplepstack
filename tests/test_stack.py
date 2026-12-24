import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from test_flow import SKILL

sys.path.insert(0, str(SKILL / "scripts"))
sys.dont_write_bytecode = True
import stack as st
from examples import EXAMPLES as EX
import test_flow as t
from test_flex import FlexBase
from test_flow import sh

F = SKILL / "flavors/stacks"
NAMES = ("typescript", "react", "nextjs", "vue", "nuxt", "python", "django", "fastapi", "go", "dart", "flutter")
# Flavors that load on a matching file, with no package version to read.
MATCH_ONLY = ("rust", "jvm", "dotnet", "rails", "sql-migrations", "docker", "terraform", "kubernetes")
S = {n: json.loads((F / f"{n}.json").read_text()) for n in NAMES + MATCH_ONLY}


class Spots(unittest.TestCase):
    def hits(self, name, version, file, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / file
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text + "\n")
            s = st.Stack(Path(d), [file], F / f"{name}.md", version)
            return {h["id"] for h in st.find_spots([s], Path(d), {file: set(range(1, 99))})}

    def test_every_pattern(self):
        self.assertEqual(set(EX), {f"{k}/{i['id']}" for k, v in S.items() for i in v})
        for id, (file, version, bad, good) in EX.items():
            for text in bad:
                self.assertIn(id, self.hits(id.split("/")[0], version, file, text), f"{id} missed: {text}")
            for text in good:
                self.assertNotIn(id, self.hits(id.split("/")[0], version, file, text), f"{id} wrongly caught: {text}")

    def test_other_versions_are_left_alone(self):
        for id, v, f, x in (
            ("vue/lost-props", "3.5", "A.vue", "const { id } = defineProps(['id'])"),
            ("flutter/old-material", "3.44", "a.dart", "import 'package:flutter/material.dart';"),
            ("flutter/early-material", "3.50", "a.dart", "import 'package:material_ui/material_ui.dart';"),
            ("typescript/old-option", "5.9", "tsconfig.json", '"baseUrl": "."'),
            ("python/event-loop", "3.12", "a.py", "asyncio.get_event_loop()"),
            ("flutter/old-opacity", "3.24", "a.dart", "c.withOpacity(1)"),
            ("react/forward-ref", "18.3", "A.tsx", "const A = forwardRef((p, r) => <div ref={r} />)"),
            ("react/default-props", "18.3", "A.tsx", "A.defaultProps = { x: 1 }"),
            ("nextjs/sync-request-api", "14.2", "app/page.tsx", "const c = cookies()"),
            ("go/time-after-in-loop", "1.23", "a.go", "for {\n    select {\n    case <-time.After(time.Second):\n    }\n}"),
            ("go/ioutil-deprecated", "1.15", "a.go", 'import "io/ioutil"'),
            ("fastapi/deprecated-on-event", "0.90", "main.py", '@app.on_event("startup")'),
            ("fastapi/pydantic-v1-compat", "0.95", "schemas.py", "from pydantic.v1 import BaseModel"),
        ):
            self.assertNotIn(id, self.hits(id.split("/")[0], v, f, x), id)

    def test_no_pattern_hangs(self):
        import time

        big = {
            "py": "class A:\n" + "    async def f(self, a, b=1, *c):\n        x.n += 1\n        value = call(a, b, [1, 2, {'k': '%s'}])\n\n" * 6000,
            "vue": "<template>\n" + "<li class='a' v-for='a in b' :id='x'><p v-if='c'>{{ d }}</p></li>\n" * 9000 + "</template>\n",
            "ts": "export const a = (b: string, c = { d: 1 }) => { try { e() } catch (f) { g(f) } }\n" * 9000,
            "go": "func f() error {\n\tfor _, x := range xs {\n\t\t_ = x\n\t}\n\treturn nil\n}\n" * 6000,
            "dart": "  ListView(padding: x, controller: y, children: [Text('a'), Text('b')]); final z = Foo(a: 1, b: c.d(e));\n" * 6000,
        }
        for name, items in S.items():
            for i in items:
                for kind, text in big.items():
                    start = time.time()
                    list(re.finditer(i["bad"], text, re.M))
                    self.assertLess(time.time() - start, 1.5, f"{name}/{i['id']} on {kind}")

    def test_comparing_versions(self):
        for v, since, before, want in (
            ("3.9", "3.12", None, False),
            ("3.12", "3.9", None, True),
            ("3.10.4", "3.10", None, True),
            ("3.9.9", None, "3.10", True),
            ("3.10.0", None, "3.10", False),
            ("4.7.1", "4.0", None, True),
            ("3.47.0", "3.47", "3.50", True),
            ("3.50.1", "3.47", "3.50", False),
        ):
            self.assertEqual(st.fits(v, since, before), want, (v, since, before))

    def test_left_alone(self):
        for f, x in (
            ("lib/a.g.dart", "try { a(); } catch (e) {}"),
            ("lib/b.dart", "// GENERATED CODE - DO NOT MODIFY BY HAND\ntry { a(); } catch (e) {}"),
        ):
            self.assertEqual(self.hits("dart", None, f, x), set())
        self.assertEqual(
            self.hits("flutter", None, "lib/a.dart", "import 'package:material_ui/material_ui.dart';\nc.withOpacity(1)"),
            set(),
            "unknown version: no guess",
        )
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "composables").mkdir()
            (p / "composables/a.ts").write_text("export const a = ref(1)\n")
            files = ["composables/a.ts", "nuxt.config.ts"]
            for text, n in (
                ("export default defineNuxtConfig({\n  ssr: false,\n})", 0),
                ("export default defineNuxtConfig({\n    modules: [],\n    ssr: false,\n})", 0),
                ("export default defineNuxtConfig({\n  a: {\n    ssr: false,\n  },\n})", 1),
                ("export default defineNuxtConfig({\n  routeRules: {\n    '/admin': {\n      ssr: false,\n    },\n  },\n})", 1),
            ):
                (p / "nuxt.config.ts").write_text(text)
                self.assertEqual(len(st.find_spots([st.Stack(p, files, F / "nuxt.md", "4.7")], p, {"composables/a.ts": {1}})), n, text)

    def test_comments_and_tests(self):
        self.assertEqual(self.hits("typescript", None, "src/a.ts", "// const a = b as any"), set())
        self.assertEqual(self.hits("typescript", None, "src/a.ts", 'const msg = "status: any value"'), set())
        self.assertEqual(self.hits("typescript", None, "src/a.ts", "/*\n let x: any = 1\n*/"), set())
        self.assertEqual(self.hits("typescript", None, "src/a.test.ts", "const a = b as any"), set())
        self.assertEqual(self.hits("python", None, "a.py", "# except:"), set())
        # Inline trailing comments do not trigger false positives; URLs inside strings stay intact.
        self.assertEqual(self.hits("python", None, "a.py", "x = 1  # asyncio.get_event_loop()"), set())
        self.assertEqual(self.hits("typescript", None, "src/a.ts", "const x = 1; // value as any"), set())
        self.assertIn("python/no-timeout", self.hits("python", None, "a.py", 'requests.get("https://example.com")'))
        # A string containing '/*' must not swallow real code between it and a later '*/'.
        self.assertIn("typescript/any", self.hits("typescript", None, "src/a.ts", 'const g = "src/*";\nconst x = y as any;\nconst e = "*/";'))

    def test_indented_vue_script_and_scoped_django_lock(self):
        vue_code = (
            '<script setup lang="ts">\n'
            "  const a = await $fetch('/api/a')\n"
            "  const w = window.innerWidth\n"
            "  async function onClick() {\n"
            "    await $fetch('/api/click')\n"
            "  }\n"
            "</script>\n"
        )
        hits = self.hits("nuxt", "4.7", "app/pages/a.vue", vue_code)
        self.assertIn("nuxt/raw-fetch", hits)
        self.assertIn("nuxt/browser-only", hits)
        # Django lost-update must still fire when select_for_update is far away in another view.
        far = "def safe():\n    Order.objects.select_for_update().get(pk=1)\n" + ("\n" * 40) + "def unsafe(o):\n    o.count += 1\n    o.save()\n"
        self.assertIn("django/lost-update", self.hits("django", "6.1", "views.py", far))
        near = "def safe():\n    o = Order.objects.select_for_update().get(pk=1)\n    o.count += 1\n    o.save()\n"
        self.assertNotIn("django/lost-update", self.hits("django", "6.1", "views.py", near))


class Versions(FlexBase):
    def put(self, **files):
        for n, x in files.items():
            p = self.r / n
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(x if isinstance(x, str) else json.dumps(x))

    def seen(self):
        return self.flow("detect").stdout.split("stack: ")[1].splitlines()[0]

    def only(self, files):
        for p in list(self.r.iterdir()):
            if p.name not in (".git", ".flow", ".triplepstack"):
                (sh(["rm", "-rf", str(p)], self.r))
        self.put(**files)
        return self.seen()

    def test_javascript(self):
        P = {"dependencies": {"vue": "^3.4.0"}}
        L = lambda v: {"packages": {"node_modules/vue": {"version": v}, "node_modules/vue-router": {"version": "9.9.9"}}}
        self.assertIn("vue 3.4.0 (package.json, lowest allowed)", self.only({"package.json": P}))
        self.assertIn("vue 3.5.13 (package-lock.json)", self.only({"package.json": P, "package-lock.json": json.dumps(L("3.5.13"), indent=2)}))
        self.assertIn(
            "vue 3.5.9 (pnpm-lock.yaml)",
            self.only(
                {
                    "package.json": P,
                    "pnpm-lock.yaml": "importers:\n  .:\n    dependencies:\n      vue-router:\n        specifier: ^4\n        version: 4.1.0(vue@3.5.9)\n      vue:\n        specifier: ^3.4.0\n        version: 3.5.9(typescript@5.9.2)\n",
                }
            ),
        )
        self.assertIn("vue 3.5.8 (yarn.lock)", self.only({"package.json": P, "yarn.lock": '"vue@^3.4.0":\n  version "3.5.8"\n'}))
        self.assertIn("vue 3.5.7 (yarn.lock)", self.only({"package.json": P, "yarn.lock": '"vue@npm:^3.4.0":\n  version: 3.5.7\n'}))
        self.assertIn("vue 3.5.6 (bun.lock)", self.only({"package.json": P, "bun.lock": '{"packages": {\n "vue": ["vue@3.5.6", ""]\n}}'}))
        self.assertIn(
            "vue 3.5.5 (pnpm-workspace.yaml)",
            self.only({"package.json": {"dependencies": {"vue": "catalog:"}}, "pnpm-workspace.yaml": "catalog:\n  vue: ^3.5.5\n"}),
        )
        self.assertIn(
            "vue 3.5.4 (node_modules)",
            self.only({"package.json": P, "node_modules/vue/package.json": {"version": "3.5.4"}, ".gitignore": "node_modules\n"}),
        )
        # Corrupted node_modules package.json falls back cleanly to package-lock.json instead of crashing.
        self.assertIn(
            "vue 3.5.13 (package-lock.json)",
            self.only({"package.json": P, "node_modules/vue/package.json": "{bad", "package-lock.json": json.dumps(L("3.5.13"), indent=2)}),
        )
        self.assertIn("vue (version unknown)", self.only({"package.json": {"dependencies": {"vue": "latest"}}}))
        self.assertIn("none known", self.only({"package.json": {"dependencies": {"vue-router": "4.0.0", "revue": "1.0.0"}}}))
        self.assertIn("none known", self.only({"package.json": "{"}))

    def test_nuxt_brings_vue(self):
        out = self.only(
            {
                "package.json": {"dependencies": {"nuxt": "^4.1.0"}, "devDependencies": {"typescript": "~5.9.2"}},
                "package-lock.json": json.dumps({"packages": {"node_modules/nuxt": {"version": "4.7.1"}, "node_modules/vue": {"version": "3.5.48"}}}, indent=2),
            }
        )
        self.assertIn("nuxt 4.7.1", out)
        self.assertIn("vue 3.5.48", out)
        self.assertIn("typescript 5.9.2 (package.json, lowest allowed)", out)

    def test_react_nextjs_go_and_fastapi(self):
        out = self.only(
            {
                "package.json": {"dependencies": {"next": "^16.1.0", "react": "^19.2.0"}},
                "package-lock.json": json.dumps(
                    {"packages": {"node_modules/next": {"version": "16.5.2"}, "node_modules/react": {"version": "19.3.1"}}}, indent=2
                ),
            }
        )
        self.assertIn("nextjs 16.5.2", out)
        self.assertIn("react 19.3.1", out)
        out2 = self.only({"package.json": {"dependencies": {"next": "^15.5.0"}}})
        self.assertIn("nextjs 15.5.0", out2)
        self.assertIn("react (version unknown)", out2)
        self.assertIn("go 1.24.2 (go.mod)", self.only({"go.mod": "module example.com/app\n\ngo 1.24.2\n"}))
        out3 = self.only(
            {
                "pyproject.toml": '[project]\nrequires-python = ">=3.12"\ndependencies = ["fastapi>=0.115"]\n',
                "uv.lock": '[[package]]\nname = "fastapi"\nversion = "0.168.4"\n',
            }
        )
        self.assertIn("fastapi 0.168.4 (uv.lock)", out3)
        self.assertIn("python 3.12", out3)

    def test_python(self):
        for files, want in (
            (
                {"pyproject.toml": '[project]\nrequires-python = ">=3.11,<4"\ndependencies = ["django>=5.2"]\n'},
                ("python 3.11", "django 5.2 (pyproject.toml, lowest allowed)"),
            ),
            ({"pyproject.toml": '[tool.poetry.dependencies]\npython = "^3.12"\nDjango = "~5.1"\n'}, ("python 3.12", "django 5.1")),
            (
                {
                    "pyproject.toml": '[project]\nrequires-python = ">=3.12"\ndependencies = [\n  "django-ninja>=1.4",\n  "django[argon2]>=5.2",\n]\n',
                    "uv.lock": '[[package]]\nname = "django-ninja"\nversion = "1.4.3"\n\n[[package]]\nname = "django"\nversion = "6.1.4"\n',
                },
                ("django 6.1.4 (uv.lock)",),
            ),
            (
                {"requirements.txt": "asgiref==3.8\nDjango==5.2.20\ndjango-filter==24.0\n", ".python-version": "3.13.1\n"},
                ("python 3.13.1", "django 5.2.20 (requirements.txt)"),
            ),
            ({"requirements/base.txt": "django>=6.0,<6.1  # web\n", "setup.py": "setup(python_requires='>=3.10')"}, ("python 3.10", "django 6.0")),
            ({"requirements.txt": "django\n", "Dockerfile": "FROM python:3.14-slim\n"}, ("python 3.14", "django (version unknown)")),
            (
                {"Pipfile": '[packages]\ndjango = ">=5.2"\n', "setup.cfg": "[options]\npython_requires = >=3.12\n"},
                ("python 3.12", "django 5.2 (Pipfile, lowest allowed)"),
            ),
            ({"manage.py": "x"}, ("python (version unknown)",)),
            ({"requirements.txt": "django-filter==24.0\nrequests\n"}, ("python (version unknown)",)),
        ):
            out = self.only(files)
            [self.assertIn(w, out, str(files)) for w in want]
        self.assertNotIn("django", out)

    def test_dart_and_flutter(self):
        Y = "name: a\nenvironment:\n  sdk: ^3.9.0\ndependencies:\n  flutter:\n    sdk: flutter\n"
        self.assertEqual(
            self.only({"pubspec.yaml": "name: a\nenvironment:\n  sdk: '>=3.4.0 <4.0.0'\n"}),
            "dart 3.4.0 (pubspec.yaml). Run flow stack for the advice",
        )
        out = self.only({"pubspec.yaml": Y})
        self.assertIn("dart 3.9.0", out)
        self.assertIn("flutter 3.35 (Dart 3.9 in pubspec.yaml, lowest allowed)", out)
        self.assertIn("flutter 3.50 (Dart 3.20 in", self.only({"pubspec.yaml": Y.replace("^3.9.0", "^3.20.0")}))
        self.assertIn("flutter (version unknown)", self.only({"pubspec.yaml": Y.replace("^3.9.0", "any")}))
        self.assertIn(
            "flutter 3.35.0 (pubspec.lock, lowest allowed)",
            self.only({"pubspec.yaml": Y, "pubspec.lock": 'packages:\n  a:\n    version: "9.9.9"\nsdks:\n  dart: ">=3.9.0 <4.0.0"\n  flutter: ">=3.35.0"\n'}),
        )
        self.assertIn("flutter 3.50.4 (.fvmrc)", self.only({"pubspec.yaml": Y, ".fvmrc": '{"flutter": "3.50.4"}'}))
        self.assertIn("flutter 3.44.0", self.only({"pubspec.yaml": Y.replace("  sdk: ^3.9.0\n", "  sdk: ^3.9.0\n  flutter: '>=3.44.0'\n")}))

    def test_advice_fits_the_version(self):
        def advice(v, *a):
            self.only({"package.json": {"dependencies": {"vue": v}}})
            r = self.flow("stack", *a)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout

        new, old = advice("3.5.48"), advice("3.4.2")
        self.assertIn("## From 3.5", new)
        self.assertNotIn("## Before 3.5", new)
        self.assertIn("## Before 3.5", old)
        self.assertNotIn("## From 3.5", old)
        self.assertIn("## From 3.4", old)
        [self.assertIn("## Avoid", x) for x in (new, old)]
        self.assertNotIn("checked:", new)
        self.assertNotIn("newer than the advice", new)
        self.assertIn("newer than the advice, which was checked up to 3.5.48", advice("3.6.0"))
        self.assertIn("newer than the advice", advice("4.0.0"))
        self.assertIn("## From 3.5", advice("3.4.2", "--version", "vue=3.5"))
        self.assertIn("must look like", self.flow("stack", "--version", "vue").stderr)
        x = advice("latest")
        self.assertIn("not written down", x)
        self.assertIn("## Before 3.5", x)
        self.assertIn("## From 3.5", x)
        self.conf(self.r, versions={"vue": "3.3"})
        self.assertIn("vue 3.3 (settings)", self.seen())

    def test_between_two_versions(self):
        for v, yes, no in (
            ("3.44.0", ("## From 3.44", "## Before 3.47"), ("## From 3.47, before 3.50", "## From 3.50")),
            ("3.47.2", ("## From 3.47, before 3.50",), ("## Before 3.47", "## From 3.50")),
            ("3.50.4", ("## From 3.50",), ("## From 3.47, before 3.50",)),
        ):
            out = st.Stack(self.r, [], F / "flutter.md", v).advice()
            [self.assertIn(x + "\n", out, v) for x in yes]
            [self.assertNotIn(x + "\n", out, v) for x in no]

    def test_monorepo(self):
        out = self.only({"apps/a/package.json": {"dependencies": {"vue": "3.5.1"}}, "apps/b/package.json": {"dependencies": {"vue": "3.4.1"}}})
        self.assertIn("vue 3.4.1", out)
        self.assertIn("--version vue=3.5.1", self.flow("stack").stdout)
        self.assertIn("vue 3.5.7", self.only({"package.json": {"dependencies": {"vue": "3.5.7"}}, "docs/old/package.json": {"dependencies": {"vue": "3.2.0"}}}))

    def test_no_stack(self):
        self.only({"a.txt": "x"})
        self.assertIn("no stack flavor fits", self.flow("stack").stdout)

    def test_own_flavor(self):
        d = self.r / ".triplepstack/flavors"
        d.mkdir(parents=True)
        (d / "vue.md").write_text("---\nversion: npm:vue\n---\n# Mine\n\nHouse rules\n")
        (d / "vue.json").write_text(json.dumps([{"id": "x", "files": "*.vue", "bad": "BAD", "say": "no"}]))
        out = self.only({"package.json": {"dependencies": {"vue": "3.5.1"}}})
        self.assertIn("vue.md", out)
        self.assertIn("House rules", self.flow("stack").stdout)
        (d / "mine.md").write_text('---\nmatch:\n  - package.json contains "vue"\n---\n# Two\n')
        self.assertIn("mine (version unknown)", self.seen())

    def test_gate(self):
        self.put(**{"package.json": {"dependencies": {"vue": "3.5.1"}}, "src/Old.vue": '<template><p v-html="a" /></template>\n'})
        sh("git add -A && git commit -qm x && git branch -f main", self.r)
        self.put(**{"src/New.vue": '<template>\n  <p v-html="a" />\n</template>\n'})
        p = self.r / "src/Old.vue"
        p.write_text(p.read_text() + "<style></style>\n")
        self.brief(size="small")
        self.runtests()
        self.assertIn("src/New.vue:2 vue/v-html", self.flow("spots").stdout)
        # Default antipatterns="tell" advises without blocking.
        out = self.ok("proof")
        self.assertIn("known antipatterns, so tell the user: src/New.vue:2 vue/v-html", out)
        # Opting into antipatterns="must_fix" enforces fixing or documenting in allowed.
        self.conf(self.r, antipatterns="must_fix")
        self.runtests()
        out = self.no("proof", "src/New.vue:2 vue/v-html")
        self.assertNotIn("Old.vue:1", out, "a line that did not change is left alone")
        self.assertNotIn("vue/v-html src/Old.vue", out)
        self.assertIn('add "vue/v-html src/New.vue"', out)
        self.brief(size="small", allowed={"vue/v-html src/New.vue": " "})
        self.no("proof", "vue/v-html")
        self.brief(size="small", allowed={"vue/v-html src/New.vue": "sanitized in clean()"})
        out = self.ok("proof")
        self.assertIn("kept on purpose, so tell the user: src/New.vue:2 vue/v-html (sanitized in clean())", out)
        self.assertIn("kept, sanitized", self.flow("spots").stdout)
        self.conf(self.r, antipatterns="no")
        self.assertEqual(self.flow("settings").returncode, 1)

    def test_reviewer_gets_the_advice(self):
        self.put(**{"package.json": {"dependencies": {"vue": "3.4.1"}}})
        self.brief()
        r = self.flow("review", "codex", env=t.Review.fake(self, "codex"))
        self.assertEqual(r.returncode, 0, r.stderr)
        x = json.loads(Path(self.seen).read_text())["stdin"]
        self.assertIn("## Before 3.5", x)
        self.assertNotIn("## From 3.5", x)


class Pages(unittest.TestCase):
    def test_match_only_flavors_load_on_their_files(self):
        for n, file in (
            ("rust", "Cargo.toml"),
            ("jvm", "pom.xml"),
            ("dotnet", "api/Api.csproj"),
            ("rails", "config/application.rb"),
            ("sql-migrations", "db/migrations/001.sql"),
            ("docker", "Dockerfile"),
            ("terraform", "infra/main.tf"),
            ("kubernetes", "charts/app/Chart.yaml"),
        ):
            h = st.header(F / f"{n}.md")
            self.assertTrue(h["checked"] and h["news"] and h["match"], n)
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / file
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("x\n")
                self.assertTrue(st.Stack(Path(d), [file], F / f"{n}.md", None).used, n)
                self.assertFalse(st.Stack(Path(d), ["README.md"], F / f"{n}.md", None).used, n)

    def test_versions_of_rust_java_dotnet_and_rails(self):
        cases = (
            ("rust", {"Cargo.toml": '[package]\nname = "a"\nrust-version = "1.78"\n'}, "1.78"),
            ("rust", {"Cargo.toml": "[package]\n", "rust-toolchain.toml": '[toolchain]\nchannel = "1.85.0"\n'}, "1.85.0"),
            ("jvm", {"pom.xml": "<properties><maven.compiler.release>21</maven.compiler.release></properties>"}, "21"),
            ("jvm", {"build.gradle.kts": "java { toolchain { languageVersion = JavaLanguageVersion.of(17) } }"}, "17"),
            ("jvm", {"build.gradle": "sourceCompatibility = '1.8'"}, "8"),
            ("dotnet", {"api/Api.csproj": "<TargetFramework>net8.0</TargetFramework>"}, "8.0"),
            ("dotnet", {"Lib.csproj": "<TargetFrameworks>netstandard2.0;net9.0;net10.0</TargetFrameworks>"}, "9.0"),
            ("rails", {"Gemfile": "gem 'rails', '~> 7.1'\n", "Gemfile.lock": "GEM\n  specs:\n    rails (8.0.2)\n"}, "8.0.2"),
            ("rails", {"Gemfile": 'gem "rails", "~> 7.1.0"\n'}, "7.1.0"),
        )
        for name, files, want in cases:
            with tempfile.TemporaryDirectory() as d:
                for rel, text in files.items():
                    (Path(d) / rel).parent.mkdir(parents=True, exist_ok=True)
                    (Path(d) / rel).write_text(text)
                found = st.Stack(Path(d), sorted(files), F / f"{name}.md", None)
                self.assertTrue(found.used, name)
                self.assertEqual(found.version, want, f"{name} {files}")
        # The sections for other versions are left out.
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pom.xml").write_text("<java.version>21</java.version>")
            advice = st.Stack(Path(d), ["pom.xml"], F / "jvm.md", None).advice()
            self.assertIn("## From 21, before 24", advice)
            self.assertNotIn("## Before 17", advice)
            self.assertNotIn("## From 25", advice)

    def test_every_flavor_is_well_formed(self):
        for n in NAMES + ("rust", "jvm", "dotnet", "rails"):
            text = (F / f"{n}.md").read_text()
            h = st.header(F / f"{n}.md")
            self.assertTrue(h["version"] and h["checked"] and h["news"], n)
            for head in re.findall(r"(?m)^## .*$", text):
                if re.search(r"\d", head):
                    self.assertRegex(head, r"^## (From \d[\d.]*(, before \d[\d.]*)?|Before \d[\d.]*)$", n)


if __name__ == "__main__":
    s = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (Spots, Versions, Pages))
    sys.exit(not unittest.TextTestRunner().run(s).wasSuccessful())
