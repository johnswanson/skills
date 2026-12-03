"""Tests of the card checks that build.py runs (cards.py) and of the Where to comment link (pr_attribution.py); and of
the same checks on cards in the axes format, through a build.
Run: cd assets && python3 -m unittest test_cards"""
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import cards  # noqa: E402
import pr_attribution  # noqa: E402
import status  # noqa: E402


def sh(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, files, msg):
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    for path in [p for p, t in files.items() if t is None]:
        (repo / path).unlink()
    sh(repo, "add", "-A")
    sh(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg)
    return sh(repo, "rev-parse", "HEAD")


def card(num, body):
    return f"### {num} [Requested] A finding\n\n- **Severity:** Low. **Status:** Code reading.\n{body}\n"


REPORT_HEAD = "# Review\n\n## 1. Scope\n\nText.\n\n## 2. Findings\n\n"
QUOTE = "  - `src/a.clj:1-2`:\n\n    ```clojure\n    \"doc\"\n    ```\n"


class CardChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = Path(cls.tmp.name)
        sh(cls.repo, "init", "-q")
        cls.old = commit(cls.repo, {"src/old.clj": "x\n", "src/a.clj": "a\nb\n"}, "old")
        cls.new = commit(cls.repo, {"src/b.clj": "c\n"}, "new")
        (cls.repo / "src/old.clj").unlink()
        sh(cls.repo, "add", "-A")
        sh(cls.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "drop old")
        cls.new = sh(cls.repo, "rev-parse", "HEAD")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, body, grades=None, stack=False):
        return cards.check(REPORT_HEAD + card("2.1", body), self.repo, self.new, {}, grades or {}, stack)

    def test_where_path_must_exist_at_the_reviewed_commit(self):
        problems = self.check("- **Where:**\n  - `src/old.clj:1`\n- **Problem:** Text.")
        self.assertEqual(len(problems), 1)
        self.assertIn("src/old.clj", problems[0])
        self.assertEqual(self.check("- **Where:**\n  - `src/b.clj:1`\n- **Problem:** Text."), [])

    def test_a_citation_on_the_where_bullets_own_line_is_checked(self):
        problems = self.check("- **Where:** `src/old.clj:1`\n- **Problem:** Text.")
        self.assertEqual(len(problems), 1)
        self.assertIn("src/old.clj", problems[0])
        self.assertEqual(self.check("- **Where:** `src/b.clj:1`\n- **Problem:** Text."), [])
        # the same form in an earlier block, at the block's own sha
        body = ("- **Where:** `src/b.clj:1`\n- **Problem:** Text.\n"
                f"- **Earlier, at {self.old[:11]}:** the card as first written.\n"
                "  - **Where:** `src/old.clj:1`\n  - **Problem:** Old text.")
        self.assertEqual(self.check(body), [])
        self.assertEqual(len(self.check(body.replace("  - **Where:** `src/old.clj:1`", "  - **Where:** `src/b.clj:1`"))), 1)
        # a typed entry there counts as one: its text needs a quotation
        typed = "- **Where:** Text (master, unchanged): `src/a.clj:1-2`\n"
        self.assertEqual(len(self.check(typed + "- **Problem:** Text.")), 1)
        self.assertEqual(self.check(typed + "- **Current text:**\n" + QUOTE + "- **Problem:** Text."), [])

    def test_earlier_block_is_checked_at_its_own_sha(self):
        body = ("- **Where:**\n  - `src/b.clj:1`\n- **Problem:** Text.\n"
                f"- **Earlier, at {self.old[:11]}:** the card as first written.\n"
                "  - **Where:**\n    - `src/old.clj:1`\n  - **Problem:** Old text.")
        self.assertEqual(self.check(body), [])
        wrong = body.replace("src/old.clj", "src/b.clj")
        self.assertEqual(len(self.check(wrong)), 1)

    def test_fixed_card_keeps_its_body_unchecked(self):
        body = "- **At 1234567:** FIXED. Gone.\n- **Where:**\n  - `src/old.clj:1`\n- **Problem:** Text."
        self.assertEqual(self.check(body, {"2.1": {"grade": "FIXED", "grade_sha": "1234567"}}), [])
        self.assertEqual(len(self.check(body, {"2.1": {"grade": "OPEN", "grade_sha": "1234567"}})), 1)

    def test_disproven_card_keeps_its_body_unchecked(self):
        body = "- **Where:**\n  - `src/old.clj:1`\n- **Problem:** Text."
        disproven = REPORT_HEAD + card("2.1", body).replace("**Status:** Code reading.", "**Status:** Disproven.")
        self.assertEqual(cards.check(disproven, self.repo, self.new, {}, {}, False), [])

    def test_each_text_entry_needs_its_own_quotation(self):
        where = ("- **Where:**\n  - Text (master, unchanged): `src/a.clj:1-2`\n  - Text (#2): `src/b.clj:1`\n"
                 "  - Cause (#2): `src/b.clj:1`\n")
        one = where + "- **Current text:**\n" + QUOTE + "- **Problem:** Text."
        self.assertEqual(len(self.check(one)), 1)
        two = one.replace("- **Problem:**", "  - `src/b.clj:1`:\n\n    ```clojure\n    \"c\"\n    ```\n- **Problem:**")
        self.assertEqual(self.check(two), [])
        swapped = where.replace("`src/a.clj:1-2`\n  - Text (#2): `src/b.clj:1`",
                                "`src/b.clj:1`\n  - Text (#2): `src/a.clj:1-2`") + two[len(where):]
        self.assertEqual(len(self.check(swapped)), 1)

    def test_plain_where_entries_stay_valid(self):
        body = "- **Where:**\n  - `src/a.clj:1`\n- **Current text:**\n\n  ```text\n  x\n  ```\n- **Problem:** Text."
        self.assertEqual(self.check(body, stack=True), [])

    def test_all_master_card_in_a_stack_needs_where_to_comment(self):
        body = "- **Where:**\n  - Cause (master, unchanged): `src/a.clj:1`\n- **Problem:** Text."
        self.assertEqual(len(self.check(body, stack=True)), 1)
        self.assertEqual(self.check(body, stack=False), [])
        ok = body + "\n- **Where to comment:** [#2, `src/b.clj:1`](https://github.com/o/r/pull/2/files#diff-abR1)"
        self.assertEqual(self.check(ok, stack=True), [])
        with_pr = body.replace("master, unchanged", "#2")
        self.assertEqual(self.check(with_pr, stack=True), [])


