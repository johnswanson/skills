"""Tests for the axes mode of build.py and status.py: the priority rules, the parsing of a finding's axes, every
refusal, the generated blocks, and a build of a small workspace in each mode.
Run: cd assets && python3 -m unittest test_axes"""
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

RULES = build.load_rules(build.ASSETS / "priority.json")

HEAD = """# Review

## 1. Scope

One paragraph.

### 1.3 Ratings

<!-- ratings:begin -->
<!-- ratings:end -->

## 2. Findings

"""

FINDING = """### 2.1 A renewal deletes a hold placed while it runs.

- **Consequence:** Severe. The member's hold is deleted, and the member loses the place in the queue.
- **Reached:** Rare. A hold is placed between the two reads of one renewal.
- **Fix:** Line. Read the hold queue once and decide from that value.
- **Evidence:** Test fails. **Change:** BETTER.
- **Where:** `src/app/hooks.clj:54-60`
- **Problem:** The guard reads the hold queue twice.
"""


def report(*findings):
    return HEAD + "\n".join(findings)


def finding(num="2.1", title="A title.", label="", consequence="Wrong. A feature fails.",
            reached="Common. Every save of a record.", fix="Local. Change one function.",
            evidence="Code reading. **Change:** NEW.", extra=()):
    """One finding in the axes format. An axis given as None is left out."""
    lines = [f"### {num} {label + ' ' if label else ''}{title}", ""]
    for key, value in (("Consequence", consequence), ("Reached", reached), ("Fix", fix), ("Evidence", evidence)):
        if value is not None:
            lines.append(f"- **{key}:** {value}")
    lines += list(extra) + [""]
    return "\n".join(lines)


def rate(text, rules=RULES):
    return build.rate_findings(text, rules)


class Refusal(unittest.TestCase):
    def refused(self, fn, *words):
        """`fn` stops the build, and the message holds every one of `words`."""
        with self.assertRaises(SystemExit) as cm:
            with redirect_stdout(io.StringIO()):
                fn()
        for w in words:
            self.assertIn(w, str(cm.exception))
        return str(cm.exception)


