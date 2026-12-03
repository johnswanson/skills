"""Tests for coverage.py. Run: cd assets && python3 -m unittest test_coverage"""
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import coverage

REVIEW = """# Security review

## Terms

| Term | Meaning |
|---|---|
| busy | the lock was held |

## Findings

### 1. Medium (CONFIRMED): Waiters hold connections.

Details.

- **How known:** run: `waiters.clj`, `waiters.out`

| Waiters | Latency | How known |
|---|---|---|
| 14 | 0.8 s | run: waiters.out |

### 2. Info (CONFIRMED): Three docstrings claim too much.

- not an entry: a bullet inside a finding
- **How known:** read: the claim is about the wording of three docstrings

## Claims table

| # | Claim | Verdict | How known |
|---|---|---|---|
| 1 | admin only | Holds | run: gate.out |
| 9 | `with-lock!` busy means held | Narrower | run: lock.out |

```
| not | a table |
|---|---|
| in | a fence |
```

## Leads checked and ruled out

- Lead 1: jobs can be archived. They cannot. How known: run: archive.out
- Lead 2: a gap in the message. Unreachable.
  How known: read: the message is a constant in a resource file that no request can change

## Notes

- not an entry: this heading names no check
"""

FINAL = """# Review

## 1. Scope and method

### 1.1 Terms

## 2. Lint

### 2.1 [Required] The endpoint docstring is false

- **Sources:** report 01 (finding 2).

## 3. Load

### 3.1 [Requested] Waiters

- **Sources:** report 01 (finding 1).

## 8. Checked and found correct

Gating holds (report 01).

## 10. Changes to the initial assessment

- Jobs cannot be archived.
"""


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "reviews").mkdir()
        (self.base / "reviews" / "01-security.md").write_text(REVIEW)
        ev = self.base / "reviews" / "evidence" / "01"
        ev.mkdir(parents=True)
        for name in ("waiters.clj", "waiters.out", "gate.out", "lock.out", "archive.out"):
            (ev / name).write_text("output")
        (self.base / "final-report.md").write_text(FINAL)
        self.cfg = self.base / "review.json"
        self.cfg.write_text(json.dumps({"report": "final-report.md",
                                        "coverage": {"reports": ["reviews/*.md"], "ledger": "coverage.json"}}))

    def tearDown(self):
        self.tmp.cleanup()

    def run_quiet(self, fn):
        with redirect_stdout(io.StringIO()) as out:
            code = fn(str(self.cfg))
        return code, out.getvalue()

    def ledger(self):
        return json.loads((self.base / "coverage.json").read_text())

    def set_dispositions(self, fn):
        led = self.ledger()
        for e in led["items"]:
            fn(e)
        (self.base / "coverage.json").write_text(json.dumps(led))

    def test_extracts_findings_rows_and_check_entries_only(self):
        items = coverage.extract(self.base / "reviews" / "01-security.md")
        kinds = [(i["kind"], i["where"]) for i in items]
        self.assertEqual(
            [("finding", "finding 1"), ("row", "table 2 (1. Medium (CONFIRMED): Waiters hold connections.), row 1"),
             ("finding", "finding 2"), ("row", "table 3 (Claims table), row 1"), ("row", "table 3 (Claims table), row 2"),
             ("entry", "Leads checked and ruled out, entry 1"), ("entry", "Leads checked and ruled out, entry 2")],
            kinds)

    def test_ids_survive_reordering(self):
        before = {i["id"] for i in coverage.extract(self.base / "reviews" / "01-security.md")}
        text = REVIEW.replace("| 1 | admin only | Holds |\n| 9 | `with-lock!` busy means held | Narrower |",
                              "| 9 | `with-lock!` busy means held | Narrower |\n| 1 | admin only | Holds |")
        (self.base / "reviews" / "01-security.md").write_text(text)
        after = {i["id"] for i in coverage.extract(self.base / "reviews" / "01-security.md")}
        self.assertEqual(before, after)

    def test_check_fails_until_every_item_has_a_disposition(self):
        self.run_quiet(coverage.init)
        code, out = self.run_quiet(coverage.check)
        self.assertEqual(1, code)
        self.assertIn("7 problems", out)

    def test_a_claim_row_left_out_of_a_bundled_finding_fails(self):
        # Finding 2 bundles several claims: it is mapped, and claim row 9 is not.
        self.run_quiet(coverage.init)

        def place(e):
            if "busy means held" not in e["text"]:
                e["to"] = {"finding": ["2.1"] if e["where"] == "finding 2" else ["3.1"]}.get(e["kind"], ["8"])
        self.set_dispositions(place)
        code, out = self.run_quiet(coverage.check)
        self.assertEqual(1, code)
        self.assertIn("no disposition: report 01, table 3 (Claims table), row 2", out)

    def test_complete_ledger_passes(self):
        self.run_quiet(coverage.init)

        def place(e):
            if e["kind"] == "finding":
                e["to"] = ["2.1"] if e["where"] == "finding 2" else ["3.1"]
            elif "busy means held" in e["text"]:
                e["to"] = ["2.1"]
            elif "archived" in e["text"]:
                e["to"] = ["10"]
            else:
                e["omit"] = "measurement detail of 3.1" if "0.8" in e["text"] else "checked clean, no reader impact"
        self.set_dispositions(place)
        code, out = self.run_quiet(coverage.check)
        self.assertEqual(0, code, out)

    def test_missing_section_and_missing_citation_fail(self):
        self.run_quiet(coverage.init)

        def place(e):
            if e["where"] == "finding 1":
                e["to"] = ["2.1"]  # 2.1 cites report 01, so this passes the citation check
            elif e["where"] == "finding 2":
                e["to"] = ["9.9"]
            else:
                e["omit"] = "x"
        self.set_dispositions(place)
        (self.base / "final-report.md").write_text(FINAL.replace("- **Sources:** report 01 (finding 2).", ""))
        code, out = self.run_quiet(coverage.check)
        self.assertEqual(1, code)
        self.assertIn("section 9.9 is not in the final report", out)
        self.assertIn("section 2.1 carries this finding but does not cite report 01", out)

    def test_citation_of_a_finding_that_does_not_exist_fails(self):
        self.run_quiet(coverage.init)
        self.set_dispositions(lambda e: e.update(omit="x"))
        (self.base / "final-report.md").write_text(FINAL + "\nSee report 01 (finding 7).\n")
        code, out = self.run_quiet(coverage.check)
        self.assertIn("cites report 01 finding 7, which does not exist", out)

    def test_changed_text_marks_old_entry_stale(self):
        self.run_quiet(coverage.init)
        self.set_dispositions(lambda e: e.update(omit="x"))
        (self.base / "reviews" / "01-security.md").write_text(REVIEW.replace("admin only", "admins only"))
        code, out = self.run_quiet(coverage.init)
        self.assertIn("1 new, 1 stale", out)
        code, out = self.run_quiet(coverage.check)
        self.assertIn("stale ledger entry", out)
        self.assertIn("no disposition: report 01, table 3 (Claims table), row 1", out)

    def test_documents_list_left_out_items_with_reasons(self):
        self.run_quiet(coverage.init)

        def place(e):
            if "busy means held" in e["text"]:
                e["omit"] = "a | pipe in the reason"
            else:
                e["to"] = ["2.1"]
        self.set_dispositions(place)
        left, placed = coverage.documents(str(self.cfg))
        self.assertIn("1 of 7 items", left["md"])
        self.assertIn("`with-lock!` busy means held", left["md"])
        self.assertIn("a \\| pipe in the reason", left["md"])
        self.assertIn("6 of 7 items", placed["md"])
        self.assertIn("Section 2.1", placed["md"])

    def place_all(self):
        self.run_quiet(coverage.init)
        self.set_dispositions(lambda e: e.update(omit="x"))

    def test_every_item_reads_its_how_known(self):
        items = coverage.extract(self.base / "reviews" / "01-security.md")
        self.assertTrue(all(i["how"] for i in items), [i for i in items if not i["how"]])

    def test_an_item_without_how_known_fails(self):
        self.place_all()
        (self.base / "reviews" / "01-security.md").write_text(
            REVIEW.replace("- **How known:** run: `waiters.clj`, `waiters.out`\n", ""))
        self.run_quiet(coverage.init)
        self.set_dispositions(lambda e: e.update(omit="x"))
        code, out = self.run_quiet(coverage.check)
        self.assertEqual(1, code)
        self.assertIn("no How known", out)
        self.assertIn("finding 1", out)

    def test_a_table_without_a_how_known_column_fails_on_each_row(self):
        text = REVIEW.replace("| # | Claim | Verdict | How known |\n|---|---|---|---|", "| # | Claim | Verdict | X |\n|---|---|---|---|")
        (self.base / "reviews" / "01-security.md").write_text(text)
        self.place_all()
        code, out = self.run_quiet(coverage.check)
        self.assertEqual(2, out.count("no How known"))

    def test_a_run_whose_evidence_file_is_missing_fails(self):
        (self.base / "reviews" / "evidence" / "01" / "lock.out").unlink()
        self.place_all()
        code, out = self.run_quiet(coverage.check)
        self.assertEqual(1, code)
        self.assertIn("not in 01/: lock.out", out)

    def test_a_read_without_a_reason_fails(self):
        for weak in ("read: traced end to end", "read: by inspection", "read:"):
            text = REVIEW.replace("read: the claim is about the wording of three docstrings", weak)
            (self.base / "reviews" / "01-security.md").write_text(text)
            self.place_all()
            code, out = self.run_quiet(coverage.check)
            self.assertEqual(1, code, weak)
            self.assertIn("without a reason a run is impossible", out, weak)

    def test_how_known_skip_passes_an_old_review(self):
        bare = "\n".join(l for l in REVIEW.splitlines() if "How known" not in l)
        (self.base / "reviews" / "01-security.md").write_text(bare)
        self.cfg.write_text(json.dumps({"report": "final-report.md",
                                        "coverage": {"reports": ["reviews/*.md"], "ledger": "coverage.json",
                                                     "how_known": {"skip": "written before the rule"}}}))
        self.place_all()
        code, out = self.run_quiet(coverage.check)
        self.assertNotIn("How known", out)

    def test_missing_config_key_fails_and_skip_passes(self):
        self.cfg.write_text(json.dumps({"report": "final-report.md"}))
        with self.assertRaises(SystemExit):
            coverage.problems(str(self.cfg))
        self.cfg.write_text(json.dumps({"report": "final-report.md", "coverage": {"skip": "no source reports"}}))
        self.assertEqual(([], "skipped (no source reports)"), coverage.problems(str(self.cfg)))


