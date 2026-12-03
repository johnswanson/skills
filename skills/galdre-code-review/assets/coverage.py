#!/usr/bin/env python3
"""Coverage ledger: every item of every source report must have a place in the final report.

A source report is a reviewer or check report that the final report draws on (`reviews/NN-*.md`). An item is one of:

- a finding: a `### <n>. ...` heading;
- a table row: a body row of any Markdown table, except tables under a Terms or Glossary heading;
- a list entry: a top-level bullet or numbered entry under a heading that names checks, ruled-out leads, or other
  perspectives ("Checked and clean", "Leads checked and ruled out", "Outside my perspective", ...).

Each item has an id made from its report number and a hash of its text, so ids survive reordering. The ledger
(`coverage.json` in the workspace) gives each item a disposition: `to`, the final-report sections that carry it
(`"2.1"`, or `"8"` for a whole section), or `omit`, the reason it is left out. `check` fails until every item has one,
every `to` names a section that exists, every finding's target cites `report NN` in its text, and every
`report NN (finding M)` that the final report cites is a real finding.

Every item also says how its claim is known (the run-the-code rule of SKILL.md), in one of two forms:

- `run: <evidence file>, ...`: each file exists in the report's evidence folder (`reviews/evidence/<NN>/` by default);
- `read: <why no run is possible>`: a reason that is more than a word for reading ("traced", "by inspection").

A finding carries it as a `**How known:**` line in its body, a table as a `How known` column, and a list entry as
`How known:` in its text. `check` fails on an item with no How known, a run whose file is missing, or a read with no
reason.

Usage:
  coverage.py init  <workspace>/review.json   add new items to the ledger, list stale ones
  coverage.py check <workspace>/review.json   exit 1 and list every problem
  coverage.py todo  <workspace>/review.json   list the items that have no disposition yet
  coverage.py form  <report> [--evidence DIR] check the form of one reviewer report alone; exit 1 and say, for each
                                              fault, its line, what is wrong and how to write it

`form` needs no config, final report or ledger. Its evidence folder is `evidence/<NN>/` beside the report, unless
`--evidence` names another. Besides the How known, it checks that an entry or a row under a heading of things clean,
verified, correct or ruled out, known by a run, names the input that would have shown it false
(`; input that would have shown it false: <input>`). It cannot tell whether a finding or another row says that
something holds, so it asks no input of them.

The config key `coverage` holds `{"reports": ["reviews/*.md"], "ledger": "coverage.json"}` (globs relative to the
config), and optionally `"evidence": "reviews/evidence/{report}"` (the evidence folder of report `{report}`) and
`"how_known": {"skip": "<reason>"}` for reports written before the How known rule. build.py runs `check` and fails on
any problem. `{"skip": "<reason>"}` turns the whole check off for a page that has no source reports; the reason is
printed on every build.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

LIST_HEADINGS = re.compile(r"check|clean|ruled out|outside|verified|not run|not checked", re.I)
GLOSSARY_HEADINGS = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(terms|glossary)\b", re.I)
FINDING = re.compile(r"^###\s+(\d+)\.\s+(.*)$")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
BULLET = re.compile(r"^(?:[-*]|\d+\.)\s+(.*)$")
TABLE_SEP = re.compile(r"^\|?\s*:?-{3,}")
HOW = re.compile(r"how known:?\**\s*:?\s*(.*)$", re.I)
HOW_FORM = re.compile(r"^\W*(run|read)\s*:\s*(.*)$", re.I | re.S)
EVIDENCE_NAME = re.compile(r"[\w.\-]+\.[A-Za-z0-9]+")
NOT_A_REASON = {"traced", "trace", "tracing", "end", "to", "read", "reading", "by", "code", "the", "in", "inspection",
                "inspected", "reviewed", "obvious", "it", "was", "and", "i", "we", "through"}


def norm(text):
    return re.sub(r"\s+", " ", text).strip()


def item_id(report, kind, text):
    return f"{report}-{kind[0]}-{hashlib.sha1(norm(text).encode()).hexdigest()[:8]}"


def report_number(path):
    m = re.match(r"(\d+)", path.name)
    return m.group(1) if m else path.stem


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def split_row(line):
    """The cells of a table row, as Markdown reads them: a pipe after an odd number of backslashes belongs to its
    cell, and only the first and the last pipe of the row are borders."""
    out, cur, backslashes = [], [], 0
    for ch in line.strip():
        if ch == "|" and backslashes % 2 == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        backslashes = backslashes + 1 if ch == "\\" else 0
    out.append("".join(cur).strip())
    if line.strip().startswith("|"):
        out = out[1:]
    if len(out) > 1 and out[-1] == "":
        out = out[:-1]
    return out


CONTINUES_NOT = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|#|\||\*\*|```|~~~|<!--|>)")
LABEL = re.compile(r"^\s*[A-Z][\w ,'()/-]{0,60}:(\s|$)")


def continuation(lines, i):
    """The lines after line `i` that continue its text: not blank, and not the start of a block, a bullet or a
    labelled field."""
    out = []
    for line in lines[i + 1:]:
        if not line.strip() or CONTINUES_NOT.match(line) or LABEL.match(line):
            break
        out.append(line.strip())
    return out


def extract(path):
    """The items of one report, in order: dicts with id, report, kind, where, text, line (the item's first line,
    counted from 0), `how`, the text of its How known (None when it has none), and `how_alt`, further readings of the
    How known: with the lines that continue it, or from the cells as Markdown splits them."""
    report = report_number(path)
    lines = path.read_text().splitlines()
    items, heading, in_fence, table, row_no, list_no = [], "", False, 0, 0, 0
    finding, finding_item, how_col, how_col_md, entry = None, None, None, None, None

    def add(kind, where, text, line, how=None):
        item = {"id": item_id(report, kind, text), "report": report, "kind": kind, "where": where,
                "text": norm(text)[:240], "line": line, "how": how, "how_alt": [], "heading": heading, "body": [text],
                "how_line": line if how is not None else None}
        items.append(item)
        return item

    def continued(how, i):
        more = continuation(lines, i)
        return [" ".join([how] + more)] if more else []

    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        h = HEADING.match(line)
        if h:
            heading, list_no, entry = h.group(2).strip(), 0, None
            f = FINDING.match(line)
            if f and len(h.group(1)) == 3:
                finding = f.group(1)
                finding_item = add("finding", f"finding {finding}", f.group(2), i)
            elif len(h.group(1)) <= 3:
                finding, finding_item = (None, None) if len(h.group(1)) <= 2 else (finding, None)
            continue
        if finding_item is not None and finding_item["how"] is None:
            m = HOW.search(line) if "how known" in line.lower() else None
            if m and not line.startswith("|"):
                finding_item["how"] = m.group(1).strip()
                finding_item["how_alt"] = continued(finding_item["how"], i)
                finding_item["how_line"] = i
        if line.startswith("|"):
            entry = None
            prev = lines[i - 1] if i else ""
            if TABLE_SEP.match(line.strip()):
                table += 1
                row_no = 0
                header = [c.lower() for c in cells(prev)]
                how_col = next((k for k, c in enumerate(header) if c.strip("* ") == "how known"), None)
                header_md = [c.lower() for c in split_row(prev)]
                how_col_md = next((k for k, c in enumerate(header_md) if c.strip("* ") == "how known"), None)
            elif TABLE_SEP.match(prev.strip()) or (prev.startswith("|") and row_no):
                if GLOSSARY_HEADINGS.search(heading):
                    continue
                row_no += 1
                row = cells(line)
                how = (row[how_col] if how_col is not None and how_col < len(row) else None)
                item = add("row", f"table {table} ({heading}), row {row_no}", line, i, how if how else None)
                row_md = split_row(line)
                alt = row_md[how_col_md] if how_col_md is not None and how_col_md < len(row_md) else ""
                if not alt and how_col_md is not None and row_md and HOW_FORM.match(row_md[-1].strip("` ")):
                    alt = row_md[-1]
                item["how_alt"] = [alt] if alt and alt != item["how"] else []
                item["how_line"] = i if item["how"] or item["how_alt"] else None
                item["how_column"] = how_col is not None or how_col_md is not None
            continue
        b = BULLET.match(line)
        if b and LIST_HEADINGS.search(heading) and not finding:
            list_no += 1
            m = HOW.search(b.group(1))
            entry = add("entry", f"{heading}, entry {list_no}", b.group(1), i, m.group(1).strip() if m else None)
            if m:
                entry["how_alt"] = continued(entry["how"], i)
        elif entry is not None and line.startswith((" ", "\t")) and line.strip():
            entry["body"].append(line)
            m = HOW.search(line)
            if m and entry["how"] is None:
                entry["how"] = m.group(1).strip()
                entry["how_alt"] = continued(entry["how"], i)
                entry["how_line"] = i
        elif line.strip() and not line.startswith((" ", "\t")):
            entry = None if not b else entry
    return items


def evidence_dir(base, cov, report):
    return base / cov.get("evidence", "reviews/evidence/{report}").format(report=report)


def how_problem(base, cov, item):
    """Why the How known of `item` does not pass, or None."""
    folder = evidence_dir(base, cov, item["report"])
    fault = how_fault(item, folder)
    return describe(fault, folder) if fault else None


def how_fault(item, folder):
    """The fault of the How known of `item` as (kind, detail), or None; `describe` gives its text. The item passes
    when the strict reading of the How known's own line passes, or when the ordinary reading of that line or of a
    further reading passes; otherwise the fullest reading gives the fault."""
    present = {p.name for p in folder.rglob("*") if p.is_file()} if folder.is_dir() else set()
    if reading_fault(item.get("how"), present, strict=True) is None:
        return None
    for how in [item.get("how")] + list(item.get("how_alt") or []):
        fault = reading_fault(how, present, strict=False)
        if fault is None:
            return None
    return fault


def describe(fault, folder):
    """The text of a fault of `how_fault`, as the coverage check prints it."""
    kind, detail = fault
    if kind == "none":
        return "no How known (run: <evidence file> or read: <why no run is possible>)"
    if kind == "form":
        return f"How known is neither run: nor read: ({detail})"
    if kind == "no-names":
        return "How known says run: but names no evidence file"
    if kind == "missing":
        return f"How known names evidence that is not in {folder.name}/: {', '.join(detail)}"
    return f"How known says read: without a reason a run is impossible ({detail})"


INPUT_LABEL = re.compile(r"input that would (?:have )?show(?:n)? (?:it|the claim|them) false", re.I)
NUMBER = re.compile(r"^[-+]?[\d.]+$")


def evidence_names(rest, present):
    """The evidence files that the text of a run names, and those of them that are missing. The text ends at the label
    of the input that would show the claim false. A name that is part of a path (`src/core.clj`) is a repository file,
    not an evidence file, unless a file of that name is in the evidence folder. A number (`-0.5`) is not a file."""
    rest = INPUT_LABEL.split(rest)[0]
    names, missing = [], []
    for m in EVIDENCE_NAME.finditer(rest):
        name = m.group(0)
        if NUMBER.match(name):
            continue
        in_path = rest[m.start() - 1:m.start()] == "/" or rest[m.end():m.end() + 1] == "/"
        if in_path and name not in present:
            continue
        names.append(name)
        if name not in present:
            missing.append(name)
    return names, missing


def reading_fault(how, present, strict):
    """Why one reading of a How known does not pass, as (kind, detail), or None. `strict` takes every name in the
    text for an evidence file; otherwise `evidence_names` leaves out repository paths, numbers and the text after the
    input's label."""
    how = (how or "").strip().strip("`")
    if not how:
        return "none", None
    m = HOW_FORM.match(how)
    if not m:
        return "form", how[:60]
    form, rest = m.group(1).lower(), m.group(2).strip()
    if form == "run":
        if strict:
            names = EVIDENCE_NAME.findall(rest)
            missing = [n for n in names if n not in present]
        else:
            names, missing = evidence_names(rest, present)
        if not names:
            return "no-names", None
        if missing:
            return "missing", missing
        return None
    words = set(re.findall(r"[a-z]+", rest.lower()))
    if not words - NOT_A_REASON:
        return "no-reason", rest[:60] or "empty"
    return None