def rules_file(data):
    """The rules that build.load_rules reads from a file that holds `data` (an object, or the raw text)."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "my-rules.json"
        p.write_text(data if isinstance(data, str) else json.dumps(data))
        return build.load_rules(p)


def small_rules(adjustments=(), levels=("A", "B", "C"), top="A", **more):
    """Rules with the levels A, B and C, whose grid gives every cell the level `top`."""
    grid = {r: {c: top for c in build.AXIS["Reached"]["grid"]} for r in build.axis_levels("Consequence")}
    return {"levels": list(levels), "grid": grid, "outside": {"Unsupported": levels[-1]},
            "adjustments": list(adjustments), **more}


def rules_with_a_line_rule():
    """The skill's rules with one more adjustment, which a rules file may have: a fix of a few lines raises a base
    rank of Low or Minimal by one level. It tests Fix and uses base_in."""
    data = json.loads((build.ASSETS / "priority.json").read_text())
    data["adjustments"].insert(0, {"text": "A fix of a few lines, and a base rank of Low or Minimal: one level up.",
                                   "when": {"Fix": ["Line"]}, "base_in": ["Low", "Minimal"], "shift": 1})
    return rules_file(data)


class PriorityRules(Refusal):
    def compute(self, consequence, reached, fix="Local", change="NEW", rules=RULES, purpose=None):
        return build.compute_priority(rules, {"Consequence": consequence, "Reached": reached, "Fix": fix,
                                              "Change": change}, purpose)

    def priority(self, *args, **kw):
        return self.compute(*args, **kw)[0]

    def test_levels_of_the_starting_rules(self):
        self.assertEqual(RULES["levels"], ["High", "Medium", "Low", "Minimal"])

    def test_the_grid_gives_the_base_rank(self):
        want = {"Severe": ("High", "High", "High"), "Wrong": ("High", "High", "Medium"),
                "False": ("High", "High", "Medium"), "Unclear": ("Medium", "Medium", "Low"),
                "Untidy": ("Low", "Low", "Minimal"), "Fragile": ("Low", "Low", "Minimal"),
                "Friction": ("Low", "Low", "Minimal")}
        self.assertEqual(set(want), set(build.axis_levels("Consequence")))
        for consequence, ranks in want.items():
            for reached, rank in zip(("Always", "Common", "Rare"), ranks):
                # Fix Local and Change NEW meet no adjustment of the starting rules.
                self.assertEqual(self.compute(consequence, reached)[:2], (rank, rank), (consequence, reached))

    def test_fix_does_not_change_the_priority_under_the_starting_rules(self):
        self.assertEqual(build.rule_inputs(RULES), ["Consequence", "Reached", "Change"])
        for consequence in build.axis_levels("Consequence"):
            for reached in ("Always", "Common", "Rare", "Unsupported"):
                for change in ("NEW", "WORSE", "SAME", "BETTER", None):
                    got = {fix: self.compute(consequence, reached, fix=fix, change=change)
                           for fix in build.axis_levels("Fix")}
                    self.assertEqual(len(set(got.values())), 1, (consequence, reached, change))
                    # the sentence that says how the priority was reached does not mention Fix
                    self.assertNotIn("Fix", got["Line"][2])

    def test_a_rules_file_can_raise_a_fix_of_a_line(self):
        rules = rules_with_a_line_rule()
        self.assertEqual(build.rule_inputs(rules), ["Consequence", "Reached", "Fix", "Change"])
        self.assertEqual(self.priority("Friction", "Always", fix="Line", rules=rules), "Medium")
        self.assertEqual(self.priority("Fragile", "Rare", fix="Line", rules=rules), "Low")
        self.assertEqual(self.priority("Unclear", "Rare", fix="Line", rules=rules), "Medium")
        self.assertEqual(self.priority("Friction", "Always", fix="Local", rules=rules), "Low")
        # the base rank is Medium or High: no change
        self.assertEqual(self.priority("Wrong", "Rare", fix="Line", rules=rules), "Medium")
        self.assertEqual(self.priority("Severe", "Rare", fix="Line", rules=rules), "High")

    def test_same_and_better_lower_the_rank_unless_the_consequence_is_severe(self):
        for change in ("SAME", "BETTER"):
            self.assertEqual(self.priority("Wrong", "Always", change=change), "Medium")
            self.assertEqual(self.priority("False", "Common", change=change), "Medium")
            self.assertEqual(self.priority("Unclear", "Common", change=change), "Low")
            self.assertEqual(self.priority("Severe", "Rare", change=change), "High")
        for change in ("NEW", "WORSE", None):
            self.assertEqual(self.priority("Wrong", "Always", change=change), "High")

    def test_the_shifts_that_apply_are_added(self):
        # Low, one level up for the line and one level down for SAME: Low.
        self.assertEqual(self.compute("Friction", "Always", fix="Line", change="SAME", rules=rules_with_a_line_rule()),
                         ("Low", "Low", "Friction, Always: Low. Fix Line: one level up. Change SAME: one level down. Low."))
        # two adjustments in the same direction
        down = lambda text, change: {"text": text, "when": {"Change": [change, "WORSE"]}, "shift": -1}
        rules = rules_file(small_rules([down("One.", "SAME"), down("Two.", "BETTER")]))
        self.assertEqual(self.priority("Wrong", "Rare", change="WORSE", rules=rules), "C")
        self.assertEqual(self.priority("Wrong", "Rare", change="SAME", rules=rules), "B")

    def test_base_in_is_tested_against_the_base_rank(self):
        # Medium, and SAME brings it to Low; the line does not raise it, because the base rank is Medium.
        self.assertEqual(self.compute("Unclear", "Common", fix="Line", change="SAME", rules=rules_with_a_line_rule()),
                         ("Low", "Medium", "Unclear, Common: Medium. Fix Line: no change (the base rank is Medium). "
                                           "Change SAME: one level down. Low."))

    def test_the_result_is_kept_between_the_lowest_and_the_highest_level(self):
        self.assertEqual(self.compute("Friction", "Rare", change="SAME"),
                         ("Minimal", "Minimal", "Friction, Rare: Minimal. Change SAME: one level down. Minimal, the "
                                                "lowest level."))
        up = {"text": "Up.", "when": {"Fix": ["Design"]}, "shift": 1}
        rules = rules_file(small_rules([up, {**up, "text": "Up again."}]))
        self.assertEqual(self.compute("Wrong", "Rare", fix="Design", rules=rules),
                         ("A", "A", "Wrong, Rare: A. Fix Design: one level up. Fix Design: one level up. A, the highest "
                                    "level."))

    def test_the_sentence_names_an_adjustment_that_unless_stops(self):
        self.assertEqual(self.compute("Severe", "Common", change="SAME")[2],
                         "Severe, Common: High. Change SAME: no change (Consequence is Severe). High.")
        self.assertEqual(self.compute("Wrong", "Common")[2], "Wrong, Common: High. No adjustment applies.")

    def test_unsupported_is_outside_the_grid_and_takes_no_adjustment(self):
        self.assertEqual(self.compute("Severe", "Unsupported", fix="Line", change="NEW"),
                         ("Minimal", None, "Reached Unsupported: Minimal, with no adjustment."))
        rules = rules_file(small_rules([{"text": "Up.", "when": {"Fix": ["Line"]}, "shift": 1}], top="B",
                                       outside={"Unsupported": "B"}))
        self.assertEqual(self.priority("Wrong", "Rare", fix="Line", rules=rules), "A")
        self.assertEqual(self.priority("Wrong", "Unsupported", fix="Line", rules=rules), "B")

    def test_a_finding_without_change_meets_no_condition_on_change(self):
        rules = rules_file(small_rules([{"text": "Down.", "when": {"Fix": ["Line"]}, "unless": {"Change": ["NEW"]},
                                         "shift": -1}]))
        self.assertEqual(self.priority("Wrong", "Rare", fix="Line", change="NEW", rules=rules), "A")
        self.assertEqual(self.priority("Wrong", "Rare", fix="Line", change=None, rules=rules), "B")

    def test_an_adjustment_can_test_the_purpose_of_the_change(self):
        rules = rules_file(small_rules([{"text": "Down for a fix.", "when": {"Change": ["BETTER"], "purpose": ["fix"]},
                                         "shift": -1}]))
        self.assertEqual(self.compute("Wrong", "Rare", change="BETTER", rules=rules, purpose="fix"),
                         ("B", "A", "Wrong, Rare: A. Change BETTER, purpose fix: one level down. B."))
        # with another purpose, or with none in the config, the condition does not hold
        self.assertEqual(self.priority("Wrong", "Rare", change="BETTER", rules=rules, purpose="feature"), "A")
        self.assertEqual(self.priority("Wrong", "Rare", change="BETTER", rules=rules), "A")

    def test_no_starting_rule_tests_the_purpose(self):
        for a in RULES["adjustments"]:
            self.assertNotIn("purpose", {**a["when"], **a["unless"]})

    def test_any_of_the_four_axes_can_be_a_condition(self):
        for axis, level in (("Consequence", "Fragile"), ("Reached", "Common"), ("Fix", "Design"), ("Change", "WORSE")):
            rules = rules_file(small_rules([{"text": "Down.", "when": {axis: [level]}, "shift": -1}]))
            self.assertEqual(rules["adjustments"][0]["when"], {axis: [level]})

    def test_refused_rules_files(self):
        adj = lambda **kw: small_rules([{"text": "Down.", "when": {"Fix": ["Line"]}, "shift": -1, **kw}])
        refuse = lambda data, *words: self.refused(lambda: rules_file(data), "priority rules my-rules.json", *words)
        refuse(adj(when={"Evidence": ["Test fails"]}), "adjustment 1", "Evidence", "never changes the priority")
        refuse(adj(unless={"Evidence": ["Code reading"]}), "adjustment 1, unless", "Evidence")
        refuse(adj(when={"Severity": ["High"]}), "adjustment 1", "'Severity'")
        refuse(adj(when={"Fix": ["Tiny"]}), "adjustment 1", "Fix has no value 'Tiny'")
        refuse(adj(when={"Fix": "Line"}), "adjustment 1", "list")
        refuse(adj(when={"purpose": ["cleanup"]}), "purpose has no value 'cleanup'", "feature, fix, refactor")
        refuse(adj(when={}), "adjustment 1 needs a when")
        refuse(adj(shift=2), "shift must be 1")
        refuse(adj(shift=0), "shift must be 1")
        refuse(adj(text=""), "adjustment 1 needs a text")
        refuse(adj(base_in=["Z"]), "base_in", "'Z'", "not in levels")
        refuse(adj(extra=1), "adjustment 1 is an object with the keys")
        refuse(small_rules(levels=["A", "A", "C"]), "different names")
        refuse(small_rules(levels=["A", "Open Question", "C"]), "cannot be a priority level")
        refuse(small_rules(top="Z"), "grid, Severe, Always", "'Z'", "not in levels")
        refuse(small_rules(outside={}), "outside needs one level for each of Unsupported")
        refuse(small_rules(outside={"Unsupported": "C", "Unknown": "C"}), "outside needs one level")
        refuse(small_rules(outside={"Unsupported": "Z"}), "outside, Unsupported", "'Z'")
        missing_row = small_rules()
        del missing_row["grid"]["Fragile"]
        refuse(missing_row, "grid needs one entry for each level of Consequence")
        missing_cell = small_rules()
        del missing_cell["grid"]["Wrong"]["Rare"]
        refuse(missing_cell, "grid, Wrong", "Always, Common, Rare")
        extra_cell = small_rules()
        extra_cell["grid"]["Wrong"]["Unsupported"] = "C"
        refuse(extra_cell, "grid, Wrong", "nothing else")
        refuse(small_rules(rules=[]), "keys levels, grid, outside and adjustments")
        refuse({"levels": ["A"]}, "keys levels, grid, outside and adjustments")
        refuse("{not json", "not valid JSON")

    def test_the_axes_come_from_one_place(self):
        self.assertEqual(build.axis_levels("Consequence"),
                         ["Severe", "Wrong", "Fragile", "Friction", "False", "Unclear", "Untidy"])
        self.assertEqual(build.axis_levels("Reached"), ["Always", "Common", "Rare", "Unsupported", "Unknown"])
        payload = build.axes_payload(RULES, "fix")
        self.assertEqual([a["name"] for a in payload["axes"]], build.AXIS_NAMES)
        self.assertEqual(payload["grid"]["rows"], build.axis_levels("Consequence"))
        self.assertEqual(payload["grid"]["cols"], ["Always", "Common", "Rare"])
        self.assertEqual(payload["grid"]["rowGroups"], [{"name": "Code", "rows": ["Severe", "Wrong", "Fragile", "Friction"]},
                                                        {"name": "Prose", "rows": ["False", "Unclear", "Untidy"]}])
        self.assertEqual(payload["kind"], {"name": "Kind", "axis": "Consequence", "values": ["Code", "Prose"]})
        consequence = payload["axes"][0]
        self.assertEqual(consequence["groups"], ["Code", "Prose"])
        self.assertEqual({l["name"]: l["group"] for l in consequence["levels"]},
                         {"Severe": "Code", "Wrong": "Code", "Fragile": "Code", "Friction": "Code", "False": "Prose",
                          "Unclear": "Prose", "Untidy": "Prose"})
        self.assertEqual([l["group"] for l in payload["axes"][1]["levels"]], [None] * 5)
        self.assertEqual(payload["grid"]["cells"]["Wrong|Rare"], "Medium")
        self.assertEqual(payload["outside"], {"Unsupported": "Minimal"})
        self.assertEqual(payload["adjustments"], [a["text"] for a in RULES["adjustments"]])
        self.assertEqual((payload["purpose"], payload["questionOnly"]), ("fix", "Unknown"))
        self.assertEqual(payload["inputs"], ["Consequence", "Reached", "Change"])
        self.assertEqual(build.axes_payload(rules_with_a_line_rule())["inputs"], ["Consequence", "Reached", "Fix", "Change"])
        self.assertEqual({a["name"]: a["says"] for a in payload["axes"]}["Fix"], "how large the correction is")


class Parsing(Refusal):
    def test_an_ordinary_finding(self):
        ratings, plain = rate(report(FINDING))
        r = ratings["2.1"]
        self.assertEqual(r["levels"], {"Consequence": "Severe", "Reached": "Rare", "Fix": "Line",
                                       "Evidence": "Test fails", "Change": "BETTER"})
        self.assertEqual(r["facts"], {"Consequence": "The member's hold is deleted, and the member loses the place "
                                                     "in the queue.",
                                      "Reached": "A hold is placed between the two reads of one renewal.",
                                      "Fix": "Read the hold queue once and decide from that value."})
        self.assertEqual((r["priority"], r["computed"], r["base"], r["set"]), ("High", "High", "High", None))
        self.assertEqual(r["how"], "Severe, Rare: High. Change BETTER: no change (Consequence is Severe). High.")
        self.assertEqual((r["label"], r["kind"]), ("p0", "Code"))
        self.assertEqual(plain, [])

    def test_change_may_be_absent_or_a_bullet_of_its_own(self):
        r = rate(report(finding(evidence="Code reading.")))[0]["2.1"]
        self.assertIsNone(r["levels"]["Change"])
        self.assertEqual(r["priority"], "High")
        r = rate(report(finding(evidence="Code reading.", extra=["- **Change:** SAME."])))[0]["2.1"]
        self.assertEqual(r["levels"]["Change"], "SAME")
        self.assertEqual(r["priority"], "Medium")

    def test_the_kind_of_a_finding_follows_from_its_consequence_level(self):
        kinds = {"Severe": "Code", "Wrong": "Code", "Fragile": "Code", "Friction": "Code", "False": "Prose",
                 "Unclear": "Prose", "Untidy": "Prose"}
        for level, kind in kinds.items():
            r = rate(report(finding(consequence=f"{level}. A sentence of fact.")))[0]["2.1"]
            self.assertEqual(r["kind"], kind, level)
        # a finding that gives no Consequence has no kind
        r = rate(report(finding(label="[Merge Order]", consequence=None, reached=None, fix=None)))[0]["2.1"]
        self.assertIsNone(r["kind"])

    def test_a_sentence_may_continue_on_the_next_lines(self):
        text = report(finding(consequence="Wrong. A feature fails\n  when the list is empty,\n  and says nothing."))
        self.assertEqual(rate(text)[0]["2.1"]["facts"]["Consequence"],
                         "A feature fails when the list is empty, and says nothing.")

    def test_an_open_question_has_axes_and_no_priority(self):
        text = report(finding(label="[Open Question]", reached="Unknown. Nobody could say whether an instance is "
                                                               "ever upgraded in place."))
        r = rate(text)[0]["2.1"]
        self.assertEqual((r["label"], r["priority"], r["computed"], r["how"]), ("oq", None, None, None))
        self.assertEqual(r["levels"]["Reached"], "Unknown")

    def test_a_merge_order_finding_needs_only_evidence(self):
        text = report(finding(label="[Merge Order]", consequence=None, reached=None, fix=None, evidence="Test fails."))
        r = rate(text)[0]["2.1"]
        self.assertEqual((r["label"], r["priority"]), ("mo", None))
        self.assertEqual(r["levels"]["Consequence"], None)
        labels = build.priority_labels(RULES, rate(text)[0])
        self.assertEqual([l["name"] for l in labels], ["Open Question", "High", "Medium", "Low", "Minimal",
                                                       "Merge Order"])

    def test_merge_order_is_a_label_of_the_page_only_when_a_finding_has_it(self):
        labels = build.priority_labels(RULES, rate(report(FINDING))[0])
        self.assertEqual([(l["key"], l["name"], l["cls"]) for l in labels],
                         [("oq", "Open Question", "eye"), ("p0", "High", "rqd"), ("p1", "Medium", "req"),
                          ("p2", "Low", "opt"), ("p3", "Minimal", "nit")])

    def test_settled_disproven_and_information_have_no_axes(self):
        text = report(FINDING,
                      "### 2.2 The owner chose the removal.\n\n- **Evidence:** Settled.\n- **Problem:** A choice.\n",
                      "### 2.3 A suspected leak.\n\n- **Evidence:** Disproven.\n- **Test:** `ns/leak-test`\n",
                      "## 3. Checked and found correct\n\n- The guard holds.\n")
        ratings, plain = rate(text)
        self.assertEqual(list(ratings), ["2.1"])
        self.assertEqual(plain, ["2.2", "2.3", "3"])

    def test_a_person_can_set_the_priority(self):
        text = report(finding(consequence="Friction. The name misleads nobody.", fix="Line. Rename it.",
                              extra=["- **Priority:** High. The owner set it: the name is in the public API."]))
        r = rate(text)[0]["2.1"]
        self.assertEqual((r["priority"], r["computed"], r["label"]), ("High", "Low", "p0"))
        self.assertEqual(r["set"], "The owner set it: the name is in the public API.")

    def test_a_section_without_subsections_can_be_a_finding(self):
        text = HEAD.replace("## 2. Findings\n\n", "") + FINDING.replace("### 2.1", "## 2.")
        self.assertEqual(rate(text)[0]["2"]["priority"], "High")

    def test_a_bullet_inside_a_code_block_is_not_an_axis(self):
        text = report(finding(extra=["- **Current text:**", "", "  ```", "- **Consequence:** Severe. Not an axis.",
                                     "  ```"]))
        self.assertEqual(rate(text)[0]["2.1"]["levels"]["Consequence"], "Wrong")

    def test_text_after_the_list_is_not_part_of_the_last_bullet(self):
        text = report("### 2.1 A title.\n\n- **Consequence:** Wrong. A feature fails.\n- **Reached:** Rare. One "
                      "state.\n- **Evidence:** Code reading.\n- **Fix:** Line. One line.\n\nA closing paragraph.\n")
        self.assertEqual(rate(text)[0]["2.1"]["facts"]["Fix"], "One line.")

    # ---- the refusals: each names the finding
    def test_a_missing_axis(self):
        for axis in ("consequence", "reached", "fix", "evidence"):
            msg = self.refused(lambda: rate(report(finding(**{axis: None}))), "Section 2.1", "A title.",
                               f"**{axis.capitalize()}:** bullet is missing")
            self.assertTrue(msg.startswith("build: "))

    def test_an_open_question_may_leave_out_consequence_reached_and_fix(self):
        text = report(finding(label="[Open Question]", consequence=None, reached=None, fix=None,
                              evidence="Code reading."))
        r = rate(text)[0]["2.1"]
        self.assertEqual((r["label"], r["priority"]), ("oq", None))
        self.assertEqual(r["levels"], {"Consequence": None, "Reached": None, "Fix": None, "Evidence": "Code reading",
                                       "Change": None})
        self.assertEqual(r["facts"], {})

    def test_an_open_question_needs_evidence_and_its_axes_are_checked_when_given(self):
        self.refused(lambda: rate(report(finding(label="[Open Question]", consequence=None, reached=None, fix=None,
                                                 evidence=None))), "Section 2.1", "**Evidence:** bullet is missing")
        self.refused(lambda: rate(report(finding(label="[Open Question]", reached=None, fix="Tiny. One word."))),
                     "Section 2.1", "Fix has no level 'Tiny'")
        self.refused(lambda: rate(report(finding(label="[Open Question]", consequence="Wrong."))), "Section 2.1",
                     "**Consequence:** Wrong has no sentence")

    def test_a_level_that_the_axis_does_not_have(self):
        self.refused(lambda: rate(report(finding(consequence="High. A feature fails."))), "Section 2.1",
                     "Consequence has no level 'High'", "Severe, Wrong, Fragile, Friction, False, Unclear, Untidy")
        self.refused(lambda: rate(report(finding(reached="rare. One state."))), "Section 2.1", "'rare'")
        self.refused(lambda: rate(report(finding(evidence="Confirmed."))), "Section 2.1", "Evidence has no level")
        self.refused(lambda: rate(report(finding(evidence="Code reading. **Change:** OLD."))), "Section 2.1",
                     "Change has no level 'OLD'")

    def test_a_level_without_its_sentence(self):
        for axis in ("consequence", "reached", "fix"):
            level = {"consequence": "Wrong", "reached": "Rare", "fix": "Line"}[axis]
            for text in (level, level + "."):
                self.refused(lambda: rate(report(finding(**{axis: text}))), "Section 2.1",
                             f"**{axis.capitalize()}:** {level} has no sentence")

    def test_reached_unknown_outside_an_open_question(self):
        self.refused(lambda: rate(report(finding(reached="Unknown. Nobody could say."))), "Section 2.1",
                     "Reached is Unknown", "[Open Question]")

    def test_a_priority_whose_level_the_rules_lack(self):
        self.refused(lambda: rate(report(finding(extra=["- **Priority:** Must fix. The owner set it."]))),
                     "Section 2.1", "'Must fix'", "High, Medium, Low, Minimal")

    def test_a_priority_that_does_not_say_who_set_it(self):
        self.refused(lambda: rate(report(finding(extra=["- **Priority:** High."]))), "Section 2.1",
                     "does not say who set it")

    def test_a_priority_on_a_finding_that_has_none(self):
        self.refused(lambda: rate(report(finding(label="[Open Question]",
                                                 extra=["- **Priority:** High. The owner set it."]))),
                     "Section 2.1", "[Open Question] has no priority")

    def test_a_label_of_the_label_mode(self):
        self.refused(lambda: rate(report(finding(label="[Required]"))), "Section 2.1", "[Required]",
                     "only [Open Question] and [Merge Order]")

    def test_a_bullet_of_the_label_mode(self):
        old = "### 2.1 A title.\n\n- **Severity:** High. **Status:** Test fails. **Base:** NEW.\n"
        self.refused(lambda: rate(report(old)), "Section 2.1", "**Severity:**", "label format")
        self.refused(lambda: rate(report(finding(extra=["- **Status:** Test fails."]))), "Section 2.1", "**Status:**")

    def test_two_bullets_of_one_axis(self):
        self.refused(lambda: rate(report(finding(extra=["- **Fix:** Line. Another one."]))), "Section 2.1",
                     "two **Fix:** bullets")
        self.refused(lambda: rate(report(finding(extra=["- **Change:** SAME."]))), "Section 2.1",
                     "two **Change:** values")

    def test_an_evidence_bullet_that_holds_more_than_its_two_values(self):
        self.refused(lambda: rate(report(finding(evidence="Test fails. The test is new. **Change:** NEW."))),
                     "Section 2.1", "the Evidence bullet must read")
        self.refused(lambda: rate(report(finding(evidence="Test fails (one half). **Change:** NEW. See below."))),
                     "Section 2.1", "the Evidence bullet must read")

    def test_a_settled_or_disproven_finding_with_axes(self):
        self.refused(lambda: rate(report(finding(evidence="Disproven."))), "Section 2.1",
                     "Evidence Disproven has no axes", "**Consequence:**")
        self.refused(lambda: rate(report(finding(label="[Open Question]", evidence="Settled."))), "Section 2.1",
                     "Evidence has no level 'Settled'")

    def test_a_problem_bullet_without_axes(self):
        self.refused(lambda: rate(report("### 2.1 A title.\n\n- **Where:** `a/b.clj:1`\n- **Problem:** It fails.\n")),
                     "Section 2.1", "**Problem:** bullet and no axes")

    def test_a_long_title_is_shortened_in_the_message(self):
        msg = self.refused(lambda: rate(report(finding(title="A very long title " * 10, fix=None))), "Section 2.1")
        self.assertIn("...", msg)
        self.assertLess(len(msg), 220)


REFERENCES = build.ASSETS.parent / "references"


def bold_rows(text):
    """`{name: [the other cells]}` for the table rows of a Markdown text whose first cell is one bold word."""
    rows = {}
    for line in text.splitlines():
        m = re.match(r"^\| \*\*(\w+)\*\* \|(.*)\|$", line)
        if m:
            rows[m.group(1)] = [c.strip() for c in m.group(2).split("|")]
    return rows


class TheTextIsTheContract(unittest.TestCase):
    """AXES against the tables of references/axes.md and the Terms rows of references/page-format.md."""
    ROWS = bold_rows((REFERENCES / "axes.md").read_text())
    FORMAT = (REFERENCES / "page-format.md").read_text()

    def test_the_axes_and_what_each_states(self):
        self.assertEqual(list(self.ROWS)[:5], build.AXIS_NAMES)
        for a in build.AXES:
            self.assertEqual(self.ROWS[a["name"]][0].replace("(no sentence) ", ""), a["states"], a["name"])
            self.assertEqual(self.ROWS[a["name"]][0].startswith("(no sentence)"), not a["sentence"], a["name"])

    def test_the_levels_of_each_axis_and_their_order(self):
        for axis in ("Consequence", "Reached", "Fix", "Change"):
            listed = re.findall(r"\b[A-Z][A-Za-z]+\b", self.ROWS[axis][1])
            self.assertEqual(listed, build.axis_levels(axis), axis)
        # the tables of the levels, in the order of the file: Consequence (code, then prose), Reached, Fix
        tabled = list(self.ROWS)[5:]
        self.assertEqual(tabled, build.axis_levels("Consequence") + build.axis_levels("Reached") + build.axis_levels("Fix"))

    def test_the_tooltip_of_a_consequence_or_fix_level_is_the_sentence_of_its_table(self):
        for axis in ("Consequence", "Fix"):
            for level, meaning in build.AXIS[axis]["levels"]:
                self.assertEqual(meaning, self.ROWS[level][0].replace("`", ""), level)

    def test_the_evidence_values_of_the_page_format_are_those_of_the_build(self):
        listed = re.findall(r"^- `([^`]+)`: (.*?)(?=\n- `|\n\n)", self.FORMAT, re.M | re.S)
        values = build.AXIS["Evidence"]["levels"] + list(build.NO_AXES_EVIDENCE.items())
        self.assertEqual([(v, " ".join(m.split())) for v, m in listed], [(v, m[0].lower() + m[1:]) for v, m in values])

    def test_the_standard_terms_rows_are_the_meanings_of_the_axes(self):
        rows = dict(build.standard_terms(grades=False))
        values = build.axis_levels("Evidence") + list(build.NO_AXES_EVIDENCE) + build.axis_levels("Change")
        self.assertEqual(list(rows), values)
        for value, meaning in build.AXIS["Evidence"]["levels"] + list(build.NO_AXES_EVIDENCE.items()):
            self.assertEqual(rows[value], "Evidence: " + meaning[0].lower() + meaning[1:], value)

    def test_the_standard_change_rows_are_the_full_definitions_of_the_classification(self):
        """The Terms rows give the full definitions of references/classification.md, "Evidence and Change", not the
        short tooltips of AXES."""
        text = (REFERENCES / "classification.md").read_text()
        listed = dict(re.findall(r"^- \*\*([A-Z]+)\*\*: (.*?)(?=\n- \*\*|\n\n)", text, re.M | re.S))
        rows = dict(build.standard_terms(grades=False))
        for value in build.axis_levels("Change"):
            self.assertEqual(rows[value], "Change: " + " ".join(listed[value].split()), value)
        self.assertIn("compare the problem at the two commits, never the product with and without the feature",
                      rows["NEW"])

    def test_the_grades_are_those_of_the_follow_up_round(self):
        table = bold_rows((REFERENCES / "follow-up-round.md").read_text())
        self.assertEqual([(w, table[w][0]) for w, _ in build.GRADES], list(build.GRADES))
        self.assertEqual(build.GRADE_WORDS, tuple(w for w, _ in build.GRADES))
        rows = dict(build.standard_terms(grades=True))
        self.assertIn("Reviewed commit, new head", rows)
        for word, meaning in build.GRADES:
            self.assertEqual(rows[word], "A grade: " + meaning[0].lower() + meaning[1:], word)

    def test_the_priority_levels(self):
        text = (REFERENCES / "classification.md").read_text()
        self.assertIn(f"The levels are {', '.join(RULES['levels'][:-1])} and {RULES['levels'][-1]}, in that order.", text)


class Grades(Refusal):
    """The grade bullets of a follow-up round, as references/follow-up-round.md gives them."""
    SETTLED = "### 2.2 The owner chose the removal.\n\n- **Evidence:** Settled.\n- **Problem:** A choice.\n"

    def test_a_settled_record_takes_no_grade(self):
        graded = self.SETTLED.replace("- **Problem:**", "- **At abc1234:** OPEN. Still chosen.\n- **Problem:**")
        self.refused(lambda: build.load_grades(report(FINDING, graded)), "Section(s) 2.2", "Settled record", "At bullets")
        self.assertEqual(build.load_grades(report(FINDING, self.SETTLED)), {})
        # in the label mode, a Settled status may carry a grade
        label = "## 2. F\n\n### 2.1 One.\n\n- **Severity:** Low. **Status:** Settled.\n- **At abc1234:** OPEN. Still.\n"
        self.assertEqual(build.load_grades(label), {"2.1": {"grade": "OPEN", "grade_sha": "abc1234"}})

    def test_a_grade_bullet_in_any_other_form_is_refused(self):
        for bullet in ("- **At abc1234 (PR 3):** FIXED. Done.", "- **At abc1234**: FIXED. Done.",
                       "- **At abc1234** FIXED. Done.", "- **At `abc1234`:** FIXED. Done.", "- **At abc1234:**",
                       "- **At abc1234:** STALE. Gone.", "- **At abc1234:** VERIFIED. Still fails.",
                       "- **At abc1234:** Fixed. Done."):
            self.refused(lambda: build.load_grades(report(FINDING + bullet + "\n")), "Section 2.1")
        ok = FINDING + "- **At abc1234:** OPEN. Still fails.\n- **At def5678:** FIXED. Read once (PR 3).\n"
        self.assertEqual(build.load_grades(report(ok)), {"2.1": {"grade": "FIXED", "grade_sha": "def5678"}})

    def test_the_other_bullets_of_a_round_are_no_grades(self):
        text = report(FINDING + "- **At abc1234:** CHANGED. One half is corrected.\n"
                                "- **Rating changed:** Fix was Design; at `abc1234` one function is left. The user agreed.\n"
                                "- **Earlier, at 0123456:** the card as the first round wrote it.\n"
                                "  - **Where:** `src/app/hooks.clj:40-46`\n")
        self.assertEqual(build.load_grades(text), {"2.1": {"grade": "CHANGED", "grade_sha": "abc1234"}})
        self.assertEqual(rate(text)[0]["2.1"]["priority"], "High")

    def test_an_answered_open_question_in_each_of_its_three_forms(self):
        answer = "- **Answer:** The author answered: a renewal of an overdue loan is refused.\n"
        text = report(
            # the code changed to the chosen behavior: the label stays, and the grade is FIXED
            finding(num="2.1", label="[Open Question]", reached="Unknown. Nobody could say.",
                    extra=["- **At abc1234:** FIXED. The renewal refuses an overdue loan.", answer.strip()]),
            # the current behavior was the choice: a Settled record, without label and without grade
            "### 2.2 The renewal refuses an overdue loan.\n\n- **Evidence:** Settled.\n" + answer,
            # the answer leaves a defect: an ordinary finding with the round's grade
            finding(num="2.3", extra=["- **At abc1234:** OPEN. The member page still renews an overdue loan.", answer.strip()]))
        ratings, plain = rate(text)
        self.assertEqual((ratings["2.1"]["label"], ratings["2.3"]["priority"], plain), ("oq", "High", ["2.2"]))
        self.assertIn("| Settled | 2.2 |", status.ratings_block(text, RULES, ratings, plain))
        block = status.status_block(text, build.rating_names(ratings), build.label_order(RULES))
        self.assertIn("| | Open Question | High | All |\n|---|---|---|---|\n| OPEN | 0 | 1 | 1 |\n| FIXED | 1 | 0 | 1 |\n"
                      "| Total | 1 | 1 | 2 |", block)
        self.assertIn("- **Open Question:** none.\n- **High:** 1.\n  - 2.3 (OPEN): A title.", block)
        self.assertNotIn("2.2", block)


@unittest.skipUnless(shutil.which("node"), "the toggles of the page are JavaScript")
class Toggles(unittest.TestCase):
    """The toggles of the filter block above the table of findings (template.html): every toggle starts on, and the
    list behind a row keeps the values that are on, empty when all are. A row shows every level of its scale, and the
    toggle of a level that no finding has is disabled: neither on nor off."""
    ALL = ["open", "fixed", "changed", "none"]
    # The Fix row of a review in which no finding is rated Design, for the scripts below: `buttons` stand for the
    # buttons that the page makes from the attributes that levelToggles gives. `fake` keeps of a button what the
    # toggles read and write: its attributes, its dataset, and `disabled`, which a browser sets from the attribute.
    FIX_ROW = """
