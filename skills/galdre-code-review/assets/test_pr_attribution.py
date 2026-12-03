"""Tests of the per-PR attribution of findings: the blame listing, the `**PR:**` bullet parser, and the counts, the PR
table and the Merge order tab that status.py and build.py make from the bullets and the config's `prs`, in both modes.
No script generates a verdict on a PR.
Run: cd assets && python3 -m unittest test_pr_attribution"""
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import pr_attribution  # noqa: E402
import status  # noqa: E402


def sh(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, path, text, msg):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text)
    sh(repo, "add", "-A")
    sh(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg)
    return sh(repo, "rev-parse", "HEAD")


# The report below is in the label format: a config that reads it gives `labels`.
LABELS = [{"name": "Open Question", "cls": "eye"}, {"name": "Required", "cls": "rqd"},
          {"name": "Optional", "cls": "opt"}]

REPORT = """# Review

## 1. Scope

Text.

## 2. Findings

### 2.1 [Required] The first finding
- **Severity:** High. **Status:** Code reading.
- **PR:** #2 (also #1).
- **Where:**
  - `src/a.txt:1-4`
- **Problem:** Text.

### 2.2 [Optional] The second finding
- **Severity:** Low. **Status:** Code reading.
- **PR:** #1.
- **Where:**
  - `S/a.txt:1`, `:3-4`
- **Problem:** Text.

### 2.3 [Open Question] The third finding
- **Severity:** Low. **Status:** Code reading.
- **PR:** #1.
- **Where:**
  - `src/gone.txt:1`
- **Problem:** Text.

## 3. Citations at the new head

| Finding | At the reviewed commit | At the new head | Kind |
|---|---|---|---|
| 2.3 | src/gone.txt:1 | `src/a.txt:2` | drift |
"""


class AttributionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        ws = self.ws = Path(self.tmp.name)
        repo = ws / "repo"
        repo.mkdir()
        sh(repo, "init", "-q")
        self.base = commit(repo, "src/a.txt", "m1\nm2\nm3\nm4\n", "master")
        commit(repo, "src/a.txt", "p1\nm2\nm3\nm4\n", "pr 1")
        self.head1 = sh(repo, "rev-parse", "HEAD")
        self.head2 = commit(repo, "src/a.txt", "p1\nm2\nq3\nq4\n", "pr 2")
        (ws / "final-report.md").write_text(REPORT)
        self.cfg = {"repo_dir": "repo", "reviewed_sha": self.head2, "report": "final-report.md",
                    "prs_base": self.base, "path_aliases": {"S/": "src/"}, "labels": LABELS,
                    "prs": [{"pr": 1, "graded_head": self.head1}, {"pr": 2, "graded_head": self.head2}]}
        (ws / "review.json").write_text(json.dumps(self.cfg))

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self):
        pr_attribution.main([str(self.ws / "review.json")])
        return json.loads((self.ws / "pr-attribution.json").read_text())

    def test_blame_maps_lines_to_prs_and_master(self):
        r = self.run_it()
        self.assertEqual(r["2.1"]["totals"], {"#2": 2, "#1": 1, "master": 1})
        self.assertEqual(r["2.2"]["totals"], {"#1": 1, "#2": 2})
        self.assertEqual(r["2.2"]["citations"][0]["citation"], "src/a.txt:1")

    def test_citation_table_replaces_where(self):
        r = self.run_it()
        self.assertEqual(r["2.3"]["source"], "citation table")
        self.assertEqual(r["2.3"]["totals"], {"master": 1})
        self.assertEqual(r["2.3"]["unresolved"], [])

    def test_explicit_commits_and_commit_outside_prs(self):
        self.cfg["prs"] = [{"pr": 2, "commits": [self.head2]}]
        del self.cfg["prs_base"]
        (self.ws / "review.json").write_text(json.dumps(self.cfg))
        r = self.run_it()
        self.assertEqual(r["2.1"]["totals"], {"#2": 2, pr_attribution.NOT_IN_PR: 2})

    def test_listing_names_unresolved_citations(self):
        self.cfg["reviewed_sha"] = self.head1
        (self.ws / "final-report.md").write_text(REPORT.replace("`src/a.txt:2`", "`src/a.txt:9`"))
        (self.ws / "review.json").write_text(json.dumps(self.cfg))
        self.run_it()
        self.assertIn("UNRESOLVED src/a.txt:9 (lines out of range", (self.ws / "pr-attribution.txt").read_text())