def sources(base, cov):
    paths = []
    for pattern in cov.get("reports", []):
        paths += sorted(p for p in base.glob(pattern) if p.is_file())
    if not paths:
        raise SystemExit(f"coverage: no report matches {cov.get('reports')}")
    return paths


def load(config_path):
    cfg_path = Path(config_path).resolve()
    base = cfg_path.parent
    cfg = json.loads(cfg_path.read_text())
    cov = cfg.get("coverage")
    if cov is None:
        raise SystemExit('coverage: the config has no "coverage" key; add {"reports": [...], "ledger": '
                         '"coverage.json"}, or {"skip": "<reason>"} for a page with no source reports')
    return base, cfg, cov


def ledger_path(base, cov):
    return base / cov.get("ledger", "coverage.json")


def read_ledger(path):
    return json.loads(path.read_text()) if path.exists() else {"items": []}


def init(config_path):
    base, cfg, cov = load(config_path)
    if "skip" in cov:
        print(f"coverage: skipped ({cov['skip']})")
        return 0
    path = ledger_path(base, cov)
    ledger = read_ledger(path)
    by_id = {e["id"]: e for e in ledger["items"]}
    current = [it for p in sources(base, cov) for it in extract(p)]
    added = 0
    out = []
    for it in current:
        e = by_id.pop(it["id"], None)
        if e is None:
            e = {**{k: it[k] for k in ("id", "report", "kind", "where", "text")}, "to": [], "omit": None}
            added += 1
        else:
            e.update({k: it[k] for k in ("report", "kind", "where", "text")})
        out.append(e)
    stale = list(by_id.values())
    for e in stale:
        e["stale"] = True
    ledger["items"] = out + stale
    path.write_text(json.dumps(ledger, indent=1, ensure_ascii=False) + "\n")
    print(f"coverage: {len(current)} items, {added} new, {len(stale)} stale (marked; remove them by hand once "
          f"their disposition moved to the new item)")
    return 0