function fake(attrs) {
  var b = { attrs: {}, dataset: {} };
  Object.keys(attrs).forEach(function (k) {
    if (k === "text") { b.text = attrs[k]; return; }
    b.attrs[k] = attrs[k];
    if (k.indexOf("data-") === 0) b.dataset[k.slice(5)] = attrs[k];
  });
  b.disabled = "disabled" in b.attrs;
  b.setAttribute = function (k, v) { b.attrs[k] = v; };
  b.closest = function () { return b; };
  return b;
}
var findings = [{ axes: { levels: { Fix: "Local" } } }, { axes: { levels: { Fix: "Line" } } }];
var toggles = levelToggles("Fix", LEVELS, findings), buttons = toggles.map(fake);
var all = liveToggles(buttons).map(function (b) { return b.dataset.level; });
function out(v) { process.stdout.write(JSON.stringify(v)); }
"""

    def page(self, *names):
        """NONE_ON and the functions `names` of the page's script, as the template holds them."""
        source = (build.ASSETS / "template.html").read_text()
        parts = [re.search(r'^  var NONE_ON = "[^"]*";$', source, re.M)] + [
            re.search(r"^  function %s\([^)]*\) \{\n.*?\n  \}$" % re.escape(n), source, re.M | re.S) for n in names]
        self.assertTrue(all(parts), f"template.html no longer holds NONE_ON and {', '.join(names)} in the form that "
                                    "this test reads")
        return "\n".join(m.group(0) for m in parts) + "\n"

    def node(self, script):
        return json.loads(subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout)

    def flipped(self, state, value):
        return self.node(self.page("flipped") + f"process.stdout.write(JSON.stringify("
                         f"flipped({json.dumps(state)}, {json.dumps(value)}, {json.dumps(self.ALL)})));")

    def fix_row(self, script):
        """The result of `script`, which runs after FIX_ROW with the functions of the toggles."""
        levels = [{"name": n, "meaning": m} for n, m in build.AXIS["Fix"]["levels"]]
        functions = self.page("flipped", "flippedRow", "toggleAttrs", "levelToggles", "liveToggles", "press", "glanceCountText")
        return self.node(functions + f"var LEVELS = {json.dumps(levels)};" + self.FIX_ROW + script)

    def test_a_click_turns_one_toggle_off_and_the_others_stay_on(self):
        self.assertEqual(self.flipped([], "fixed"), ["open", "changed", "none"])
        self.assertEqual(self.flipped(["open", "changed", "none"], "changed"), ["open", "none"])

    def test_a_second_click_turns_the_toggle_on_again_and_a_full_row_is_the_empty_list(self):
        self.assertEqual(self.flipped(["open", "changed", "none"], "fixed"), [])
        self.assertEqual(self.flipped(["open"], "fixed"), ["open", "fixed"])

    def test_with_every_toggle_off_the_list_matches_nothing(self):
        none_on = self.flipped(["open"], "open")
        self.assertEqual(len(none_on), 1)
        self.assertNotIn(none_on[0], self.ALL)
        self.assertEqual(self.flipped(none_on, "fixed"), ["fixed"])

    def test_a_saved_list_names_the_toggles_that_are_on(self):
        # A saved list names the values to show. A value that the row has no toggle for (a grade that no finding has)
        # is dropped at the next click.
        self.assertEqual(self.flipped(["open", "refuted"], "fixed"), ["open", "fixed"])

    def test_a_row_lists_every_level_of_its_scale_and_disables_a_level_that_no_finding_has(self):
        line, local, design = self.fix_row("out(toggles);")
        meaning = dict(build.AXIS["Fix"]["levels"])
        self.assertEqual([t["data-level"] for t in (line, local, design)], ["Line", "Local", "Design"])
        self.assertEqual([t["text"] for t in (line, local, design)], ["Line", "Local", "Design"])
        for t in (line, local, design):
            self.assertEqual((t["type"], t["data-afilter"]), ("button", "Fix"))
        for t in (line, local):
            self.assertNotIn("disabled", t)
            self.assertEqual((t["aria-pressed"], t["title"]), ("false", meaning[t["text"]]))
        self.assertIn("disabled", design)
        self.assertNotIn("aria-pressed", design)
        self.assertTrue(design["title"].startswith("No finding has this level."), design["title"])
        self.assertIn(meaning["Design"], design["title"])

    def test_a_toggle_of_another_row_is_disabled_when_no_finding_has_its_value(self):
        used, unused = self.fix_row('out([toggleAttrs({ pfilter: "#41" }, "#41", true, "", "No finding names this PR."),'
                                    '     toggleAttrs({ pfilter: "#42" }, "#42", false, "", "No finding names this PR.")]);')
        self.assertEqual(used, {"type": "button", "data-pfilter": "#41", "aria-pressed": "false", "text": "#41"})
        self.assertEqual(unused, {"type": "button", "data-pfilter": "#42", "disabled": "",
                                  "title": "No finding names this PR.", "text": "#42"})

    def test_a_disabled_level_is_never_among_the_levels_that_are_on_or_off(self):
        r = self.fix_row("""
var lists = [], list = [];
// every toggle of the row that a click reaches, off and on again, one after the other and then together
all.concat(all, all.slice().reverse(), all).forEach(function (k) { list = flipped(list, k, all); lists.push(list); });
out({ all: all, lists: lists, saved: flipped(["Line", "Design"], "Local", all),
      grid: flipped(["Design"], "Local", all) });""")
        self.assertEqual(r["all"], ["Line", "Local"])
        self.assertEqual(r["lists"], [["Local"], ["-"], ["Line"], [], ["Line"], ["-"], ["Line"], []])
        # A list that names the level, saved by an earlier build of the page or set by a cell of the grid, loses it
        # at the next click; with the two toggles of the row on, the row filters nothing.
        self.assertEqual(r["saved"], [])
        self.assertEqual(r["grid"], ["Local"])

    def test_a_click_on_the_label_of_a_row_leaves_a_disabled_level_alone(self):
        r = self.fix_row("""
var steps = [], list = [];
function paint() {
  buttons.forEach(function (b) { press(b, list, b.dataset.level); });
  steps.push({ list: list, buttons: buttons.map(function (b) { return Object.assign({}, b.attrs); }) });
}
paint();
list = flippedRow(list); paint();
list = flippedRow(list); paint();
out({ made: toggles, steps: steps, some_off: flippedRow(["Line"]) });""")
        design = {k: v for k, v in r["made"][2].items() if k != "text"}
        self.assertIn("disabled", design)
        self.assertEqual([s["list"] for s in r["steps"]], [[], ["-"], []])
        for step, pressed in zip(r["steps"], ("true", "false", "true")):
            self.assertEqual([b["aria-pressed"] for b in step["buttons"][:2]], [pressed, pressed])
            self.assertEqual(step["buttons"][2], design)
        self.assertEqual(r["some_off"], [])

    def test_the_count_line_is_unchanged_by_a_disabled_level(self):
        r = self.fix_row("""
function lines(list) {
  var pass = findings.filter(function (f) { return !list.length || list.indexOf(f.axes.levels.Fix) >= 0; }).length;
  return [glanceCountText(pass, 0, findings.length, "", list.length > 0),
          glanceCountText(pass, findings.length - pass, findings.length, " guard ", list.length > 0)];
}
var off = flipped([], "Line", all), on = flipped(off, "Line", all);
out({ start: lines([]), off: lines(off), on: lines(on),
      row_off: lines(flippedRow([])), row_on: lines(flippedRow(flippedRow([]))),
      one: lines(["Line"]), rest_on: lines(flipped(["Line"], "Local", all)) });""")
        start = ["Showing all 2 findings.", "2 findings match \u201Cguard\u201D."]
        self.assertEqual(r["start"], start)
        self.assertEqual(r["off"], ["Showing 1 of 2 findings. The filters apply to this table and to the report below.",
                                    "2 findings match \u201Cguard\u201D: 1 matches the filters, 1 does not."])
        self.assertEqual(r["on"], start)
        # A list that names one level, as a cell of the grid leaves the list of its two axes: with the other toggle
        # turned on, the two toggles of the row are on and no filter is set, although the row shows a third level.
        self.assertEqual(r["one"], r["off"][:1] + ["2 findings match \u201Cguard\u201D: 1 matches the filters, 1 does not."])
        self.assertEqual(r["rest_on"], start)
        self.assertEqual(r["row_off"], ["Showing 0 of 2 findings. The filters apply to this table and to the report below.",
                                        "2 findings match \u201Cguard\u201D: 0 match the filters, 2 do not."])
        self.assertEqual(r["row_on"], start)