class BulletTest(unittest.TestCase):
    CFG = {"prs": [{"pr": 1}, {"pr": 2}, {"pr": 3}]}

    def test_load_pr_tags(self):
        self.assertEqual(build.load_pr_tags(REPORT)["2.1"], {"primary": "#2", "also": ["#1"]})

    def test_malformed_and_repeated_bullets_fail(self):
        with self.assertRaises(SystemExit):
            build.load_pr_tags(REPORT.replace("- **PR:** #1.\n- **Where:**\n  - `S/", "- **PR:** 87.\n- **Where:**\n  - `S/"))
        with self.assertRaises(SystemExit):
            build.load_pr_tags(REPORT.replace("- **PR:** #2 (also #1).", "- **PR:** #2.\n- **PR:** #1."))

    def test_the_label_mode_counts_the_findings_not_done_and_generates_no_verdict(self):
        # 2.1 Required, primary #2 (also #1); 2.2 Optional, primary #1; 2.3 Open Question, primary #1: all not done
        by, seen = status.pr_findings(REPORT, self.CFG)
        self.assertEqual(seen, ["#1", "#2", "#3"])
        self.assertEqual([(n, lab) for n, lab, _, _ in by["#1"]["primary"]], [("2.2", "Optional"), ("2.3", "Open Question")])
        self.assertEqual([n for n, _, _, _ in by["#1"]["touch"]], ["2.1", "2.2", "2.3"])
        self.assertEqual([(n, lab) for n, lab, _, _ in by["#2"]["primary"]], [("2.1", "Required")])
        self.assertEqual(by["#3"], {"primary": [], "touch": []})
        block = status.prfind_block(REPORT, self.CFG)
        self.assertEqual(block.split("\n")[2:], [
            "Findings not done, by the PR their `PR` bullet names: as primary (where the cause lives), and as primary "
            "or also (where a necessary part lives), counted by label.", "",
            "| PR | Not done, primary | Not done, primary or also |", "|---|---|---|",
            "| #1 | 1 Open Question, 1 Optional (2.2, 2.3) | 1 Open Question, 1 Required, 1 Optional |",
            "| #2 | 1 Required (2.1) | 1 Required |", "| #3 | none | none |", "", "<!-- prfind:end -->"])
        for word in ("Verdict", "APPROVE", "Waits", "wait"):
            self.assertNotIn(word, block)

    def test_no_verdict_when_no_finding_is_left_either(self):
        done = REPORT
        for bullet in ("- **PR:** #2 (also #1).", "- **PR:** #1.\n- **Where:**\n  - `S/", "- **PR:** #1.\n- **Where:**\n  - `src/gone"):
            self.assertEqual(done.count(bullet), 1, bullet)
            done = done.replace(bullet, "- **At abc1234:** FIXED. Text.\n" + bullet)
        block = status.prfind_block(done, self.CFG)
        self.assertIn("| #1 | none | none |", block)
        for word in ("Verdict", "APPROVE", "Waits", "wait"):
            self.assertNotIn(word, block)

    def test_a_finding_that_is_done_is_not_counted(self):
        report = REPORT.replace("- **PR:** #2 (also #1).", "- **At abc1234:** FIXED. Text.\n- **PR:** #2 (also #1).")
        by, _ = status.pr_findings(report, self.CFG)
        self.assertEqual(by["#2"], {"primary": [], "touch": []})


# The same review in the axes format: 2.1 is High, 2.2 is Low, 2.3 is an Open Question, 2.4 is a Settled record.
AXES_REPORT = """# Review

## 1. Scope

Text.

### 1.2 Summary

<!-- prfind:begin -->
<!-- prfind:end -->

<!-- prs:begin -->
<!-- prs:end -->

### 1.3 Context and ratings

<!-- ratings:begin -->
<!-- ratings:end -->

## 2. Findings

### 2.1 The first finding.

- **Consequence:** Wrong. A feature fails.
- **Reached:** Common. Every save of a record.
- **Fix:** Local. Change one function.
- **Evidence:** Code reading. **Change:** NEW.
- **PR:** #2 (also #1).
- **Where:**
  - `src/a.txt:1-4`
- **Problem:** Text.

### 2.2 The second finding.

- **Consequence:** Friction. A name repeats.
- **Reached:** Common. Every reader of the file.
- **Fix:** Line. Rename it.
- **Evidence:** Code reading. **Change:** NEW.
- **PR:** #1.
- **Where:**
  - `S/a.txt:1`, `:3-4`
- **Problem:** Text.

### 2.3 [Open Question] The third finding.

- **Evidence:** Code reading.
- **PR:** #1.
- **Who answers:** the product owner.
- **Where:**
  - `src/a.txt:2`
- **Problem:** Text.

### 2.4 The owner chose it.

- **Evidence:** Settled.
- **PR:** #2.
- **Problem:** A choice.

## 3. Checked and found correct

### 3.1 The guard.

The guard holds on every route.
"""
STATUS_MARKERS = "### 1.2 Summary\n\n<!-- status:begin -->\n<!-- status:end -->\n"