def sections(report_text):
    """{section number: its text}, for `## N.` and `### N.M` headings."""
    out, cur, buf = {}, None, []
    for line in report_text.splitlines():
        m = re.match(r"^#{2,3}\s+(\d+(?:\.\d+)?)\.?\s", line)
        if m:
            if cur:
                out[cur] = "\n".join(buf)
            cur, buf = m.group(1), []
        buf.append(line)
    if cur:
        out[cur] = "\n".join(buf)
    # a `## N.` section includes its subsections
    for k in list(out):
        if "." not in k:
            out[k] = "\n".join(v for s, v in out.items() if s == k or s.startswith(k + "."))
    return out


def problems(config_path):
    base, cfg, cov = load(config_path)
    if "skip" in cov:
        return [], f"skipped ({cov['skip']})"
    ledger = read_ledger(ledger_path(base, cov))
    by_id = {e["id"]: e for e in ledger["items"]}
    current = [it for p in sources(base, cov) for it in extract(p)]
    secs = sections((base / cfg["report"]).read_text())
    found = []
    how_skip = (cov.get("how_known") or {}).get("skip") if isinstance(cov.get("how_known"), dict) else None
    for it in current:
        e = by_id.get(it["id"])
        label = f"report {it['report']}, {it['where']}: {it['text'][:90]}"
        if not how_skip:
            p = how_problem(base, cov, it)
            if p:
                found.append(f"{p}: {label}")
        if e is None:
            found.append(f"not in the ledger (run init): {label}")
            continue
        to, omit = e.get("to") or [], (e.get("omit") or "").strip()
        if not to and not omit:
            found.append(f"no disposition: {label}")
        if to and omit:
            found.append(f"both to and omit: {label}")
        for s in to:
            if s not in secs:
                found.append(f"section {s} is not in the final report: {label}")
            elif it["kind"] == "finding" and not re.search(rf"report {it['report']}\b", secs[s]):
                found.append(f"section {s} carries this finding but does not cite report {it['report']}: {label}")
    for e in ledger["items"]:
        if e.get("stale"):
            found.append(f"stale ledger entry (its text changed or it was removed): {e['id']} {e['text'][:90]}")
    findings = {(it["report"], it["where"].split()[-1]) for it in current if it["kind"] == "finding"}
    report_text = (base / cfg["report"]).read_text()
    for m in re.finditer(r"report (\d+) \((?:finding|findings) ([\d, and]+)\)", report_text):
        for n in re.findall(r"\d+", m.group(2)):
            if (m.group(1), n) not in findings:
                found.append(f"the final report cites report {m.group(1)} finding {n}, which does not exist")
    return found, f"{len(current)} items"


