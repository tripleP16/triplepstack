import json
import sys
import unittest
from pathlib import Path
import test_flow as t
from test_flex import FlexBase
from test_flow import sh


class Ticket(FlexBase):
    def one(self, text):
        return self.flow("ticket", text)

    def begin(self, *a, **parts):
        r = self.start("--ticket", "ABC-12", *a)
        self.assertEqual(r.returncode, 0, r.stderr)
        b = self.get("brief.json")
        b.update(parts)
        self.js("brief.json", b)
        return r

    def copy(self):
        (self.r / ".flow/ticket.md").write_text("copy")

    def test_links_and_keys(self):
        for text, key, tracker in (
            ("https://linear.app/acme/issue/abc-12/fix-the-thing", "ABC-12", "linear"),
            ("https://linear.app/acme/issue/ABC-12", "ABC-12", "linear"),
            ("<https://linear.app/acme/issue/ABC-12?x=1#c>", "ABC-12", "linear"),
            ("https://acme.atlassian.net/browse/SHOP-7", "SHOP-7", "jira"),
            ("https://acme.atlassian.net/browse/SHOP-7?focusedCommentId=1", "SHOP-7", "jira"),
            ("https://acme.atlassian.net/jira/software/projects/SHOP/boards/3?selectedIssue=SHOP-7", "SHOP-7", "jira"),
            ("https://jira.acme.com/browse/A2B-9", "A2B-9", "jira"),
            ("https://acme.atlassian.net/jira/software/c/projects/SHOP/issues/SHOP-7?jql=x", "SHOP-7", "jira"),
        ):
            r = self.one(text)
            self.assertEqual(r.returncode, 0, text + r.stderr)
            self.assertIn(f"{key}: {tracker}", r.stdout)
            path = r.stdout.split("how to read it: ")[1].splitlines()[0]
            self.assertTrue(Path(path).is_file())
            self.assertIn("0-ticket.md", r.stdout)
        r = self.one("abc-12")
        self.assertIn("ABC-12: tracker unknown", r.stdout)
        self.assertIn("ask the user", r.stdout)
        self.conf(self.r, tracker="jira")
        self.assertIn("ABC-12: jira", self.one("abc-12").stdout)
        self.assertIn("ABC-12: linear", self.one("https://linear.app/a/issue/ABC-12").stdout)

    def test_second_start_says_where_the_ticket_copy_went(self):
        r = self.begin()
        self.assertIn("Record part of", r.stdout)
        self.copy()
        r = self.begin()
        self.assertIn("it held a .flow/ticket.md", r.stdout)
        self.assertFalse((self.r / ".flow/ticket.md").exists())
        self.assertIn("Read part of", self.one("ABC-12").stdout)

    def test_not_a_ticket(self):
        for text in (
            "fix the login",
            "https://github.com/a/b/pull/3",
            "https://linear.app/acme/project/x-12",
            "ABC-",
            "123",
            "https://linear.app.evil.com/a/issue/ABC-1",
            "ABC-12; rm -rf x",
        ):
            r = self.one(text)
            self.assertEqual(r.returncode, 1, text + r.stdout)
            self.assertIn("is not a Jira, Linear, GitHub, GitLab or Azure Boards ticket", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_existing_branch_is_shown(self):
        sh("git branch feature/abc-12-x; git branch feature/ABC-123-y", self.r)
        out = self.one("ABC-12").stdout
        self.assertIn("feature/abc-12-x", out)
        self.assertNotIn("ABC-123", out)

    def test_several_tickets(self):
        self.start("--ticket", "ABC-1", "--ticket", "https://linear.app/a/issue/ABC-2")
        self.assertEqual([x["key"] for x in self.get("brief.json")["tickets"]], ["ABC-1", "ABC-2"])

    def test_no_ticket_changes_nothing(self):
        self.start("--stages", "pr")
        self.assertNotIn("tickets", self.get("brief.json"))
        (self.r / ".flow/pr.md").write_text("ok")
        self.ok("pr")

    def test_criteria_must_be_covered(self):
        C = [{"topic": x, "status": "decided"} for x in t.TOPICS]
        self.begin(checklist=C, done_when=[{"text": "x"}])
        self.no("refine", "no copy of the ticket")
        self.copy()
        self.no("refine", "not in the brief yet")
        crit = {"AC1": "one", "AC2": "two"}
        self.begin(checklist=C, criteria=crit, done_when=[{"text": "x", "from": "AC1"}])
        self.copy()
        self.no("refine", "criterion AC2 is neither")
        self.begin(checklist=C, criteria=crit, done_when=[{"text": "x", "from": "AC1"}], dropped={"AC2": " "})
        self.copy()
        self.no("refine", "criterion AC2")
        self.begin(checklist=C, criteria=crit, done_when=[{"text": "x", "from": "AC1"}], dropped={"AC2": "user moved it"})
        self.copy()
        self.ok("refine")
        self.begin(checklist=C, criteria=crit, done_when=[{"text": "x", "from": ["AC1", "AC2"]}])
        self.copy()
        self.ok("refine")
        self.begin(checklist=C, criteria=crit, done_when=[{"text": "x", "from": ["AC1", "AC2", "AC9"]}])
        self.copy()
        self.no("refine", "points to 'AC9'")
        self.begin(checklist=C, criteria={}, done_when=[])
        self.copy()
        self.no("refine", "agree on done_when")

    def test_short_runs_check_it_too(self):
        self.begin("--mode", "debug", "--check", f"test={t.TEST_CMD}", criteria={"AC1": "one"})
        self.copy()
        self.runtests()
        self.broke()
        self.no("proof", "criterion AC1")
        self.begin("--stages", "pr", criteria={"AC1": "one"})
        self.copy()
        (self.r / ".flow/pr.md").write_text("ABC-12")
        self.no("pr", "criterion AC1")

    def test_pr_names_the_ticket(self):
        ok = dict(criteria={"AC1": "one", "AC2": "two"}, done_when=[{"text": "x", "from": "AC1"}], dropped={"AC2": "later, in ABC-40"})
        self.begin("--stages", "pr", **ok)
        self.copy()
        p = self.r / ".flow"
        (p / "pr-1.md").write_text("ABC-123")
        self.no("pr", "no PR text names the ticket ABC-12")
        (p / "pr-1.md").write_text("Part of ABC-12.")
        out = self.ok("pr")
        self.assertIn("AC2 is not part of this change", out)
        self.assertIn("later, in ABC-40", out)
        (p / "pr-2.md").write_text("more")
        self.no("pr", "pr-2.md does not name")
        (p / "pr-2.md").write_text("Fixes abc-12")
        self.ok("pr")

    def test_reviewer_sees_the_criteria(self):
        (self.r / "new.py").write_text("1\n")
        self.begin("--mode", "review", criteria={"AC1": "orders load in one second"})
        r = self.flow("review", "codex", env=t.Review.fake(self, "codex"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("orders load in one second", json.loads(Path(self.seen).read_text())["stdin"])

    def test_github_issues(self):
        sh("git remote add origin git@github.com:Acme/shop.git", self.r)
        for text, key in (
            ("#12", "#12"),
            ("https://github.com/acme/shop/issues/12", "#12"),
            ("https://github.com/acme/shop/issues/12#issuecomment-9", "#12"),
            ("<https://github.com/other/lib/issues/3>", "other/lib#3"),
            ("other/lib#3", "other/lib#3"),
            ("Acme/shop#12", "#12"),
            ("https://ghe.acme.com/acme/shop/issues/4?x=1", "#4"),
        ):
            r = self.one(text)
            self.assertEqual(r.returncode, 0, text + r.stderr)
            self.assertIn(f"{key}: github", r.stdout)
            self.assertTrue(Path(r.stdout.split("how to read it: ")[1].splitlines()[0]).is_file())
        for url in ("https://github.com/acme/shop.git", "ssh://git@github.com/acme/shop"):
            sh(["git", "remote", "set-url", "origin", url], self.r)
            self.assertTrue(self.one("https://github.com/acme/shop/issues/12").stdout.startswith("#12:"), url)
        for text in (
            "https://github.com/acme/shop/issues",
            "https://github.com/acme/shop/pull/12",
            "#",
            "#1x",
        ):
            r = self.one(text)
            self.assertEqual(r.returncode, 1, text + r.stdout)
            self.assertNotIn("Traceback", r.stderr)
        sh("git remote set-url origin git@gitlab.com:acme/web/shop.git", self.r)
        for text, key in (
            ("#12", "#12"),
            ("https://gitlab.com/acme/web/shop/-/issues/12", "#12"),
            ("https://gitlab.com/acme/web/shop/issues/12", "#12"),
            ("acme/web/shop#12", "#12"),
            ("acme/web/lib#3", "acme/web/lib#3"),
            ("https://git.acme.dev/ops/infra/-/issues/9", "ops/infra#9"),
        ):
            r = self.one(text)
            self.assertEqual(r.returncode, 0, text + r.stderr)
            self.assertIn(f"{key}: gitlab", r.stdout)
            self.assertTrue(r.stdout.split("how to read it: ")[1].splitlines()[0].endswith("trackers/gitlab.md"))

    def test_azure_boards_items(self):
        for text in ("AB#123", "ab#123", "https://dev.azure.com/acme/Shop/_workitems/edit/123", "https://acme.visualstudio.com/Shop/_workitems/edit/123/?x=1"):
            r = self.one(text)
            self.assertEqual(r.returncode, 0, text + r.stderr)
            self.assertIn("AB#123: azure", r.stdout)
            self.assertTrue(r.stdout.split("how to read it: ")[1].splitlines()[0].endswith("trackers/azure.md"))
        for text in ("AB#", "AB#12x", "https://dev.azure.com/acme/Shop/_workitems/edit/"):
            r = self.one(text)
            self.assertEqual(r.returncode, 1, text + r.stdout)
            self.assertNotIn("Traceback", r.stderr)
        sh("git branch ab-123-order; git branch feature/AB123-x; git branch ab-1234-no", self.r)
        self.assertEqual(sorted(self.one("AB#123").stdout.split("already exist: ")[1].splitlines()[0].split(", ")), ["ab-123-order", "feature/AB123-x"])
        sys.path.insert(0, str(Path(t.FLOW).parent))
        import tickets

        for text in ("Fixes AB#123.", "see https://dev.azure.com/acme/Shop/_workitems/edit/123"):
            self.assertTrue(tickets.names_ticket("AB#123", text), text)
        for text in ("AB#1234", "XAB#123", "#123"):
            self.assertFalse(tickets.names_ticket("AB#123", text), text)

    def test_github_branches(self):
        sh(
            "git branch 12-order; git branch feature/12-x; git branch 112-no; git branch release-2026-12; git branch v12-y; git branch issue-12; git branch 123-z; git branch feature/120-z",
            self.r,
        )
        out = self.one("#12").stdout
        self.assertEqual(sorted(out.split("already exist: ")[1].splitlines()[0].split(", ")), ["12-order", "feature/12-x", "issue-12"])

    def test_github_pr_text(self):
        ok = dict(criteria={"AC1": "one"}, done_when=[{"text": "x", "from": "AC1"}])
        p = self.r / ".flow/pr.md"
        for key, good, bad in (
            ("#12", ("Fixes #12", "fixes gh-12.", "See https://github.com/a/b/issues/12"), ("#123", "other/lib#12", "12", "/issues/120")),
            ("other/lib#3", ("Part of Other/lib#3", "https://github.com/other/lib/issues/3"), ("#3", "my-other/lib#33", "another/lib#3")),
        ):
            r = self.start("--ticket", key, "--stages", "pr")
            self.assertEqual(r.returncode, 0, r.stderr)
            b = self.get("brief.json")
            b.update(ok)
            self.js("brief.json", b)
            self.copy()
            for text in good:
                p.write_text(text)
                self.ok("pr")
            for text in bad:
                p.write_text(text)
                self.no("pr", f"no PR text names the ticket {key}")

    def test_empty_project(self):
        d = Path(self.t.name) / "new"
        d.mkdir()
        sh("git init -q -b main", d)
        import subprocess

        r = subprocess.run([sys.executable, t.FLOW, "start", "--goal", "g"], cwd=d, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no commit yet", r.stderr)

    def test_ticket_settings(self):
        for k in ({"tracker": "trello"}, {"ticket_updates": "always"}):
            self.conf(self.r, **k)
            self.assertEqual(self.flow("settings").returncode, 1)


if __name__ == "__main__":
    sys.exit(not unittest.TextTestRunner(verbosity=1).run(unittest.TestLoader().loadTestsFromTestCase(Ticket)).wasSuccessful())
