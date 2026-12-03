"""Tests for the text that a finding's Copy button gives (ReviewExport.findingText in export.js), on a page built from a
small workspace in each mode.
Run: cd assets && python3 -m unittest test_copy_selected"""
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import build
import status
from test_axes import HEAD, FINDING, TEST_FILE, finding

TESTDATA = Path(__file__).resolve().parent / "testdata" / "finding-copy"
URL = "https://example.invalid/review.html"

REVIEW_04 = "# Security\n\n## Finding 3\n\nThe guard reads the hold queue twice.\n"
PROBE = "(println (guard))\n"

# 2.1 has a test, a proposed patch, a source and an evidence file; 2.2 has a source and no evidence file; 2.3 is an
# Open Question; 3.1 stands in a section of its own.
AXES_REPORT = (HEAD + FINDING
               + "- **Test:** `my.app.guard-test/guard-holds-test`\n"
                 "- **File:** `test/my/app/guard_test.clj`\n"
                 "- **Source:** report 04 (finding 3), probe `probe1.clj`.\n\n"
               + finding(num="2.2", title="The second finding.",
                         extra=["- **Where:** `src/app/hooks.clj:1`", "- **Problem:** The second problem.",
                                "- **Sources:** report 04."])
               + "\n" + finding(num="2.3", label="[Open Question]", title="The third finding.",
                                reached="Unknown. Nobody knows.",
                                extra=["- **Who answers:** The owner.", "- **Problem:** Is it wanted?"])
               + "\n## 3. More\n\n" + finding(num="3.1", title="The fourth finding.", consequence="Severe. Data is lost.",
                                             extra=["- **Problem:** The fourth problem, seen in `probe1.clj`."]))

LABEL_REPORT = ("# Review\n\n## 1. Scope\n\nOne paragraph.\n\n## 2. Findings\n\n"
                "### 2.1 [Blocks] A title.\n\n- **Kind:** Gap. **Status:** Confirmed.\n- **Problem:** It fails.\n"
                "- **Test:** `my.app.guard-test/guard-holds-test`\n- **Source:** report 04, `probe1.clj`.\n\n"
                "### 2.2 [Cleanup] Another title.\n\n- **Kind:** Gap. **Status:** Traced.\n- **Problem:** A name.\n\n"
                "### 2.3 [Blocks] A third title.\n\n- **Kind:** Gap. **Status:** Traced.\n- **Problem:** A third.\n")


