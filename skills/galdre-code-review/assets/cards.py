#!/usr/bin/env python3
"""Checks of the finding cards of a final report, which `build.py` runs: that each card's citations exist at the commit
the card describes, that a card about text quotes each text location it cites, and that a card in a review of several
PRs whose cited lines are all master's says where a reviewer can comment.

The forms it reads:

    - **Where:**
      - Text (master, unchanged): `src/a.clj:12-14`
      - Cause (#15): `src/b.clj:30-38`
    - **Current text:**
      - `src/a.clj:12-14`:

        ```clojure
        "The docstring."
        ```
    - **Where to comment:** [#15, `src/b.clj:30`](https://github.com/o/r/pull/15/files#diff-...R30)
    - **Earlier, at abc1234:** the card as the round that examined abc1234 wrote it.
      - **Where:** ...

A Where bullet with one entry may hold it on its own line: ``- **Where:** `src/a.clj:12-14` ``. Plain Where entries
(a citation with no `Text` or `Cause` kind) stay valid; only the typed ones are counted."""
import re
import subprocess

FINDING_HEAD_RE = re.compile(r"^#{2,3}\s+(\d{1,2}\.\d{1,2})\s.*$", re.M)
HEAD_RE = re.compile(r"^#{2,3}\s+\d{1,2}(?:\.\d{1,2})?\.?\s.*$", re.M)
TOP_BULLET_RE = re.compile(r"^- \*\*([^*]+?):\*\*", re.M)
EARLIER_RE = re.compile(r"^- \*\*Earlier, at ([0-9a-f]{7,40}):\*\*", re.M)
WHERE_KEY_RE = re.compile(r"^\s*- \*\*Where:\*\*\s*")
ENTRY_RE = re.compile(r"^\s+- (Text|Cause) \(([^)]*)\):\s*(.+)$")
CITE_RE = re.compile(r"`((?:[\w.\-]+/)+[\w.\-]+\.[A-Za-z0-9]{1,5})(?::\d+(?:-\d+)?)?`")
LOC_LINE_RE = re.compile(r"^\s+- `([^`]+)`:?\s*$")
# Grades whose card keeps the body that described the problem when it was found; the code it cites may be gone.
KEEPS_BODY = ("FIXED", "DISMISSED", "REFUTED")


def finding_bodies(report):
    """{number: body} for each `### N.M` heading, from the line after it to the next heading."""
    heads = list(HEAD_RE.finditer(report))
    out = {}
    for i, h in enumerate(heads):
        m = FINDING_HEAD_RE.match(h.group(0))
        if m:
            out[m.group(1)] = report[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(report)]
    return out


def strip_fences(text):
    """`text` with fenced code blocks blanked out to spaces, so a quoted bullet inside one is not read as a bullet. The
    length and the line breaks stay, so offsets into the result are offsets into `text`."""
    return re.sub(r"^[ \t]*```.*?^[ \t]*```[^\n]*$", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text,
                  flags=re.S | re.M)


def split_earlier(body):
    """(the card's current part, [(sha, the earlier block)]). An earlier block runs from its bullet to the next
    top-level bullet that is not inside it, which is the next `- **Earlier, at` or the end of the card."""
    marks = list(EARLIER_RE.finditer(body))
    if not marks:
        return body, []
    current = body[:marks[0].start()]
    blocks = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        blocks.append((m.group(1), body[m.start():end]))
    return current, blocks


def bullet(part, name, nested=False):
    """The text of the bullet `**name:**` of `part`, up to the next bullet at its level, or ''. `nested` reads the
    bullets of an earlier block, which are indented by two spaces."""
    ind = "  " if nested else ""
    clean = strip_fences(part)
    m = re.search(rf"^{ind}- \*\*{re.escape(name)}:\*\*", clean, re.M)
    if not m:
        return ""
    nxt = re.compile(rf"^{ind}- \*\*[^*]+?:\*\*", re.M).search(clean, m.end())
    return part[m.start():nxt.start() if nxt else len(part)]


def where_entries(where):
    """[(kind or None, label or None, [paths])] for each entry of a Where bullet: the entry on the bullet's own line,
    if it has one, and each entry on the lines under it."""
    out = []
    lines = strip_fences(where).splitlines()
    if lines:
        # the bullet's own line, read as the entries under it are
        lines[0] = WHERE_KEY_RE.sub("  - ", lines[0], count=1)
    for line in lines:
        if not line.strip():
            continue
        m = ENTRY_RE.match(line)
        paths = CITE_RE.findall(line)
        if m:
            out.append((m.group(1), m.group(2).strip(), paths))
        elif paths:
            out.append((None, None, paths))
    return out