def axes_names(report):
    rules = build.load_rules(build.ASSETS / "priority.json")
    return build.rating_names(build.rate_findings(report, rules)[0]), build.label_order(rules)


def gh_answer(cfg):
    """A recorded answer in place of the query to GitHub: every PR open, at the head that the review graded."""
    return {f"p{p['pr']}": {"title": f"The change of PR {p['pr']}", "state": "OPEN", "isDraft": False, "mergedAt": None,
                            "headRefOid": p["graded_head"], "mergeCommit": None} for p in cfg["prs"]}


def fake_svg(source, key):
    """In place of a run of reladraw: the source of the diagram, so that a test can read what would be drawn."""
    return f"<svg data-key='{key}'>{source}</svg>"


class WorkspaceCase(unittest.TestCase):
    """A workspace with a repository of two stacked PRs, a report and a config. No test of its own."""
    REPORT_TEXT, EXTRA = AXES_REPORT, {}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        ws = self.ws = Path(self.tmp.name)
        repo = ws / "repo"
        repo.mkdir()
        sh(repo, "init", "-q")
        self.base = commit(repo, "src/a.txt", "m1\nm2\nm3\nm4\n", "master")
        self.head1 = commit(repo, "src/a.txt", "p1\nm2\nm3\nm4\n", "pr 1")
        self.head2 = commit(repo, "src/a.txt", "p1\nm2\nq3\nq4\n", "pr 2")
        self.cfg = {"title": "A review", "page_title": "A Review", "repo": "owner/repo", "repo_dir": "repo",
                    "reviewed_sha": self.head2, "report": "final-report.md", "coverage": {"skip": "a test workspace"},
                    "howto": ["How to read the page."], "views": [], "forbidden": ["/Users/", "/home/"],
                    "prs_base": self.base, "path_aliases": {"S/": "src/"},
                    "prs": [{"pr": 1, "graded_head": self.head1, "verdict": "the owner said: merge it",
                             "verdict_at": self.head1},
                            {"pr": 2, "graded_head": self.head2, "recommendation": "not ready: 2.1 is open"}],
                    **self.EXTRA}
        self.write(self.REPORT_TEXT)
        self.real_gh, status.gh_prs = status.gh_prs, gh_answer
        self.real_render, build.render_reladraw = build.render_reladraw, fake_svg

    def tearDown(self):
        status.gh_prs, build.render_reladraw = self.real_gh, self.real_render
        self.tmp.cleanup()

    def write(self, text, **cfg):
        (self.ws / "final-report.md").write_text(text)
        (self.ws / "review.json").write_text(json.dumps({**self.cfg, **cfg}))

    def report(self):
        return (self.ws / "final-report.md").read_text()

    def run_status(self):
        with redirect_stdout(io.StringIO()):
            status.main(str(self.ws / "review.json"))
        return self.report()

    def build(self):
        with redirect_stdout(io.StringIO()):
            build.main(str(self.ws / "review.json"))

    def docs(self):
        self.build()
        html = (self.ws / "review.html").read_text()
        return json.loads(re.search(r'<script id="docs" type="application/json">(.*?)</script>', html, re.S).group(1))

    def refused(self, fn, *words):
        with self.assertRaises(SystemExit) as cm:
            with redirect_stdout(io.StringIO()):
                fn()
        for w in words:
            self.assertIn(w, str(cm.exception))

    def export(self, call):
        """The result of `call`, a JavaScript expression over E (export.js) and d (the page's data), from a build in
        the folder layout."""
        (self.ws / "review.json").write_text(json.dumps({**json.loads((self.ws / "review.json").read_text()),
                                                         "layout": "folder"}))
        self.build()
        script = ("const E = require(process.argv[1]); const d = JSON.parse(require('fs').readFileSync(process.argv[2], "
                  f"'utf8')); process.stdout.write({call});")
        return subprocess.run(["node", "-e", script, str(build.ASSETS / "export.js"), str(self.ws / "site" / "review.json")],
                              check=True, capture_output=True, text=True).stdout