class CommentLink(unittest.TestCase):
    def test_link_to_the_files_tab_or_the_blob(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            sh(repo, "init", "-q")
            lines = "".join(f"l{i}\n" for i in range(1, 41))
            base = commit(repo, {"src/a.clj": lines, "src/c.clj": "z\n"}, "base")
            head = commit(repo, {"src/a.clj": lines.replace("l20\n", "changed\n")}, "pr")
            anchor = hashlib.sha256(b"src/a.clj").hexdigest()
            url, line = pr_attribution.comment_link(repo, "o/r", "#7", base, head, "src/a.clj", 20)
            self.assertEqual((url, line), (f"https://github.com/o/r/pull/7/files#diff-{anchor}R20", 20))
            # a line outside the diff's context goes to the nearest shown line
            url, line = pr_attribution.comment_link(repo, "o/r", "7", base, head, "src/a.clj", 35, 36)
            self.assertEqual(line, 23)
            # a file the diff does not touch gets a blob link at the PR's head
            url, line = pr_attribution.comment_link(repo, "o/r", "7", base, head, "src/c.clj", 1)
            self.assertEqual((url, line), (f"https://github.com/o/r/blob/{head}/src/c.clj#L1", None))


AXES_HEAD = """# Review

## 1. Scope

Text.

### 1.2 Summary

<!-- status:begin -->
<!-- status:end -->

### 1.3 Context and ratings

<!-- ratings:begin -->
<!-- ratings:end -->

## 2. Findings

"""
RATING = ("- **Consequence:** False. A reader of the docstring acts on it.\n- **Reached:** Always. Every reader of the "
          "docstring.\n- **Fix:** Line. Correct the sentence.\n- **Evidence:** Code reading. **Change:** NEW.\n")


def axes_card(num, body, rating=RATING):
    return f"### {num} A finding.\n\n{rating}{body}\n"


class AxesCards(unittest.TestCase):
    """Cards in the axes format: the rating bullets come first, and a finding is disproven by its Evidence. Each test
    builds a workspace whose repository has two commits; `src/old.clj` exists only at the first."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name)
        repo = self.ws / "repo"
        repo.mkdir()
        sh(repo, "init", "-q")
        self.old = commit(repo, {"src/old.clj": "x\n", "src/a.clj": "a\nb\n"}, "old")
        commit(repo, {"src/b.clj": "c\n"}, "new")
        (repo / "src/old.clj").unlink()
        sh(repo, "add", "-A")
        sh(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "drop old")
        self.new = sh(repo, "rev-parse", "HEAD")
        self.cfg = {"title": "A review", "page_title": "A Review", "repo": "owner/repo", "repo_dir": "repo",
                    "reviewed_sha": self.new, "report": "final-report.md", "coverage": {"skip": "a test workspace"},
                    "howto": ["How to read the page."], "views": [], "forbidden": ["/Users/", "/home/"]}

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, *card_texts, head=AXES_HEAD):
        """The page's data, from a build of a report that holds the cards, with its generated blocks written."""
        text = head + "\n".join(card_texts)
        if "- **At " not in text:
            text = text.replace("### 1.2 Summary\n\n<!-- status:begin -->\n<!-- status:end -->\n\n", "")
        (self.ws / "final-report.md").write_text(text)
        (self.ws / "review.json").write_text(json.dumps(self.cfg))
        with redirect_stdout(io.StringIO()):
            status.main(str(self.ws / "review.json"))
            build.main(str(self.ws / "review.json"))
        html = (self.ws / "review.html").read_text()
        return json.loads(re.search(r'<script id="docs" type="application/json">(.*?)</script>', html, re.S).group(1))

    def refused(self, *card_texts, words=()):
        with self.assertRaises(SystemExit) as cm:
            self.build(*card_texts)
        for w in words:
            self.assertIn(w, str(cm.exception))

    def test_the_build_refuses_a_where_path_that_the_reviewed_commit_lacks(self):
        gone = "- **Where:**\n  - `src/old.clj:1`\n- **Problem:** Text."
        self.refused(axes_card("2.1", gone), words=("1 card problems", "Section 2.1", "src/old.clj", self.new[:11]))
        self.build(axes_card("2.1", gone.replace("src/old.clj", "src/b.clj")))

    def test_the_build_refuses_a_missing_path_on_the_where_bullets_own_line(self):
        gone = "- **Where:** `src/old.clj:1`\n- **Problem:** Text."
        self.refused(axes_card("2.1", gone), words=("1 card problems", "Section 2.1", "src/old.clj", self.new[:11]))
        self.build(axes_card("2.1", gone.replace("src/old.clj", "src/b.clj")))

    def test_a_rewritten_card_keeps_its_earlier_body_and_its_rating_and_grade_stay_as_they_are(self):
        body = ("- **At 1234567:** OPEN. The sentence is still false.\n- **Where:**\n  - `src/b.clj:1`\n"
                "- **Problem:** New text.\n"
                f"- **Earlier, at {self.old[:11]}:** the card as the first round wrote it.\n"
                "  - **Where:**\n    - `src/old.clj:1`\n  - **Problem:** Old text.")
        docs = self.build(axes_card("2.1", body))
        # the nested bullets are no rating, and "Earlier, at <sha>" is no grade
        self.assertEqual(docs["findings"]["2.1"]["priority"], "High")
        self.assertEqual(docs["grades"], {"2.1": {"grade": "OPEN", "grade_sha": "1234567"}})
        self.assertIn("| OPEN | 1 | 1 |", docs["report"])
        # the earlier block is checked at its own commit, where src/b.clj does not exist yet
        self.refused(axes_card("2.1", body.replace("    - `src/old.clj:1`", "    - `src/b.clj:1`")),
                     words=("Section 2.1", "src/b.clj", self.old[:11]))
        # an open card that still cites the earlier commit's file is refused
        self.refused(axes_card("2.1", body.replace("  - `src/b.clj:1`\n- **Problem:**", "  - `src/old.clj:1`\n- **Problem:**")),
                     words=("Section 2.1", "src/old.clj", "Earlier, at"))

    def test_a_fixed_card_keeps_its_body_unchecked(self):
        gone = "- **Where:**\n  - `src/old.clj:1`\n- **Problem:** Text."
        self.build(axes_card("2.1", "- **At 1234567:** FIXED. The file is gone.\n" + gone))
        self.refused(axes_card("2.1", "- **At 1234567:** CHANGED. The file moved.\n" + gone), words=("src/old.clj",))

    def test_a_disproven_finding_keeps_its_body_unchecked(self):
        gone = "- **Where:**\n  - `src/old.clj:1`\n- **Problem:** Text."
        docs = self.build(axes_card("2.1", gone, rating="- **Evidence:** Disproven.\n"))
        self.assertNotIn("2.1", docs["findings"])
        # a Settled record states behavior at the reviewed commit, and is checked there
        self.refused(axes_card("2.1", gone, rating="- **Evidence:** Settled.\n"), words=("Section 2.1", "src/old.clj"))

    def test_each_text_entry_needs_its_own_quotation(self):
        where = "- **Where:**\n  - Text (master, unchanged): `src/a.clj:1-2`\n  - Cause (#2): `src/b.clj:1`\n"
        self.refused(axes_card("2.1", where + "- **Problem:** Text."),
                     words=("Section 2.1", "Where has 1 Text entries (src/a.clj)"))
        self.build(axes_card("2.1", where + "- **Current text:**\n" + QUOTE + "- **Problem:** Text."))

    def test_an_all_master_card_in_a_review_of_several_prs_needs_where_to_comment(self):
        where = "- **PR:** #2 (also master).\n- **Where:**\n  - Cause (master, unchanged): `src/a.clj:1`\n- **Problem:** Text."
        self.refused(axes_card("2.1", where), words=("Section 2.1", "Where to comment"))
        docs = self.build(axes_card("2.1", where + "\n- **Where to comment:** [#2, `src/b.clj:1`]"
                                                   "(https://github.com/o/r/pull/2/files#diff-abR1)"))
        self.assertEqual(docs["prTags"], {"2.1": {"primary": "#2", "also": ["master"]}})
        # without a PR bullet the review is of one change, and the card needs no such link
        self.build(axes_card("2.1", where.replace("- **PR:** #2 (also master).\n", "")))


if __name__ == "__main__":
    unittest.main()