class TestNames(unittest.TestCase):
    def test_only_test_bullets_name_tests(self):
        text = report(finding(extra=["- **Problem:** The flag `--dry-run-test` and `other.ns/not-a-test` are words.",
                                     "- **Tests:** `my.ns/first-test`, `second-test`",
                                     "- **File:** `test/my/ns_test.clj`"]),
                      finding(num="2.2", extra=["- **Test:** `my.ns/third-test`"]))
        self.assertEqual(build.test_bullet_names(text), ["first-test", "second-test", "third-test"])


class GeneratedBlocks(unittest.TestCase):
    TEXT = report(
        FINDING,
        finding(num="2.2", label="[Open Question]", reached="Unknown. Nobody could say.",
                extra=["- **At abc1234:** OPEN. Still asked."]),
        finding(num="2.3", consequence="Friction. A name repeats.", fix="Line. Rename it.",
                extra=["- **Priority:** High. The owner set it: the name is public.",
                       "- **At abc1234:** FIXED. Renamed."]),
        finding(num="2.4", extra=["- **At abc1234:** OPEN. Still fails."]),
        "### 2.5 The owner chose it.\n\n- **Evidence:** Settled.\n",
        "### 2.6 A suspected leak.\n\n- **Evidence:** Disproven.\n",
        "## 3. Checked and found correct\n\n- The guard holds.\n")

    def test_the_ratings_block(self):
        ratings, plain = rate(self.TEXT)
        self.assertEqual(status.ratings_block(self.TEXT, RULES, ratings, plain).split("\n"), [
            "<!-- ratings:begin -->", "",
            "| Suggested priority | Findings |", "|---|---|",
            "| Open Question | 2.2 |", "| High | 2.1, 2.3 (set by a person), 2.4 |", "| Medium | none |", "| Low | none |",
            "| Minimal | none |", "| Settled | 2.5 |", "| Disproven | 2.6 |", "",
            "Priorities that a person set, against the priority that the rules compute: 2.3 (High, computed Low).",
            "", "<!-- ratings:end -->"])

    def test_the_status_block_counts_by_priority_in_the_axes_mode(self):
        ratings, _ = rate(self.TEXT)
        block = status.status_block(self.TEXT, build.rating_names(ratings), build.label_order(RULES))
        self.assertIn("| | Open Question | High | All |", block)
        self.assertIn("| OPEN | 1 | 1 | 2 |", block)
        self.assertIn("| FIXED | 0 | 1 | 1 |", block)
        # 2.1 has no grade: it is counted, and it is not done
        self.assertIn("| Not graded | 0 | 1 | 1 |", block)
        self.assertIn("| Total | 1 | 3 | 4 |", block)
        self.assertIn("  - 2.1 (not graded): A renewal deletes a hold placed while it runs.", block)
        self.assertIn("Findings not done (any grade but FIXED, DISMISSED, REFUTED), by priority:", block)
        self.assertIn("- **Open Question:** 1.\n  - 2.2 (OPEN): A title.", block)
        self.assertIn("- **High:** 2.\n", block)
        self.assertIn("  - 2.4 (OPEN): A title.", block)

    def test_the_status_block_of_the_label_mode_is_unchanged(self):
        text = ("# R\n\n## 2. F\n\n### 2.1 [Required] One.\n\n- **Severity:** High. **Status:** Test fails.\n"
                "- **At abc1234:** OPEN. Still.\n\n### 2.2 [Optional] Two.\n\n- **Severity:** Low. **Status:** Code "
                "reading.\n- **At abc1234:** FIXED. Done.\n")
        self.assertEqual(status.status_block(text).split("\n"), [
            "<!-- status:begin -->", "", "| | Required | Optional | All |", "|---|---|---|---|",
            "| OPEN | 1 | 0 | 1 |", "| FIXED | 0 | 1 | 1 |", "| Total | 1 | 1 | 2 |", "",
            "Findings not done (any grade but FIXED, DISMISSED, REFUTED), by label:", "",
            "- **Required:** 1.", "  - 2.1 (OPEN): One.", "- **Optional:** none.", "", "<!-- status:end -->"])

    def prs(self, entries):
        cfg = {"repo": "owner/repo", "prs": entries}
        answer = {f"p{p['pr']}": {"state": "OPEN", "isDraft": False, "mergedAt": None, "headRefOid": "a" * 40,
                                  "mergeCommit": None} for p in entries}
        real, status.gh_prs = status.gh_prs, lambda _cfg: answer
        try:
            return status.prs_block(cfg)
        finally:
            status.gh_prs = real

    def test_the_pr_table_shows_the_recommendation_beside_the_decision(self):
        block = self.prs([{"pr": 1, "graded_head": "a" * 11, "recommendation": "APPROVE: no open finding",
                           "verdict": "REQUEST CHANGES: the owner wants 2.1 fixed first", "verdict_at": "a" * 11},
                          {"pr": 2, "graded_head": "a" * 11, "verdict": "APPROVE", "verdict_at": "a" * 40}])
        self.assertIn("| PR | Head graded | On GitHub (generated) | Reviewer agent's recommendation | Decision |", block)
        self.assertIn("| #1 | `aaaaaaaaaaa` | OPEN | APPROVE: no open finding | REQUEST CHANGES: the owner wants 2.1 "
                      "fixed first (decided at `aaaaaaaaaaa`) |", block)
        self.assertIn("| #2 | `aaaaaaaaaaa` | OPEN | None given. | APPROVE (decided at `aaaaaaaaaaa`) |", block)

    def test_the_decision_cell_holds_only_what_the_config_holds(self):
        block = self.prs([{"pr": 1, "graded_head": "a" * 11, "recommendation": "Ready: no finding is open."},
                          {"pr": 2, "graded_head": "a" * 11}])
        self.assertIn("| #1 | `aaaaaaaaaaa` | OPEN | Ready: no finding is open. | No decision is recorded. |", block)
        self.assertIn("| #2 | `aaaaaaaaaaa` | OPEN | None given. | No decision is recorded. |", block)

    def test_the_pr_table_has_no_recommendation_column_when_no_entry_has_one(self):
        block = self.prs([{"pr": 1, "graded_head": "a" * 11, "verdict": "APPROVE", "verdict_at": "a" * 11}])
        self.assertIn("| PR | Head graded | On GitHub (generated) | Decision |", block)
        self.assertNotIn("recommendation", block)