class DecisionCases:
    """The user's decision on a PR, with the commit at which the user made it: in the PR table and in the Merge order
    tab. For a workspace case of either mode."""

    def decided(self, at, commits=None):
        """The decision cell of #1 in the table and the decision in the tab, for a decision made at `at`; `commits`
        are the commits of #1 as GitHub lists them, when the recorded answer holds them."""
        def answer(cfg):
            out = gh_answer(cfg)
            if commits is not None:
                out["p1"]["commits"] = {"nodes": [{"commit": {"oid": c}} for c in commits]}
            return out
        status.gh_prs = answer
        self.write(self.REPORT_TEXT, prs=[{**self.cfg["prs"][0], "verdict_at": at}, self.cfg["prs"][1]])
        text = self.run_status()
        cell = re.search(r"^\| #1 \| `.*\| ([^|]+) \|$", text, re.M).group(1)
        doc = self.docs()["views"][0]["items"][0]["md"]
        in_tab = doc.split("### The user's decision on #1\n\n")[1].split("\n")[0]
        self.assertEqual(cell, in_tab)
        return cell

    def test_a_decision_shows_its_commit(self):
        self.assertEqual(self.decided(self.head1), f"the owner said: merge it (decided at `{self.head1[:11]}`)")
        self.assertEqual(self.decided(self.head1[:9]), f"the owner said: merge it (decided at `{self.head1[:9]}`)")

    def test_a_decision_on_a_pr_that_has_moved_says_so(self):
        old, older = self.base, "d" * 40
        at = f"the owner said: merge it (decided at `{old[:11]}`; the PR has "
        # GitHub's list of the PR's commits holds the commit of the decision: the newer ones are counted
        self.assertEqual(self.decided(old, [old, self.head1]), at + "1 newer commit)")
        self.assertEqual(self.decided(old, [older, old, "e" * 40, "f" * 40, self.head1]), at + "3 newer commits)")
        # no list, or a list without that commit (a rebase), or a list that does not end at the head: no number
        self.assertEqual(self.decided(old), at + "newer commits)")
        self.assertEqual(self.decided(old, [older, self.head1]), at + "newer commits)")
        self.assertEqual(self.decided(old, [old, older]), at + "newer commits)")

    def test_a_decision_without_its_commit_and_a_commit_without_a_decision_are_refused(self):
        one, two = self.cfg["prs"]
        self.run_status()
        for entry, words in (({k: v for k, v in one.items() if k != "verdict_at"}, ("#1", "verdict", "no verdict_at")),
                             ({k: v for k, v in one.items() if k != "verdict"}, ("#1", "verdict_at", "no verdict")),
                             ({**one, "verdict_at": "the newest head"}, ("#1", "verdict_at", "commit"))):
            self.write(self.report(), prs=[entry, two])
            self.refused(self.build, *words)
            self.refused(self.run_status, *words)
            # a review whose config lists one PR has no Merge order tab, and its decision is checked all the same
            self.write(self.report(), prs=[entry])
            self.refused(self.build, *words)

    def test_no_script_changes_a_recorded_decision(self):
        before = json.loads((self.ws / "review.json").read_text())["prs"]
        self.decided(self.base, [self.base, self.head1])
        after = json.loads((self.ws / "review.json").read_text())["prs"]
        self.assertEqual((after[0]["verdict"], after[0]["verdict_at"]), (before[0]["verdict"], self.base))


