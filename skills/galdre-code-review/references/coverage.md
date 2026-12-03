# Coverage ledger

The final report must place every item of every reviewer report. A reviewer finding can bundle several claims, so the
ledger lists each claim on its own, and a claim stays open until someone places it or writes down why it is left out.
Many items can point at one finding.

`assets/coverage.py` makes this mechanical:

- An item is a finding (a `### <n>.` heading), a body row of any table (except under a Terms or Glossary heading), or
  a top-level entry of a list under a heading that names checks, ruled-out leads or other perspectives ("Checked and
  clean", "Leads checked and ruled out", "Outside my perspective"). Its id is the report number and a hash of its
  text, so reordering keeps the item, and an edit makes a new item.
- `coverage.py init review.json` writes the ledger with each item open (`"to": [], "omit": null`). Later runs add new
  items and mark removed ones `stale`.
- Give each item `to`, the sections that state its substance (`["2.1"]`, or `["8"]` for a whole section), or `omit`, a
  one-line reason. A citation alone does not carry an item: the section must say what the item says.
- `coverage.py check review.json` fails when an item is open or stale, a `to` names a missing section, a section that
  carries a finding does not cite `report NN`, or the report cites a `report NN (finding M)` that does not exist. It
  also fails on an item with no How known, a run whose evidence file is missing, and a read with no reason.
  `coverage.py todo review.json` lists the same problems without failing.
- The config key is `"coverage": {"reports": ["reviews/[0-9]*.md"], "ledger": "coverage.json"}`. `build.py` runs the
  check and fails on any problem. A page with no source reports sets `"coverage": {"skip": "<reason>"}`.
- The build adds a **Coverage** tab after the other views, which the PR's author reads too: the items left out, each
  with its reason, and the items placed, each with its sections. The tab is not in "Copy as text" by default.

## Writing items by hand

Reviewers write the items of their reports by hand, in this form. The check reads this form.

- A finding: the heading `### <n>. <statement>`, then the line `**How known:** <how>`.
- A table row: a row of a Markdown table whose header has a `How known` column, with `<how>` in that column. A pipe
  inside a cell is written `\|`.
- A list entry: a top-level bullet under a heading that names checks, clean or verified things, ruled-out leads or
  other perspectives (`## Verified clean`, `## Leads checked and ruled out`, `## Outside my perspective`), then the
  indented line `How known: <how>`.

`<how>` is `run: <evidence files>` or `read: <why no run is possible>`. In a run, each evidence file is the bare name
of a file of the report's evidence folder, in backticks, with commas between the names. A note in parentheses may
follow a name. `<how>` may wrap onto the following lines.

An item that says something holds, is clean or is ruled out, and is known by a run, also names the input that would
have shown it false. The input goes at the end of the How known, after the evidence files:
`run: <evidence files>; input that would have shown it false: <input>`.

`coverage.py form <report>` checks the form of one report alone, without the final report or the ledger. For each
fault, it prints the line, what is wrong and how to write it.