def cell(text):
    return text.replace("|", "\\|")


def documents(config_path):
    """The Coverage tab's documents: the items left out, with their reasons, and the items placed, with their
    sections. Empty when the check is skipped."""
    base, cfg, cov = load(config_path)
    if "skip" in cov:
        return []
    items = [e for e in read_ledger(ledger_path(base, cov))["items"] if not e.get("stale")]
    omitted = [e for e in items if (e.get("omit") or "").strip()]
    placed = [e for e in items if e.get("to")]

    def table(rows, last_header, last):
        out = [f"| Report | Item | Text | {last_header} |", "|---|---|---|---|"]
        for e in sorted(rows, key=lambda e: e["report"]):
            out.append(f"| {e['report']} | {cell(e['where'])} | {cell(e['text'])} | {cell(last(e))} |")
        return "\n".join(out)

    left_md = ("# Items left out of the report\n\n"
               f"{len(omitted)} of {len(items)} items of the reviewer reports are not in the final report. Each has the "
               "reason it was left out.\n\n" + table(omitted, "Reason", lambda e: e["omit"]))
    placed_md = ("# Items placed in the report\n\n"
                 f"{len(placed)} of {len(items)} items of the reviewer reports are carried by the sections named.\n\n"
                 + table(placed, "Sections", lambda e: ", ".join(f"Section {s}" for s in e["to"])))
    return [
        {"id": "left-out", "nav": "Left out", "md": left_md,
         "summary": f"{len(omitted)} items of the reviewer reports are not in the final report. Each has a reason."},
        {"id": "placed", "nav": "Placed", "md": placed_md,
         "summary": f"{len(placed)} items of the reviewer reports, with the report sections that carry them."},
    ]