class AxesModeTest(DecisionCases, WorkspaceCase):
    """Per-PR attribution in the axes mode: the suggested priority stands where the label mode has the label."""

    def test_the_listing_gives_each_finding_its_priority(self):
        with redirect_stdout(io.StringIO()):
            pr_attribution.main([str(self.ws / "review.json")])
        r = json.loads((self.ws / "pr-attribution.json").read_text())
        self.assertEqual({n: f["label"] for n, f in r.items()},
                         {"2.1": "High", "2.2": "Low", "2.3": "Open Question", "2.4": None, "3.1": None})
        self.assertEqual(r["2.1"]["totals"], {"#2": 2, "#1": 1, "master": 1})
        text = (self.ws / "pr-attribution.txt").read_text()
        self.assertIn("## 2.1 [High] The first finding.", text)
        self.assertIn("## 2.4 [no priority] The owner chose it.", text)
        self.assertNotIn("no label", text)

    def test_findings_not_done_are_counted_by_priority_and_no_verdict_is_generated(self):
        names, order = axes_names(AXES_REPORT)
        by, seen = status.pr_findings(AXES_REPORT, self.cfg, names)
        self.assertEqual(seen, ["#1", "#2"])
        self.assertEqual([(n, lab) for n, lab, _, _ in by["#2"]["primary"]], [("2.1", "High")])
        self.assertEqual([(n, lab) for n, lab, _, _ in by["#1"]["primary"]], [("2.2", "Low"), ("2.3", "Open Question")])
        self.assertEqual([n for n, _, _, _ in by["#1"]["touch"]], ["2.1", "2.2", "2.3"])
        block = status.prfind_block(AXES_REPORT, self.cfg, names, order)
        self.assertEqual(block.split("\n")[2:], [
            "Findings not done, by the PR their `PR` bullet names: as primary (where the cause lives), and as primary "
            "or also (where a necessary part lives), counted by suggested priority.", "",
            "| PR | Not done, primary | Not done, primary or also |", "|---|---|---|",
            "| #1 | 1 Open Question, 1 Low (2.2, 2.3) | 1 Open Question, 1 High, 1 Low |",
            "| #2 | 1 High (2.1) | 1 High |", "", "<!-- prfind:end -->"])
        for word in ("Verdict", "APPROVE", "Waits", "wait"):
            self.assertNotIn(word, block)

    def test_a_finding_that_is_done_is_left_out_and_one_without_a_grade_is_counted(self):
        graded = AXES_REPORT.replace("- **PR:** #2 (also #1).", "- **At abc1234:** FIXED. Text.\n- **PR:** #2 (also #1).")
        names, order = axes_names(graded)
        block = status.prfind_block(graded, self.cfg, names, order)
        self.assertIn("| #1 | 1 Open Question, 1 Low (2.2, 2.3) | 1 Open Question, 1 Low |", block)
        self.assertIn("| #2 | none | none |", block)

    def test_status_writes_the_block_and_the_pr_table_keeps_its_two_hand_written_cells(self):
        text = self.run_status()
        self.assertIn("| #2 | 1 High (2.1) | 1 High |", text)
        self.assertIn("| PR | Head graded | On GitHub (generated) | Reviewer agent's recommendation | Decision |", text)
        self.assertIn(f"| #1 | `{self.head1}` | OPEN | None given. | the owner said: merge it (decided at "
                      f"`{self.head1[:11]}`) |", text)
        self.assertIn(f"| #2 | `{self.head2}` | OPEN | not ready: 2.1 is open | No decision is recorded. |", text)
        for word in ("Verdict", "APPROVE", "Waits"):
            self.assertNotIn(word, text)

    def test_the_build_passes_the_pr_of_each_finding_to_the_page(self):
        self.run_status()
        docs = self.docs()
        self.assertEqual(docs["prTags"], {"2.1": {"primary": "#2", "also": ["#1"]}, "2.2": {"primary": "#1", "also": []},
                                          "2.3": {"primary": "#1", "also": []}, "2.4": {"primary": "#2", "also": []}})
        self.assertEqual(docs["prOrder"], ["#1", "#2"])
        self.assertEqual(docs["findings"]["2.1"]["priority"], "High")

    def test_every_finding_needs_a_pr_bullet_and_a_section_of_information_needs_none(self):
        # 3.1 holds information and no PR bullet, and the build above accepts the report.
        for bullet, num in (("- **PR:** #1.\n- **Where:**\n  - `S/", "2.2"), ("- **PR:** #1.\n- **Who answers:**", "2.3"),
                            ("- **PR:** #2.\n- **Problem:** A choice.", "2.4")):
            self.write(AXES_REPORT.replace(bullet, bullet[len("- **PR:** #1.\n"):]))
            self.run_status()
            self.refused(self.build, f"Section(s) {num}", "`- **PR:**` bullet after its rating bullets")
        disproven = AXES_REPORT.replace("- **Evidence:** Settled.\n- **PR:** #2.", "- **Evidence:** Disproven.")
        self.write(disproven)
        self.run_status()
        self.refused(self.build, "Section(s) 2.4")

    @unittest.skipUnless(shutil.which("node"), "the Markdown export needs node")
    def test_the_export_puts_the_pr_after_the_priority_and_the_grade(self):
        self.write(AXES_REPORT.replace("### 1.2 Summary\n", STATUS_MARKERS)
                   .replace("- **PR:** #2 (also #1).", "- **At abc1234:** FIXED. Text.\n- **PR:** #2 (also #1)."))
        self.run_status()
        md = self.export("E.markdown(d)")
        self.assertIn("### 2.1 [High] [Fixed at abc1234] [PR #2, also #1] The first finding.", md)
        self.assertIn("### 2.2 [Low] [PR #1] The second finding.", md)
        self.assertIn("### 2.3 [Open Question] [PR #1] The third finding.", md)
        self.assertIn("### 2.4 [PR #2] The owner chose it.", md)
        copy = self.export("E.findingText(d, '2.1')")
        self.assertEqual(copy.split("\n")[0],
                         "# Review finding 2.1: [High] [Fixed at abc1234] [PR #2, also #1] The first finding.")
        self.assertIn("- **PR:** #2 (also #1).", copy)