@unittest.skipUnless(shutil.which("node"), "the copy text is JavaScript")
class CopyCase(unittest.TestCase):
    """A workspace: a git repository whose one commit holds the file that the findings cite, an untracked test file,
    a reviewer report with one evidence file, and a proposed patch."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        ws = self.ws = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main", ".")
        (ws / "src/app").mkdir(parents=True)
        (ws / "src/app/hooks.clj").write_text("(ns app.hooks)\n\n(defn guard [] true)\n")
        self.git("add", "src/app/hooks.clj")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "first")
        self.sha = self.git("rev-parse", "HEAD").stdout.decode().strip()
        (ws / "test/my/app").mkdir(parents=True)
        (ws / "test/my/app/guard_test.clj").write_text(TEST_FILE)
        (ws / "reviews/evidence/04").mkdir(parents=True)
        (ws / "reviews/04-security.md").write_text(REVIEW_04)
        (ws / "reviews/evidence/04/probe1.clj").write_text(PROBE)
        (ws / "proposals").mkdir()
        (ws / "proposals/once.patch").write_text(
            "diff --git a/src/app/hooks.clj b/src/app/hooks.clj\n--- a/src/app/hooks.clj\n+++ b/src/app/hooks.clj\n"
            "@@ -1,3 +1,3 @@\n (ns app.hooks)\n \n-(defn guard [] true)\n+(defn guard [] (let [v true] v))\n")
        self.cfg = {
            "title": "A review", "page_title": "A Review", "repo": "owner/repo", "repo_dir": ".", "pr": 77,
            "reviewed_sha": self.sha, "report": "final-report.md", "coverage": {"skip": "a test workspace"},
            "howto": ["How to read the page."], "forbidden": ["/Users/", "/home/"],
            "views": [
                {"key": "reviews", "tab": "Reviews", "title": "Reviewer reports", "intro": ["The reports."],
                 "items": [{"id": "04", "nav": "Security", "file": "reviews/04-security.md", "summary": "A summary.",
                            "evidence_dir": "reviews/evidence/04", "evidence": ["probe1.clj"], "excluded": {}}]},
                {"key": "tests", "tab": "Tests", "title": "Test code", "kind": "code", "intro": ["The tests."],
                 "files": [{"id": "guard", "nav": "Guard tests", "path": "test/my/app/guard_test.clj"}]},
                {"key": "proposals", "tab": "Proposals", "title": "Proposed changes", "kind": "proposal",
                 "intro": ["The proposals."],
                 "proposals": [{"id": "once", "nav": "Read once", "patch": "proposals/once.patch",
                                "summary": "Reads the hold queue once.", "findings": ["2.1"]}]}]}

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.ws), *args], check=True, capture_output=True)

    def build_axes(self):
        (self.ws / "final-report.md").write_text(AXES_REPORT)
        (self.ws / "review.json").write_text(json.dumps(self.cfg))
        with redirect_stdout(io.StringIO()):
            status.main(str(self.ws / "review.json"))
            build.main(str(self.ws / "review.json"))

    def build_labels(self):
        (self.ws / "final-report.md").write_text(LABEL_REPORT)
        (self.ws / "review.json").write_text(json.dumps({
            **self.cfg, "labels": [{"name": "Blocks", "cls": "rqd"}, {"name": "Cleanup", "cls": "nit"}],
            "first_key": "Kind", "review_kind": "Contract review", "failing_status": "Confirmed",
            "howto": ['A finding with the label <span class="label rqd">Blocks</span> blocks the merge.']}))
        with redirect_stdout(io.StringIO()):
            build.main(str(self.ws / "review.json"))

    def page(self):
        return (self.ws / "review.html").read_text()

    def export(self, call):
        """The result of `call`, a JavaScript expression over E (export.js) and d (the data of the built page), with
        the reviewed commit written as <sha>."""
        data = re.search(r'<script id="docs" type="application/json">(.*?)</script>', self.page(), re.S).group(1)
        (self.ws / "docs.json").write_text(data)
        script = ("const E = require(process.argv[1]); const d = JSON.parse(require('fs').readFileSync(process.argv[2], "
                  f"'utf8')); process.stdout.write(String({call}));")
        out = subprocess.run(["node", "-e", script, str(build.ASSETS / "export.js"), str(self.ws / "docs.json")],
                             check=True, capture_output=True, text=True).stdout
        return out.replace(self.sha, "<sha>").replace(self.sha[:12], "<sha>")


class SingleFindingCopy(CopyCase):
    """The Copy button of one finding gives the text pinned in testdata/finding-copy."""

    def pinned(self, name, text):
        self.assertEqual(text, (TESTDATA / name).read_text(), name)

    def test_the_copy_text_of_each_finding_of_the_axes_mode_is_pinned(self):
        self.build_axes()
        for num in ("2.1", "2.2", "2.3", "3.1"):
            self.pinned(f"axes-{num}.md", self.export(f"E.findingText(d, '{num}', {{ url: '{URL}#s{num}' }})"))

    def test_the_copy_text_of_each_finding_of_the_label_mode_is_pinned(self):
        self.build_labels()
        for num in ("2.1", "2.2"):
            self.pinned(f"labels-{num}.md", self.export(f"E.findingText(d, '{num}', {{ url: '{URL}#s{num}' }})"))



class SelectedFindingsCopy(CopyCase):
    """The text of "Copy selected" (ReviewExport.findingsText): the line that names the review, the PR and the commit
    once; each selected finding in the order of the report, as its own Copy button gives it, with its sources; and the
    general part of "The rest of the review" once, at the end."""

    def joined(self, nums, url=URL):
        opts = f"{{ url: '{url}' }}" if url else "{}"
        return self.export(f"E.findingsText(d, {json.dumps(nums)}, {opts})")

    def own_part(self, num):
        """The part of finding `num`'s own Copy text from its ratings to its last test or proposal, with each heading
        one level lower."""
        own = self.export(f"E.findingText(d, '{num}', {{ url: '{URL}#s{num}' }})")
        body = own.split("\n\n", 2)[2].split("\n## The rest of the review\n")[0]
        return re.sub(r"^## ", "### ", body, flags=re.M)

    def heading(self, num):
        own = self.export(f"E.findingText(d, '{num}', {{ url: '{URL}#s{num}' }})")
        return "#" + own.split("\n")[0]

    def assert_each_finding_whole(self, text, nums, sources):
        """Each of `nums` stands in `text` in this order: its heading, its own part, then its sources as `sources`
        gives them (None: no sources section)."""
        at = 0
        for num in nums:
            block = self.heading(num) + "\n\n" + self.own_part(num).rstrip("\n") + "\n\n"
            if sources[num]:
                block += f"### Sources of finding {num}\n\n{sources[num]}\n\n"
            i = text.find(block, at)
            self.assertGreaterEqual(i, 0, f"finding {num} is not whole, or not in the order of the report:\n{block}")
            at = i + len(block)
        return at

    OPENING = ("These findings come from a code review of PR #77 (https://github.com/owner/repo/pull/77), at commit "
               "<sha> (https://github.com/owner/repo/commit/<sha>).")

    def closing(self, which, url=URL):
        return ("## The rest of the review\n\nThis text holds only findings " + which + " of the review's final report. "
                "The full review also holds the reviewer reports, their evidence files, and the other findings. Ask "
                "for any of them if you need more detail" + (f"; the review is at {url}." if url else ".") + "\n")

    def test_two_findings_in_the_order_of_the_report(self):
        self.build_axes()
        text = self.joined(["2.2", "2.1"])
        self.assertTrue(text.startswith("# Review findings 2.1 and 2.2\n\n" + self.OPENING + "\n\n## Review finding 2.1: "),
                        text[:300])
        self.assertEqual(text.count("come from a code review"), 1)
        self.assertNotIn("This finding comes from", text)
        end = self.assert_each_finding_whole(text, ["2.1", "2.2"], {
            "2.1": "Finding 2.1 summarizes finding 3 of reviewer report 04 (Security), probe `probe1.clj`. It cites the "
                   "evidence file `probe1.clj`.",
            "2.2": "Finding 2.2 summarizes reviewer report 04 (Security)."})
        self.assertEqual(text[end:], self.closing("2.1 and 2.2"))

    def test_three_findings_and_findings_without_sources(self):
        self.build_axes()
        text = self.joined(["3.1", "2.1", "2.3"])
        self.assertTrue(text.startswith("# Review findings 2.1, 2.3, and 3.1\n\n" + self.OPENING + "\n\n"), text[:300])
        self.assertEqual(text.count("## The rest of the review"), 1)
        self.assertEqual(text.count("come from a code review"), 1)
        end = self.assert_each_finding_whole(text, ["2.1", "2.3", "3.1"], {
            "2.1": "Finding 2.1 summarizes finding 3 of reviewer report 04 (Security), probe `probe1.clj`. It cites the "
                   "evidence file `probe1.clj`.",
            "2.3": None,
            "3.1": "Finding 3.1 cites the evidence file `probe1.clj`."})
        self.assertEqual(text[end:], self.closing("2.1, 2.3, and 3.1"))

    def test_the_test_and_the_proposed_patch_of_a_finding_come_with_it(self):
        self.build_axes()
        text = self.joined(["2.1", "2.2"])
        one = text.split("## Review finding 2.2")[0]
        self.assertIn("### Test\n\nThe test below asserts the correct behavior and fails at the reviewed commit.\n\n"
                      "`guard-holds-test`, in `test/my/app/guard_test.clj`:\n\n```clojure\n(deftest guard-holds-test", one)
        self.assertIn("### Proposed change: Read once: the patch\n\nReads the hold queue once.\n\nApply it to the reviewed "
                      "commit with `git apply once.patch`.\n\n```diff\ndiff --git a/src/app/hooks.clj", one)
        self.assertNotIn("### Test", text.split("## Review finding 2.2")[1])

    def test_one_selected_finding_gives_its_own_copy_text(self):
        self.build_axes()
        for num in ("2.1", "2.3"):
            self.assertEqual(self.joined([num]), self.export(f"E.findingText(d, '{num}', {{ url: '{URL}#s{num}' }})"))

    def test_without_an_address_the_closing_names_none(self):
        self.build_axes()
        self.assertTrue(self.joined(["2.1", "2.2"], url=None).endswith(self.closing("2.1 and 2.2", url=None)))
        self.assertTrue(self.joined(["2.1"], url=None).endswith("if you need more detail.\n"))

    def test_no_finding_gives_no_text(self):
        self.build_axes()
        self.assertEqual(self.joined([]), "null")
        self.assertEqual(self.joined(["9.9"]), "null")

    def test_the_label_mode(self):
        self.build_labels()
        text = self.joined(["2.3", "2.1"])
        self.assertTrue(text.startswith(
            "# Review findings 2.1 and 2.3\n\nThese findings come from a contract review of PR #77 "
            "(https://github.com/owner/repo/pull/77), at commit <sha> (https://github.com/owner/repo/commit/<sha>).\n\n"
            "## Review finding 2.1: A title.\n\nLabel: **Blocks**. A finding with the label Blocks blocks the merge."),
            text[:400])
        end = self.assert_each_finding_whole(text, ["2.1", "2.3"], {
            "2.1": "Finding 2.1 summarizes reviewer report 04 (Security), `probe1.clj`. It cites the evidence file "
                   "`probe1.clj`.",
            "2.3": None})
        self.assertEqual(text[end:], self.closing("2.1 and 2.3"))
        self.assertEqual(self.joined(["2.2"]), self.export(f"E.findingText(d, '2.2', {{ url: '{URL}#s2.2' }})"))


@unittest.skipUnless(shutil.which("node"), "the selection of the page is JavaScript")
class Selection(unittest.TestCase):
    """The selection of findings in the table at the top of the page (template.html): the label of "Copy selected", and
    the box at the top of the column of boxes, which selects or clears the rows that the table shows."""

    def run_page(self, script, *names):
        source = (build.ASSETS / "template.html").read_text()
        parts = [re.search(r"^  function %s\([^)]*\) \{\n.*?\n  \}$" % re.escape(n), source, re.M | re.S) for n in names]
        self.assertTrue(all(parts), f"template.html no longer holds {', '.join(names)} in the form that this test reads")
        code = "\n".join(m.group(0) for m in parts) + "\nprocess.stdout.write(JSON.stringify(" + script + "));"
        return json.loads(subprocess.run(["node", "-e", code], check=True, capture_output=True, text=True).stdout)

    def test_the_button_names_the_number_selected(self):
        self.assertEqual(self.run_page("[0, 1, 12].map(selectedLabel)", "selectedLabel"),
                         ["Copy selected (0)", "Copy selected (1)", "Copy selected (12)"])

    def test_the_box_at_the_top_shows_whether_the_rows_shown_are_selected(self):
        r = self.run_page('[headBox(["2.1", "2.2"], []), headBox(["2.1", "2.2"], ["2.1"]), headBox(["2.1", "2.2"], ["2.2", "2.1"]),'
                          ' headBox(["2.1"], ["3.1"]), headBox([], ["3.1"])]', "headBox")
        self.assertEqual(r, [{"checked": False, "mixed": False}, {"checked": False, "mixed": True},
                             {"checked": True, "mixed": False}, {"checked": False, "mixed": False},
                             {"checked": False, "mixed": False}])

    def test_the_box_at_the_top_selects_or_clears_the_rows_shown_and_keeps_the_hidden_ones(self):
        r = self.run_page('[headClicked(["2.1", "2.2"], []), headClicked(["2.1", "2.2"], ["2.1", "3.1"]),'
                          ' headClicked(["2.1", "2.2"], ["2.2", "3.1", "2.1"]), headClicked([], ["3.1"])]', "headClicked", "headBox")
        self.assertEqual([sorted(x) for x in r], [["2.1", "2.2"], ["2.1", "2.2", "3.1"], ["3.1"], ["3.1"]])


class HowTo(unittest.TestCase):
    def test_the_paragraph_on_the_table_says_how_to_copy_selected_findings(self):
        cfg = {"reviewed_sha": "a" * 40, "pr": 77}
        table = [p for p in build.standard_howto(cfg, [], {}, "Code review") if p.startswith("The table at the top")]
        self.assertEqual(len(table), 1)
        self.assertIn("Check the box at the start of a row to select its finding, or the box at the top of that column "
                      "to select every row shown; <b>Copy selected</b> copies the selected findings, shown or hidden, "
                      "as one text in the order of the report.", table[0])


if __name__ == "__main__":
    unittest.main()