def check(config_path):
    found, note = problems(config_path)
    if found:
        print(f"coverage: {len(found)} problems ({note})")
        for f in found:
            print(f"  - {f}")
        return 1
    print(f"coverage: complete ({note})")
    return 0


HOLDS_HEADINGS = re.compile(r"clean|ruled out|verified|correct|holds", re.I)


def needs_input(item):
    """Whether `item` says, by the heading it stands under, that something holds, is clean or is ruled out, and is
    known by a run. A finding, and a row or an entry under another heading, may say so too; this cannot tell."""
    heading = item.get("heading") or ""
    if item["kind"] == "finding" or not HOLDS_HEADINGS.search(heading) or re.match(r"\s*not\b", heading, re.I):
        return False
    how = next((h for h in [item.get("how")] + list(item.get("how_alt") or []) if h), "")
    m = HOW_FORM.match(how.strip().strip("`"))
    return bool(m) and m.group(1).lower() == "run"


def names_input(item):
    """Whether the input that would have shown the claim false is labelled anywhere in `item`: in its How known, as
    the hand-written form puts it, or elsewhere in its row or entry."""
    texts = [item.get("how")] + list(item.get("how_alt") or []) + [norm(" ".join(item.get("body") or []))]
    return any(INPUT_LABEL.search(t) for t in texts if t)


RUN_OR_READ = "`run: <evidence files>`, or `read: <why no run is possible>` when no run is possible"
INPUT_FORM = "; input that would have shown it false: <input>"