class MergeOrderTest(WorkspaceCase):
    """The Merge order tab of a review of several PRs: the map, and for each PR its state, its counts, the reviewing
    agent's recommendation and the user's decision."""

    def tab(self, **cfg):
        self.write(AXES_REPORT, **cfg)
        self.run_status()
        view = self.docs()["views"][0]
        self.assertEqual(view["key"], "mergeorder")
        return view, view["items"][0]

    def stacked(self):
        return [{**self.cfg["prs"][0]}, {**self.cfg["prs"][1], "stacked_on": 1}]

    def test_the_relation_comes_from_stacked_on(self):
        data = status.merge_order({**self.cfg, "prs": self.stacked()}, AXES_REPORT, gh_answer(self.cfg),
                                  *axes_names(AXES_REPORT))
        self.assertTrue(data["given"])
        self.assertEqual([(p["pr"], p["stacked_on"]) for p in data["prs"]], [("#1", None), ("#2", "#1")])
        self.assertEqual(status.map_source(data).split("\n"), [
            'node p1 "#1 / OPEN"', 'node p2 "#2 / OPEN"  right of p1', "", "edge p2 -> p1  from: left  to: right"])

    def test_a_branch_goes_below_the_stack_beside_it(self):
        prs = [{"pr": 1}, {"pr": 2, "stacked_on": 1}, {"pr": 4, "stacked_on": 2}, {"pr": 3, "stacked_on": 1}, {"pr": 5}]
        cfg = {**self.cfg, "prs": [{**p, "graded_head": self.head1} for p in prs]}
        data = status.merge_order(cfg, AXES_REPORT, gh_answer(cfg), *axes_names(AXES_REPORT))
        self.assertEqual(status.map_source(data).split("\n"), [
            'node p1 "#1 / OPEN"', 'node p2 "#2 / OPEN"  right of p1', 'node p4 "#4 / OPEN"  right of p2',
            'node p3 "#3 / OPEN"  right of p1  below p4', 'node p5 "#5 / OPEN"  below p3  left level with p1', "",
            "edge p2 -> p1  from: left  to: right", "edge p4 -> p2  from: left  to: right",
            "edge p3 -> p1  from: left  to: right"])

    def test_without_a_relation_the_map_shows_the_prs_side_by_side_and_says_so(self):
        data = status.merge_order(self.cfg, AXES_REPORT, gh_answer(self.cfg), *axes_names(AXES_REPORT))
        self.assertFalse(data["given"])
        self.assertEqual(status.map_source(data).split("\n"), ['node p1 "#1 / OPEN"', 'node p2 "#2 / OPEN"  right of p1'])
        view, doc = self.tab()
        fig = doc["diagrams"]["map"][0]
        self.assertNotIn("edge", fig["svg"])
        self.assertEqual(fig["caption"], "No order was given for these PRs, so the map shows them side by side.")
        self.assertEqual(doc["md"].count("- **Stacked on:** not given."), 2)

    def test_a_relation_that_names_no_pr_of_the_review_or_goes_in_a_circle_is_refused(self):
        for prs, word in (([{"pr": 1}, {"pr": 2, "stacked_on": 7}], "#7"), ([{"pr": 1}, {"pr": 2, "stacked_on": 2}], "itself"),
                          ([{"pr": 1, "stacked_on": 2}, {"pr": 2, "stacked_on": 1}], "circle"),
                          ([{"pr": 1}, {"pr": 2, "stacked_on": "#1"}], "number")):
            self.refused(lambda: status.stack_of({"prs": prs}), "stacked_on", word)

    def test_the_tab_shows_each_pr_with_its_counts_and_its_two_cells(self):
        view, doc = self.tab(prs=self.stacked())
        self.assertEqual((view["tab"], view["count"], view["countTitle"]), ("Merge order", "2", "The PRs of this review"))
        fig = doc["diagrams"]["map"][0]
        self.assertIn("edge p2 -> p1", fig["svg"])
        self.assertEqual(fig["caption"], "An arrow points from a PR to the PR that it is stacked on, which merges first.")
        one, two = doc["md"].split("\n## ")[1:]
        self.assertEqual(one.split("\n"), [
            "#1 The change of PR 1", "",
            f"- **State:** OPEN. Head graded: `{self.head1}`.",
            "- **Stacked on:** no PR of this review.",
            "- **Findings not done, with this PR as primary:** 1 Open Question, 1 Low ([2.2](#s2.2), [2.3](#s2.3))",
            "- **Findings not done, with this PR as primary or also:** 1 Open Question, 1 High, 1 Low",
            "- **Open Questions and Merge Order findings not done that name this PR:**",
            "  - [2.3](#s2.3) Open Question: The third finding.", "",
            "### The reviewing agent's recommendation for #1", "", "None given.", "",
            "### The user's decision on #1", "", f"the owner said: merge it (decided at `{self.head1[:11]}`)", ""])
        self.assertEqual(two.split("\n"), [
            "#2 The change of PR 2", "",
            f"- **State:** OPEN. Head graded: `{self.head2}`.",
            "- **Stacked on:** #1.",
            "- **Findings not done, with this PR as primary:** 1 High ([2.1](#s2.1))",
            "- **Findings not done, with this PR as primary or also:** 1 High",
            "- **Open Questions and Merge Order findings not done that name this PR:** none.", "",
            "### The reviewing agent's recommendation for #2", "", "not ready: 2.1 is open", "",
            "### The user's decision on #2", "", "No decision is recorded.", ""])

    def test_no_text_of_the_tab_is_a_verdict_that_the_config_does_not_hold(self):
        _, doc = self.tab(prs=[{"pr": 1, "graded_head": self.head1}, {"pr": 2, "graded_head": self.head2}])
        self.assertEqual(doc["md"].count("None given."), 2)
        self.assertEqual(doc["md"].count("No decision is recorded."), 2)
        for word in ("APPROVE", "Waits", "approve", "wait"):
            self.assertNotIn(word, doc["md"])

    def test_a_pr_with_no_finding_and_a_merged_pr(self):
        answer = gh_answer(self.cfg)
        answer["p1"].update(state="MERGED", mergedAt="2026-11-30T10:00:00Z", mergeCommit={"oid": "c" * 40})
        report = AXES_REPORT.replace("- **PR:** #2 (also #1).", "- **PR:** #1.").replace("- **PR:** #2.", "- **PR:** #1.")
        data = status.merge_order(self.cfg, report, answer, *axes_names(report))
        two = data["prs"][1]
        self.assertEqual((two["primary"], two["touch"], two["questions"]), ([], [], []))
        md = status.merge_order_markdown(data, "2026-12-02 10:00 UTC")
        self.assertIn("- **Findings not done, with this PR as primary:** none\n", md)
        self.assertIn("- **State:** MERGED 2026-11-30 as `ccccccccccc`. Head graded:", md)
        self.assertIn('node p1 "#1 / MERGED"', status.map_source(data))

    def test_the_tab_leaves_the_count_of_the_tests_alone(self):
        self.run_status()
        out = io.StringIO()
        with redirect_stdout(out):
            build.main(str(self.ws / "review.json"))
        self.assertIn("; 0 tests in 0 files", out.getvalue())

    def test_a_review_of_one_pr_gets_no_tab(self):
        self.write(AXES_REPORT, prs=self.cfg["prs"][:1])
        self.run_status()
        self.assertNotIn("mergeorder", [v["key"] for v in self.docs()["views"]])

    def test_the_build_needs_what_status_recorded_about_the_prs(self):
        self.run_status()
        (self.ws / "pr-status.json").unlink()
        self.refused(self.build, "pr-status.json", "status.py")
        self.run_status()
        self.write(self.report(), prs=self.cfg["prs"] + [{"pr": 3, "graded_head": self.head2}])
        self.refused(self.build, "pr-status.json", "#3", "status.py")

    @unittest.skipUnless(shutil.which("npx") or shutil.which("reladraw"), "the map needs reladraw")
    def test_reladraw_draws_the_map(self):
        prs = [{"pr": 1}, {"pr": 2, "stacked_on": 1}, {"pr": 4, "stacked_on": 2}, {"pr": 3, "stacked_on": 1}, {"pr": 5}]
        cfg = {**self.cfg, "prs": [{**p, "graded_head": self.head1} for p in prs]}
        data = status.merge_order(cfg, AXES_REPORT, gh_answer(cfg), *axes_names(AXES_REPORT))
        svg = self.real_render(status.map_source(data), "merge-map")
        self.assertEqual(svg.count("<svg "), 2)
        self.assertIn("#5", svg)