TEST_FILE = """(ns my.app.guard-test
  (:require [clojure.test :refer [deftest is]]))

(deftest guard-holds-test
  (is (= 1 1)))
"""


class Workspace(Refusal):
    """A build of a small workspace: a git repository with one commit, which holds a README and the file that FINDING
    cites, a report, and a config."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main", ".")
        (self.ws / "README.md").write_text("A repository.\n")
        (self.ws / "src/app").mkdir(parents=True)
        (self.ws / "src/app/hooks.clj").write_text("(ns app.hooks)\n")
        self.git("add", "README.md", "src/app/hooks.clj")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "first")
        head = self.git("rev-parse", "HEAD").stdout.decode().strip()
        self.cfg = {
            "title": "A review", "page_title": "A Review", "repo": "owner/repo", "repo_dir": ".",
            "reviewed_sha": head, "report": "final-report.md", "coverage": {"skip": "a test workspace"},
            "howto": ["How to read the page."], "views": [], "forbidden": ["/Users/", "/home/"],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.ws), *args], check=True, capture_output=True)

    def write(self, text, **cfg):
        (self.ws / "final-report.md").write_text(text)
        (self.ws / "review.json").write_text(json.dumps({**self.cfg, **cfg}))

    def run_status(self):
        with redirect_stdout(io.StringIO()):
            status.main(str(self.ws / "review.json"))

    def build(self):
        out = io.StringIO()
        with redirect_stdout(out):
            build.main(str(self.ws / "review.json"))
        html = (self.ws / "review.html").read_text()
        data = re.search(r'<script id="docs" type="application/json">(.*?)</script>', html, re.S).group(1)
        return json.loads(data), out.getvalue()

    def test_the_axes_mode_builds_and_carries_axes_and_priorities(self):
        self.write(report(FINDING, finding(num="2.2", label="[Open Question]", reached="Unknown. Nobody knows.")))
        self.refused(self.build, "ratings block does not match", "status.py")
        self.run_status()
        docs, printed = self.build()
        self.assertIn("ratings: 1 Open Question, 1 High, 0 Medium, 0 Low, 0 Minimal; 0 sections without axes", printed)
        self.assertEqual(docs["findings"]["2.1"]["priority"], "High")
        self.assertEqual(docs["findings"]["2.2"]["label"], "oq")
        self.assertEqual([l["name"] for l in docs["labels"]], ["Open Question", "High", "Medium", "Low", "Minimal"])
        self.assertEqual(docs["axes"]["levels"], ["High", "Medium", "Low", "Minimal"])
        self.assertEqual(docs["firstKey"], "Evidence")
        self.assertIn("| High | 2.1 |", docs["report"])

    def test_the_report_needs_the_ratings_markers(self):
        self.write(report(FINDING).replace("<!-- ratings:begin -->\n<!-- ratings:end -->\n", ""))
        self.refused(self.build, "<!-- ratings:begin -->", "Section 1.3", "status.py")

    def test_a_changed_axis_makes_the_ratings_block_stale(self):
        self.write(report(FINDING))
        self.run_status()
        self.build()
        text = (self.ws / "final-report.md").read_text().replace("**Consequence:** Severe.", "**Consequence:** Friction.")
        (self.ws / "final-report.md").write_text(text)
        self.refused(self.build, "ratings block does not match")
        self.run_status()
        # Friction, Rare: Minimal; one level down for BETTER, and Minimal is the lowest level.
        self.assertEqual(self.build()[0]["findings"]["2.1"]["priority"], "Minimal")

    def test_a_review_can_name_its_own_rules(self):
        (self.ws / "rules.json").write_text(json.dumps(small_rules(
            [{"text": "Not new with this change: one level down.", "when": {"Change": ["SAME", "BETTER"]}, "shift": -1}],
            levels=["Blocks", "Soon", "Later"], top="Blocks")))
        self.write(report(FINDING), priority_rules="rules.json")
        self.run_status()
        docs, _ = self.build()
        # Severe, and Change BETTER: this review's rules lower it, which the skill's rules do not.
        self.assertEqual(docs["findings"]["2.1"]["priority"], "Soon")
        self.assertEqual([l["name"] for l in docs["labels"]], ["Open Question", "Blocks", "Soon", "Later"])
        self.assertEqual(docs["axes"]["adjustments"], ["Not new with this change: one level down."])
        self.assertIsNone(docs["axes"]["purpose"])

    def test_the_purpose_of_the_change_is_a_fact_of_the_config(self):
        self.write(report(FINDING), purpose="fix")
        self.run_status()
        self.assertEqual(self.build()[0]["axes"]["purpose"], "fix")
        self.write(report(FINDING), purpose="cleanup")
        self.refused(self.build, "purpose is 'cleanup'", "feature, fix, refactor")

    def test_the_keys_of_one_mode_are_refused_in_the_other(self):
        self.write(report(FINDING), first_key="Kind")
        self.refused(self.build, "first_key belongs to the label mode")
        self.write(report(FINDING), labels=[{"name": "Required", "cls": "rqd"}], priority_rules="rules.json")
        self.refused(self.build, "priority_rules belongs to the axes mode")

    LABELLED = ("# Review\n\n## 1. Scope\n\nOne paragraph.\n\n## 2. Findings\n\n### 2.1 [Blocks] A title.\n\n"
                "- **Kind:** Gap. **Status:** Confirmed.\n- **Problem:** It fails.\n- **Consequence:** not an axis here.\n")

    def test_the_label_mode_reads_labels_and_has_no_axes(self):
        self.write(self.LABELLED, labels=[{"name": "Blocks", "cls": "rqd"}, {"name": "Cleanup", "cls": "nit"}],
                   first_key="Kind", review_kind="Contract review", failing_status="Confirmed")
        docs, printed = self.build()
        self.assertNotIn("axes", docs)
        self.assertNotIn("findings", docs)
        self.assertNotIn("ratings", printed)
        self.assertEqual(docs["labels"], [{"name": "Blocks", "cls": "rqd"}, {"name": "Cleanup", "cls": "nit"}])
        self.assertEqual((docs["firstKey"], docs["glanceLabels"], docs["reviewKind"]),
                         ("Kind", ["rqd", "nit"], "Contract review"))

    def code_view(self):
        return [{"key": "tests", "tab": "Tests", "title": "Test code", "kind": "code", "intro": ["The tests."],
                 "files": [{"id": "guard", "nav": "Guard tests", "path": "test/my/app/guard_test.clj"}]}]

    def test_an_untracked_test_file_is_shown_without_staging(self):
        path = self.ws / "test" / "my" / "app" / "guard_test.clj"
        path.parent.mkdir(parents=True)
        path.write_text(TEST_FILE)
        self.write(report(finding(extra=["- **Test:** `my.app.guard-test/guard-holds-test`"])), views=self.code_view())
        self.run_status()
        docs, printed = self.build()
        self.assertIn("1 tests in 1 files", printed)
        self.assertEqual(docs["testNames"], [{"name": "guard-holds-test", "doc": "guard"}])
        item = docs["views"][0]["items"][0]
        self.assertTrue(item["isNew"])
        self.assertIn("(deftest guard-holds-test", item["blocks"][0]["code"])
        self.assertIn("new file mode", (self.ws / "review-tests.patch").read_text())
        # the build did not stage the file
        staged = subprocess.run(["git", "-C", str(self.ws), "diff", "--cached", "--name-only"], capture_output=True,
                                text=True).stdout
        self.assertEqual(staged, "")

    def test_a_test_file_marked_with_git_add_N_builds_as_an_untracked_one_does(self):
        path = self.ws / "test" / "my" / "app" / "guard_test.clj"
        path.parent.mkdir(parents=True)
        path.write_text(TEST_FILE)
        self.git("add", "-N", "test/my/app/guard_test.clj")
        self.write(report(finding(extra=["- **Test:** `my.app.guard-test/guard-holds-test`"])), views=self.code_view())
        self.run_status()
        docs, printed = self.build()
        self.assertIn("1 tests in 1 files", printed)
        self.assertEqual(docs["testNames"], [{"name": "guard-holds-test", "doc": "guard"}])
        item = docs["views"][0]["items"][0]
        self.assertTrue(item["isNew"])
        self.assertIn("(deftest guard-holds-test", item["blocks"][0]["code"])
        self.assertIn("new file mode", (self.ws / "review-tests.patch").read_text())

    def test_a_forbidden_string_that_only_the_finished_page_holds_is_refused(self):
        # No check of an input reads the test code: only the check of the finished page sees this path.
        path = self.ws / "test" / "my" / "app" / "guard_test.clj"
        path.parent.mkdir(parents=True)
        path.write_text(TEST_FILE)
        self.write(report(finding(extra=["- **Test:** `my.app.guard-test/guard-holds-test`"])), views=self.code_view())
        self.run_status()
        self.build()
        path.write_text(TEST_FILE + '\n;; fixture: "/home/someone/data.edn"\n')
        self.refused(self.build, "the built page contains '/home/'", "data.views[0].items[0]")

    def test_a_file_without_changes_is_still_refused(self):
        self.write(report(FINDING), views=[{**self.code_view()[0], "files": [{"id": "r", "nav": "R", "path": "README.md"}]}])
        self.run_status()
        self.refused(self.build, "no changes in README.md")

    def test_a_word_that_ends_in_test_is_a_test_name_only_in_a_test_bullet(self):
        path = self.ws / "test" / "my" / "app" / "guard_test.clj"
        path.parent.mkdir(parents=True)
        path.write_text(TEST_FILE)
        ok = finding(extra=["- **Problem:** The profile `smoke-test` and the job `nightly-load-test` are not tests.",
                            "- **Test:** `my.app.guard-test/guard-holds-test`"])
        self.write(report(ok), views=self.code_view())
        self.run_status()
        self.build()
        self.write(report(finding(extra=["- **Test:** `my.app.guard-test/no-such-test`"])), views=self.code_view())
        self.run_status()
        self.refused(self.build, "the report names test no-such-test")
        self.write(report(finding(extra=["- **Test:** `my.app.guard-test/no-such-test`"])), views=self.code_view(),
                   existing_tests=["no-such-test"])
        self.run_status()
        self.build()

    @unittest.skipUnless(shutil.which("node"), "the check of the page's scripts needs node")
    def test_the_scripts_of_the_page_parse_in_both_modes(self):
        self.write(report(FINDING))
        self.run_status()
        self.build()
        axes_page = (self.ws / "review.html").read_text()
        self.write(self.LABELLED, labels=[{"name": "Blocks", "cls": "rqd"}], first_key="Kind")
        self.build()
        for page in (axes_page, (self.ws / "review.html").read_text()):
            scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
            self.assertTrue(scripts)
            for i, code in enumerate(scripts):
                path = self.ws / f"script-{i}.js"
                path.write_text(code)
                r = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr[:600])

    FOLLOW_UP = HEAD.replace("One paragraph.\n", "One paragraph.\n\n<!-- status:begin -->\n<!-- status:end -->\n") + \
        FINDING + "- **At abc1234:** FIXED. The hold queue is read once.\n"

    TERMS = ("### 1.1 Terms\n\nThe terms have tooltips.\n\n| Term | Meaning |\n|---|---|\n"
             "| Hold | A member's place in the queue for a tool. |\n| Probe run | Evidence: this review's own meaning. |\n\n")

    def without_howto(self):
        return {k: v for k, v in self.cfg.items() if k != "howto"}

    def test_a_review_without_howto_gets_the_standard_paragraphs(self):
        self.write(report(FINDING))
        (self.ws / "review.json").write_text(json.dumps({**self.without_howto(), "pr": 77}))
        self.run_status()
        docs, _ = self.build()
        howto = " ".join(docs["howto"])
        self.assertIn("a code review of PR #77", howto)
        self.assertIn(f"<code>{self.cfg['reviewed_sha'][:8]}</code>", howto)
        self.assertIn("Each finding carries five axes.", howto)
        self.assertIn('<span class="label eye">Open Question</span>', howto)
        self.assertIn("This panel sits at the top of the Report tab.", howto)
        self.assertNotIn("grade", howto)
        self.assertNotIn("Merge order", howto)

    def test_a_follow_up_round_without_howto_gets_the_paragraph_on_grades(self):
        self.write(self.FOLLOW_UP)
        (self.ws / "review.json").write_text(json.dumps(self.without_howto()))
        self.run_status()
        howto = " ".join(self.build()[0]["howto"])
        self.assertIn("open, fixed, changed, refuted, unverifiable or dismissed", howto)

    def test_the_standard_paragraphs_of_a_review_of_several_prs(self):
        cfg = {**self.without_howto(), "prs": [{"pr": 41}, {"pr": 42}], "howto_view": "method"}
        # the build inserts the Merge order tab first; the page shows it first after the Report
        views = [{"key": "mergeorder", "tab": "Merge order"}, {"key": "method", "tab": "Methodology", "placement": "before-report"},
                 {"key": "reviews", "tab": "Reviews"}]
        howto = " ".join(build.standard_howto(cfg, views, {}, "Code review"))
        self.assertIn("a code review of PRs #41 and #42", howto)
        self.assertIn("The Merge order tab shows", howto)
        self.assertIn("This panel sits on the Methodology tab, which says how the review was done.", howto)
        self.assertIn("The other tabs are Report, Merge order and Reviews.", howto)

    def test_the_standard_paragraphs_say_what_each_known_tab_holds(self):
        cfg = {**self.without_howto(), "howto_view": "method"}
        views = [{"key": "method", "tab": "Methodology", "placement": "before-report"},
                 {"key": "reviews", "tab": "Reviews"}, {"key": "tests", "tab": "Tests", "kind": "code"},
                 {"key": "testreports", "tab": "Test reports"}, {"key": "checks", "tab": "Checks"},
                 {"key": "followup", "tab": "Follow-up"}, {"key": "proposals", "tab": "Proposals", "kind": "proposal"},
                 {"key": "coverage", "tab": "Coverage"}, {"key": "notes", "tab": "Notes"}]
        howto = " ".join(build.standard_howto(cfg, views, {}, "Code review"))
        self.assertIn("The other tabs are Report, Reviews, Tests, Test reports, Checks, Follow-up, Proposals, Coverage "
                      "and Notes.", howto)
        for tab in ("Report", "Reviews", "Tests", "Test reports", "Checks", "Follow-up", "Proposals", "Coverage"):
            self.assertRegex(howto, rf"(^|\. )The {tab} tab (holds|shows|lists) ", tab)
        # a tab that the build does not know is named, and not described
        self.assertNotIn("The Notes tab", howto)
        # on the Report tab, the Report tab is not described as another tab
        here = " ".join(build.standard_howto(self.without_howto(), views[1:3], {}, "Code review"))
        self.assertIn("This panel sits at the top of the Report tab.", here)
        self.assertNotIn("The Report tab holds", here)
        self.assertIn("The Reviews tab holds", here)

    def test_the_grade_paragraph_names_the_commit_of_the_grades(self):
        grades = {"2.1": "FIXED"}
        one = " ".join(build.standard_howto(self.without_howto(), [], grades, "Code review"))
        self.assertIn(f"its grade at <code>{self.cfg['reviewed_sha'][:8]}</code>", one)
        cfg = {**self.without_howto(), "prs": [{"pr": 41}, {"pr": 42}]}
        several = " ".join(build.standard_howto(cfg, [], grades, "Code review"))
        self.assertNotIn(f"grade at <code>{self.cfg['reviewed_sha'][:8]}</code>", several)
        self.assertIn("Each PR is regraded at its own head", several)

    def test_a_review_keeps_its_own_howto(self):
        self.write(report(FINDING))
        self.run_status()
        self.assertEqual(self.build()[0]["howto"], ["How to read the page."])

    def test_the_label_mode_has_no_standard_howto(self):
        self.write(self.LABELLED, labels=[{"name": "Blocks", "cls": "rqd"}], first_key="Kind")
        (self.ws / "review.json").write_text(json.dumps({**self.without_howto(), "labels": [{"name": "Blocks", "cls": "rqd"}],
                                                         "first_key": "Kind"}))
        self.refused(self.build, "howto", "label mode")

    def test_the_terms_table_gets_the_standard_rows_and_keeps_its_own(self):
        self.write(report(FINDING).replace("### 1.3 Ratings", self.TERMS + "### 1.3 Ratings"))
        self.run_status()
        text = self.build()[0]["report"]
        table = re.search(r"^\| Term \| Meaning \|\n(?:^\|.*\n)+", text, re.M).group(0)
        rows = [r.split(" | ")[0][2:] for r in table.splitlines()[2:]]
        self.assertEqual(rows, ["Hold", "Probe run", "Test fails", "Gap test", "Code reading", "Settled", "Disproven",
                                "NEW", "WORSE", "SAME", "BETTER"])
        self.assertIn("| Probe run | Evidence: this review's own meaning. |", table)
        self.assertIn("| NEW | Change: the thing at fault did not exist at the base commit", table)
        self.assertNotIn("OPEN", table)
        # the report file itself is unchanged
        self.assertNotIn("| Test fails |", (self.ws / "final-report.md").read_text())

    def test_a_follow_up_round_adds_the_rows_of_the_grades(self):
        self.write(self.FOLLOW_UP.replace("### 1.3 Ratings", self.TERMS + "### 1.3 Ratings"))
        self.run_status()
        text = self.build()[0]["report"]
        for word in ("Reviewed commit, new head", "OPEN", "FIXED", "CHANGED", "REFUTED", "UNVERIFIABLE", "DISMISSED"):
            self.assertIn(f"\n| {word} | ", text)

    def test_a_report_without_a_terms_table_gets_none(self):
        self.write(report(FINDING))
        self.run_status()
        self.assertNotIn("| Test fails |", self.build()[0]["report"])

    def test_a_follow_up_round_in_the_axes_mode(self):
        self.write(self.FOLLOW_UP)
        self.refused(self.build, "ratings block does not match")
        self.run_status()
        docs, _ = self.build()
        self.assertEqual(docs["grades"], {"2.1": {"grade": "FIXED", "grade_sha": "abc1234"}})
        self.assertIn("| | High | All |\n|---|---|---|\n| FIXED | 1 | 1 |", docs["report"])
        # a grade changed by hand makes the status block stale
        text = (self.ws / "final-report.md").read_text().replace("**At abc1234:** FIXED", "**At abc1234:** OPEN")
        (self.ws / "final-report.md").write_text(text)
        self.refused(self.build, "status block is stale")

    def test_a_disproven_finding_carries_no_grade_in_the_axes_mode(self):
        self.write(self.FOLLOW_UP + "\n### 2.2 A suspected leak.\n\n- **Evidence:** Disproven.\n"
                                    "- **At abc1234:** OPEN. Still there.\n")
        self.refused(self.build, "Section(s) 2.2", "disproven finding has nothing to regrade")


if __name__ == "__main__":
    unittest.main()