def form_advice(item, fault, folder):
    """(what is wrong, how to write it) for a fault of `item`, in words that need no knowledge of this script."""
    kind, detail = fault
    if kind == "none" and item["kind"] == "finding":
        return ("this finding has no How known.",
                "below the heading, add the line `**How known:** run: <evidence files>`, or "
                "`**How known:** read: <why no run is possible>` when no run is possible.")
    if kind == "none" and item["kind"] == "row" and not item.get("how_column"):
        return ("the table of this row has no How known column.",
                f"add a How known column to the table's header, and put {RUN_OR_READ} in that column of each row.")
    if kind == "none" and item["kind"] == "row":
        return ("this row has no How known.", f"put {RUN_OR_READ} in the row's How known column.")
    if kind == "none":
        return ("this entry has no How known.",
                "below the entry's text, add the indented line `  How known: run: <evidence files>`, or "
                "`  How known: read: <why no run is possible>` when no run is possible.")
    if kind == "form":
        return (f"the How known begins with neither `run:` nor `read:` (\"{detail}\").",
                "begin it with `run:` and the names of the evidence files, or with `read:` and the reason that no "
                "run is possible.")
    if kind == "no-names":
        return ("the How known says `run:` but names no evidence file.",
                f"after `run:`, name the files in {folder} that hold the probe and its output: bare names in "
                "backticks, with commas between them.")
    if kind == "missing":
        names = ", ".join(f"`{n}`" for n in detail)
        verb = "is" if len(detail) == 1 else "are"
        return (f"the How known names {names}, which {verb} not in {folder}.",
                f"if a name is an evidence file, save the file in {folder} under that name. If it is the input that "
                f"would have shown the claim false, move it to the end of the How known, after "
                f"`; input that would have shown it false:`. If it is a file of the repository, give its path from "
                f"the repository's root (for example `<directory>/{detail[0]}`). Keep what the item says; change "
                "only its form.")
    if kind == "no-reason":
        return (f"the How known says `read:` but gives no reason why a run is impossible (\"{detail}\").",
                "run the code, and write `run:` with the evidence files. If no run is possible, write `read:` and "
                "why no run is possible, for example that the claim is about the wording of a comment. \"Traced\" "
                "or \"by inspection\" is not a reason.")
    return ("this item says that something holds, is clean or is ruled out, and is known by a run, but it names no "
            "input that would have shown it false.",
            f"end the How known with `{INPUT_FORM}`. If the How known already describes such an input, put the "
            "label before it and keep its words.")


def form_check(report_path, evidence=None):
    """Check the form of one reviewer report alone, print each fault with its line, what is wrong and how to write
    it, and return 1; return 0 when the report passes."""
    path = Path(report_path)
    if not path.is_file():
        raise SystemExit(f"coverage: no report at {path}")
    folder = Path(evidence) if evidence else path.parent / "evidence" / report_number(path)
    items = extract(path)
    faults = []
    for it in items:
        fault = how_fault(it, folder)
        if fault is None and needs_input(it) and not names_input(it):
            fault = ("no-input", None)
        if fault:
            faults.append((it, fault))
    if not faults:
        print(f"form: {path} passes ({len(items)} items)")
        return 0
    print(f"form: {len(faults)} faults in {path} ({len(items)} items). Correct each item below in the report, then "
          "run this check again.")
    for it, fault in faults:
        line = it["how_line"] if it.get("how_line") is not None else it["line"]
        wrong, write = form_advice(it, fault, folder)
        print(f"\n{path}:{line + 1}: {it['where']}: {it['text'][:80]}")
        print(f"  Wrong: {wrong}")
        print(f"  Write: {write}")
    return 1


def todo(config_path):
    found, _ = problems(config_path)
    for f in found:
        print(f)
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["form"]:
        args = sys.argv[2:]
        if len(args) == 1:
            sys.exit(form_check(args[0]))
        if len(args) == 3 and args[1] == "--evidence":
            sys.exit(form_check(args[0], args[2]))
        raise SystemExit("usage: coverage.py form <report> [--evidence DIR]")
    if len(sys.argv) != 3 or sys.argv[1] not in ("init", "check", "todo"):
        raise SystemExit("usage: coverage.py init|check|todo <workspace>/review.json, or coverage.py form <report>")
    sys.exit({"init": init, "check": check, "todo": todo}[sys.argv[1]](sys.argv[2]))