LABEL_REPORT = REPORT.replace("## 1. Scope\n\nText.\n", "## 1. Scope\n\nText.\n\n<!-- prfind:begin -->\n"
                              "<!-- prfind:end -->\n\n<!-- prs:begin -->\n<!-- prs:end -->\n").replace(
                                  "`src/gone.txt:1`", "`src/a.txt:2`")


class LabelModeTest(DecisionCases, WorkspaceCase):
    """The label mode: the same blocks and the same tab, counted by label, with no generated verdict."""
    REPORT_TEXT, EXTRA = LABEL_REPORT, {"labels": LABELS}

    def test_no_verdict_is_generated_and_the_decision_is_only_what_the_config_holds(self):
        text = self.run_status()
        self.assertIn("| PR | Not done, primary | Not done, primary or also |\n|---|---|---|\n"
                      "| #1 | 1 Open Question, 1 Optional (2.2, 2.3) | 1 Open Question, 1 Required, 1 Optional |\n"
                      "| #2 | 1 Required (2.1) | 1 Required |\n", text)
        self.assertIn("| PR | Head graded | On GitHub (generated) | Reviewer agent's recommendation | Decision |", text)
        self.assertIn(f"| #1 | `{self.head1}` | OPEN | None given. | the owner said: merge it (decided at "
                      f"`{self.head1[:11]}`) |", text)
        self.assertIn(f"| #2 | `{self.head2}` | OPEN | not ready: 2.1 is open | No decision is recorded. |", text)
        for word in ("Verdict", "APPROVE", "Waits"):
            self.assertNotIn(word, text)

    def test_the_tab_counts_by_label(self):
        self.run_status()
        view = self.docs()["views"][0]
        self.assertEqual((view["key"], view["tab"], view["count"]), ("mergeorder", "Merge order", "2"))
        md = view["items"][0]["md"]
        self.assertIn("- **Findings not done, with this PR as primary:** 1 Open Question, 1 Optional "
                      "([2.2](#s2.2), [2.3](#s2.3))", md)
        self.assertIn("- **Findings not done, with this PR as primary or also:** 1 Open Question, 1 Required, 1 Optional", md)
        self.assertIn("  - [2.3](#s2.3) Open Question: The third finding", md)
        for word in ("APPROVE", "Waits"):
            self.assertNotIn(word, md)

    def test_every_heading_needs_a_pr_bullet(self):
        self.write(LABEL_REPORT.replace("- **PR:** #1.\n- **Where:**\n  - `S/", "- **Where:**\n  - `S/"))
        self.refused(self.build, "Section(s) 2.2", "`- **PR:**` bullet after its first bullet")

    @unittest.skipUnless(shutil.which("node"), "the Markdown export needs node")
    def test_the_export_puts_the_pr_after_the_label(self):
        self.run_status()
        md = self.export("E.markdown(d)")
        self.assertIn("### 2.1 [Required] [PR #2, also #1] The first finding", md)
        self.assertEqual(self.export("E.findingText(d, '2.3')").split("\n")[0],
                         "# Review finding 2.3: [PR #1] The third finding")


if __name__ == "__main__":
    unittest.main()