HAND_WRITTEN = Path(__file__).with_name("testdata") / "hand-written"
# The ids that `extract` gives the items of 04-failure-modes.md. A ledger finds its items by these ids, so a change to
# how they are made leaves every saved ledger stale.
FAILURE_MODES_IDS = ["04-f-28d4381a", "04-r-2bb435a4", "04-r-6fdce6e8", "04-e-38b383cc", "04-e-44d21ba2",
                     "04-e-d56c3f08", "04-e-6041322c", "04-e-e3634d16", "04-e-4d0bd6b8", "04-e-224fb37b",
                     "04-e-cb69b640"]
FAILURE_MODES_EVIDENCE = ["crash_after_due_write.out", "double_renewal.out", "hold_cancel.out",
                          "hold_notice_order.out", "hold_query_count.py", "hold_query_count.out", "member_renew.py",
                          "member_renew.out", "race_hold_during_renewal.py", "race_hold_during_renewal.out",
                          "reminder_timing.out", "return_during_renewal.out", "sweep_after_crash.out"]


class HandWrittenFormTest(unittest.TestCase):
    """The reading of How known in a report written by hand."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "reviews" / "evidence" / "04").mkdir(parents=True)
        for name in FAILURE_MODES_EVIDENCE + ["a.out", "b.out"]:
            (self.base / "reviews" / "evidence" / "04" / name).write_text("output")
        (self.base / "final-report.md").write_text("# Review\n\n## 1. Scope\n")
        self.cfg = self.base / "review.json"
        self.cfg.write_text(json.dumps({"report": "final-report.md",
                                        "coverage": {"reports": ["reviews/*.md"], "ledger": "coverage.json"}}))

    def tearDown(self):
        self.tmp.cleanup()

    def how_problems(self, text):
        """The How known problems of a report 04 with this text, every item placed."""
        (self.base / "reviews" / "04-failure-modes.md").write_text(text)
        with redirect_stdout(io.StringIO()):
            coverage.init(str(self.cfg))
        led = json.loads((self.base / "coverage.json").read_text())
        for e in led["items"]:
            e["omit"] = "x"
        (self.base / "coverage.json").write_text(json.dumps(led))
        found, _ = coverage.problems(str(self.cfg))
        return [f for f in found if "How known" in f]

    def test_the_items_of_a_hand_written_report_keep_their_pinned_ids(self):
        items = coverage.extract(HAND_WRITTEN / "04-failure-modes.md")
        self.assertEqual(FAILURE_MODES_IDS, [i["id"] for i in items])

    def test_a_report_with_how_known_on_indented_lines_passes(self):
        self.assertEqual([], self.how_problems((HAND_WRITTEN / "04-failure-modes.md").read_text()))

    def test_evidence_names_wrapped_onto_the_next_line_of_an_entry_are_read(self):
        text = (HAND_WRITTEN / "04-failure-modes.md").read_text()
        wrapped = text.replace("How known: run: `hold_notice_order.out` (control).",
                               "How known: run:\n  `hold_notice_order.out` (control).")
        wrapped = wrapped.replace("How known: run: `member_renew.py`, `member_renew.out` (m2).",
                                  "How known: run: `member_renew.py`,\n  `member_renew.out` (m2).")
        self.assertNotEqual(text, wrapped)
        self.assertEqual([], self.how_problems(wrapped))

    def test_evidence_names_wrapped_onto_the_next_line_of_a_finding_are_read(self):
        text = "# R\n\n### 1. A finding\n\n**How known:** run:\n`a.out`, `b.out`\n\n**Consequence:** Wrong.\n"
        self.assertEqual([], self.how_problems(text))

    def test_a_wrapped_line_still_shows_a_missing_file(self):
        text = "# R\n\n### 1. A finding\n\n**How known:** run:\n`a.out`, `gone.out`\n"
        self.assertEqual(1, len(self.how_problems(text)))
        self.assertIn("gone.out", self.how_problems(text)[0])

    def test_a_reading_that_passes_on_its_first_line_still_passes(self):
        text = ("# R\n\n## Verified clean\n\n- The thing holds. How known: run: `a.out`\n"
                "  and the code at `notes.clj` was read too.\n")
        self.assertEqual([], self.how_problems(text))

    def test_a_table_row_short_of_a_cell_reads_how_known_from_its_last_cell(self):
        text = ("# R\n\n## T\n\n| Path | Window | Repair | How known |\n|---|---|---|---|\n"
                "| `x` | the window | run: `a.out` |\n")
        self.assertEqual([], self.how_problems(text))

    def test_a_repository_path_in_a_run_is_not_an_evidence_file(self):
        text = ("# R\n\n## T\n\n| Window | How known |\n|---|---|\n"
                "| w | run: `return_during_renewal.out` (its `lending/returns.py` docstring names it) |\n")
        self.assertEqual([], self.how_problems(text))

    def test_an_escaped_pipe_does_not_split_a_cell(self):
        text = "# R\n\n## T\n\n| Claim | How known |\n|---|---|\n| `a \\| b` | run: `a.out` |\n"
        self.assertEqual([], self.how_problems(text))

    def test_names_after_the_input_label_are_not_evidence_files(self):
        text = ("# R\n\n## Verified clean\n\n- The id check holds.\n  How known: run: `a.out`\n"
                "  Input that would show it false: a `user.id` of another type\n"
                "- The name check holds. How known: run: `b.out`; input that would show it false: `Foo.Bar`\n")
        self.assertEqual([], self.how_problems(text))

    def test_a_how_known_after_a_blank_line_inside_an_entry_is_read(self):
        """Each lead has a Where or a paragraph, a blank line, then its How known, indented."""
        self.assertEqual([], self.how_problems((HAND_WRITTEN / "04-leads-blank-line.md").read_text()))

    def test_an_entry_ends_at_an_unindented_line_after_a_blank_line(self):
        text = "# R\n\n## Verified clean\n\n- The id check holds.\n\nHow known: run: `a.out`\n"
        self.assertEqual(1, len(self.how_problems(text)))
        self.assertIn("no How known", self.how_problems(text)[0])

    def test_a_number_in_a_run_is_not_an_evidence_file(self):
        """The How known of a clean row names `-0.5`, an input, after its evidence files."""
        for name in ("claims_1_6.py", "claims_1_6.out"):
            (self.base / "reviews" / "evidence" / "04" / name).write_text("output")
        self.assertEqual([], self.how_problems((HAND_WRITTEN / "01-verified-number.md").read_text()))

    def test_a_missing_evidence_file_whose_name_starts_with_a_digit_is_still_named(self):
        text = "# R\n\n### 1. A finding\n\n**How known:** run: `a.out`, `2.out`\n"
        self.assertEqual(1, len(self.how_problems(text)))
        self.assertIn("2.out", self.how_problems(text)[0])



class FormCheckTest(unittest.TestCase):
    """`coverage.py form <report>`: the form of one reviewer report, with no config, final report or ledger."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reviews = Path(self.tmp.name) / "reviews"
        self.evidence = self.reviews / "evidence" / "04"
        self.evidence.mkdir(parents=True)
        for name in FAILURE_MODES_EVIDENCE + ["a.out", "b.out", "claims_1_6.py", "claims_1_6.out"]:
            (self.evidence / name).write_text("output")

    def tearDown(self):
        self.tmp.cleanup()

    def form(self, text, *args):
        """(exit status, output) of the form check of a report 04 with this text."""
        path = self.reviews / "04-failure-modes.md"
        path.write_text(text)
        out = io.StringIO()
        with redirect_stdout(out):
            code = coverage.form_check(str(path), *args)
        return code, out.getvalue()

    def test_a_report_in_the_form_passes_with_status_0(self):
        text = ("# R\n\n### 1. A finding\n\n**How known:** run: `a.out`\n\n## Verified clean\n\n"
                "- The id check holds.\n  How known: run: `b.out`; input that would have shown it false: a `user.id` "
                "of another type\n\n## Crash windows\n\n| Window | How known |\n|---|---|\n| w | read: the window "
                "needs two machines, and the review has one |\n")
        code, out = self.form(text)
        self.assertEqual(0, code)
        self.assertIn("passes", out)

    def test_the_check_needs_no_config_final_report_or_ledger(self):
        code, _ = self.form("# R\n\n### 1. A finding\n\n**How known:** run: `a.out`\n")
        self.assertEqual(0, code)
        self.assertEqual(["reviews"], [p.name for p in Path(self.tmp.name).iterdir()])

    def test_a_finding_with_no_how_known_names_its_line_and_the_line_to_add(self):
        code, out = self.form("# R\n\n### 1. A finding\n\nDetails.\n")
        self.assertEqual(1, code)
        self.assertIn("04-failure-modes.md:3:", out)
        self.assertIn("finding 1", out)
        self.assertIn("**How known:** run: <evidence files>", out)

    def test_a_terms_table_under_a_numbered_heading_holds_no_items(self):
        code, out = self.form("# R\n\n## 2. Terms\n\n| Term | Meaning |\n|---|---|\n| ledger | the table |\n\n"
                              "## 3. Glossary\n\n| Term | Meaning |\n|---|---|\n| run | a probe |\n")
        self.assertEqual(0, code, out)
        self.assertIn("(0 items)", out)

    def test_a_row_with_no_how_known_says_to_fill_the_column(self):
        code, out = self.form("# R\n\n## Crash windows\n\n| Window | Repair |\n|---|---|\n| w | restart |\n")
        self.assertEqual(1, code)
        self.assertIn("04-failure-modes.md:7:", out)
        self.assertIn("How known column", out)

    def test_an_entry_with_no_how_known_says_to_add_the_indented_line(self):
        code, out = self.form("# R\n\n## Outside my perspective\n\n- The deploy order.\n")
        self.assertEqual(1, code)
        self.assertIn("04-failure-modes.md:5:", out)
        self.assertIn("  How known: run: <evidence files>", out)

    def test_a_missing_evidence_file_is_named_with_the_folder_and_the_ways_to_repair_it(self):
        code, out = self.form("# R\n\n### 1. A finding\n\n**How known:** run: `a.out`, `holds.csv`\n")
        self.assertEqual(1, code)
        self.assertIn("04-failure-modes.md:5:", out)
        self.assertIn("`holds.csv`", out)
        self.assertIn(str(self.evidence), out)
        self.assertIn("input that would have shown it false:", out)
        self.assertIn("path", out)

    def test_a_run_with_no_file_says_what_to_name(self):
        code, out = self.form("# R\n\n### 1. A finding\n\n**How known:** run: the probe\n")
        self.assertEqual(1, code)
        self.assertIn("names no evidence file", out)

    def test_a_read_without_a_reason_asks_for_the_reason(self):
        code, out = self.form("# R\n\n### 1. A finding\n\n**How known:** read: traced end to end\n")
        self.assertEqual(1, code)
        self.assertIn("why no run is possible", out)

    def test_a_how_known_of_neither_form_says_how_to_begin_it(self):
        code, out = self.form("# R\n\n### 1. A finding\n\n**How known:** probe output\n")
        self.assertEqual(1, code)
        self.assertIn("`run:`", out)
        self.assertIn("`read:`", out)

    def test_a_clean_entry_known_by_a_run_with_no_input_is_a_fault(self):
        code, out = self.form("# R\n\n## Verified clean\n\n- The id check holds.\n  How known: run: `a.out`\n")
        self.assertEqual(1, code)
        self.assertIn("04-failure-modes.md:6:", out)
        self.assertIn("; input that would have shown it false: <input>", out)

    def test_a_ruled_out_lead_and_a_verified_clean_row_need_the_input_too(self):
        text = ("# R\n\n## Leads checked and ruled out\n\n- Lead 1. How known: run: `a.out`\n\n"
                "## Verified clean\n\n| Claim | How known |\n|---|---|\n| c | run: `b.out` |\n")
        code, out = self.form(text)
        self.assertEqual(1, code)
        self.assertIn("04-failure-modes.md:5:", out)
        self.assertIn("04-failure-modes.md:11:", out)

    def test_an_input_that_wraps_onto_the_next_line_counts(self):
        text = ("# R\n\n## Verified clean\n\n- The id check holds.\n"
                "  How known: run: `a.out`; input that would have\n  shown it false: a `user.id` of another type\n")
        self.assertEqual(0, self.form(text)[0])

    def test_an_input_labelled_elsewhere_in_the_item_counts(self):
        """A report may put the labelled input in a row's first cell, or on its own line in an entry."""
        text = ("# R\n\n## Verified clean\n\n| What was checked | How known |\n|---|---|\n"
                "| A return closes the loan. Input that would have shown it false: a `tool.id` that has a hold "
                "| run: `a.out` |\n\n## Leads checked and ruled out\n\n"
                "- The notice is queued late. Ruled out.\n"
                "  How known: run: `b.out`\n  Input that would show it false: a hold placed during a renewal\n")
        self.assertEqual((0, "form"), (self.form(text)[0], self.form(text)[1][:4]))

    def test_a_clean_entry_known_by_reading_needs_no_input(self):
        text = ("# R\n\n## Verified clean\n\n- The comment is clear.\n"
                "  How known: read: the claim is about the wording\n")
        self.assertEqual(0, self.form(text)[0])

    def test_a_finding_or_another_row_known_by_a_run_is_not_asked_for_an_input(self):
        text = ("# R\n\n### 1. A finding\n\n**How known:** run: `a.out`\n\n## Crash windows\n\n"
                "| Window | How known |\n|---|---|\n| w | run: `b.out` |\n")
        self.assertEqual(0, self.form(text)[0])

    def test_an_unlabelled_input_gets_the_label_and_keeps_its_words(self):
        code, out = self.form((HAND_WRITTEN / "01-verified-number.md").read_text())
        self.assertEqual(1, code)
        self.assertEqual(3, out.count("; input that would have shown it false: <input>"))
        self.assertIn("keep", out)

    def test_each_clean_or_ruled_out_entry_without_its_input_is_one_fault(self):
        code, out = self.form((HAND_WRITTEN / "04-failure-modes.md").read_text())
        self.assertEqual(1, code)
        self.assertEqual(8, out.count("names no input"))

    def test_an_evidence_folder_can_be_given(self):
        other = Path(self.tmp.name) / "elsewhere"
        other.mkdir()
        (other / "c.out").write_text("output")
        text = "# R\n\n### 1. A finding\n\n**How known:** run: `c.out`\n"
        self.assertEqual(1, self.form(text)[0])
        self.assertEqual(0, self.form(text, str(other))[0])

    def test_the_command_line(self):
        path = self.reviews / "04-failure-modes.md"
        path.write_text("# R\n\n### 1. A finding\n\nDetails.\n")
        script = Path(__file__).with_name("coverage.py")
        run = subprocess.run([sys.executable, "-B", str(script), "form", str(path)], capture_output=True, text=True)
        self.assertEqual(1, run.returncode)
        self.assertIn("04-failure-modes.md:3:", run.stdout)
        path.write_text("# R\n\n### 1. A finding\n\n**How known:** run: `a.out`\n")
        run = subprocess.run([sys.executable, "-B", str(script), "form", str(path)], capture_output=True, text=True)
        self.assertEqual(0, run.returncode)


if __name__ == "__main__":
    unittest.main()