def quote_locations(current_text):
    """[(location, has a fenced block after it)] for each location sub-bullet of a Current text bullet."""
    lines, out = current_text.splitlines(), []
    for i, line in enumerate(lines):
        m = LOC_LINE_RE.match(line)
        if m:
            following = []
            for later in lines[i + 1:]:
                if LOC_LINE_RE.match(later):
                    break
                following.append(later)
            out.append((m.group(1), any(l.strip().startswith("```") for l in following)))
    return out


def fenced_count(text):
    return sum(1 for l in text.splitlines() if l.strip().startswith("```")) // 2


def resolve(path, aliases):
    for short, full in (aliases or {}).items():
        if path.startswith(short):
            return full + path[len(short):]
    return path


def exists_at(repo, sha, path, cache):
    key = (sha, path)
    if key not in cache:
        r = subprocess.run(["git", "-C", str(repo), "cat-file", "-e", f"{sha}:{path}"], capture_output=True)
        cache[key] = r.returncode == 0
    return cache[key]


def check(report, repo, reviewed_sha, aliases=None, grades=None, stack=False):
    """The problems of the report's cards, as strings; empty when every card passes.

    - Every path in a card's Where must exist at the commit its part describes: the current part at `reviewed_sha`, an
      earlier block at its own sha. The current part of a FIXED, DISMISSED or REFUTED card, and of a disproven
      finding, is not checked: it keeps the body that described the claim when it was tested, and the code may be
      gone.
    - A card whose Where has `Text` entries quotes each of them under Current text, in the same order, each after a
      sub-bullet naming its location.
    - In a review of several PRs (`stack`), a card whose typed Where entries are all `master` has a Where to comment
      bullet with a link."""
    grades, problems, cache = grades or {}, [], {}
    for num, body in finding_bodies(report).items():
        current, earlier = split_earlier(body)
        grade = (grades.get(num) or {}).get("grade")
        # a disproven finding is not regraded: its body describes the commit where the claim was tested
        # (`**Status:** Disproven` in the label mode, `**Evidence:** Disproven` in the axes mode)
        keeps = grade in KEEPS_BODY or re.search(r"\*\*(?:Status|Evidence):\*\* Disproven\b", current)
        parts = [] if keeps else [(reviewed_sha, current, False)]
        parts += [(sha, block, True) for sha, block in earlier]
        for sha, part, nested in parts:
            for _, _, paths in where_entries(bullet(part, "Where", nested)):
                for p in paths:
                    full = resolve(p, aliases)
                    if not exists_at(repo, sha, full, cache):
                        problems.append(f"Section {num}: Where cites {p}, which does not exist at {sha[:11]}"
                                        + ("" if nested else "; a follow-up round rewrites an open card's Where for "
                                           "the new head, and moves the old one into an `- **Earlier, at <sha>:**` block"))
        entries = where_entries(bullet(current, "Where"))
        texts = [e for e in entries if e[0] == "Text"]
        if texts:
            ct = bullet(current, "Current text") or bullet(current, "Current code")
            locs = quote_locations(ct)
            want = [e[2][0] if e[2] else "?" for e in texts]
            got = [re.sub(r":\d+(?:-\d+)?$", "", l) for l, _ in locs]
            if got != want or not all(q for _, q in locs) or fenced_count(ct) != len(texts):
                problems.append(f"Section {num}: Where has {len(texts)} Text entries ({', '.join(want)}); Current "
                                f"text must quote each, in that order, each under a sub-bullet naming its location "
                                f"(found {', '.join(got) or 'none'}, {fenced_count(ct)} quotations)")
        typed = [e for e in entries if e[0]]
        if stack and typed and all(not re.search(r"#\d+", e[1] or "") for e in typed):
            wtc = bullet(current, "Where to comment")
            if not re.search(r"\]\(https?://", wtc):
                problems.append(f"Section {num}: every cited line is master's, so no PR's diff shows it; add "
                                f"`- **Where to comment:**` with a link from `pr_attribution.py link`")
    return problems
