#!/usr/bin/env python3
"""Write the generated blocks of a final report, from the report's own findings and, when the config lists PRs, from
GitHub.

Usage: status.py <workspace>/review.json

Four blocks, each between HTML comment markers that the report author places in Section 1:

  <!-- ratings:begin --> ... <!-- ratings:end -->  in the axes mode (a config without "labels"): the findings by
                                                   suggested priority, which build.py computes from each finding's
                                                   axes. Every report of the axes mode has this block, in 1.3.
  <!-- status:begin --> ... <!-- status:end -->    in a follow-up round: counts by label and grade, and every finding
                                                   not done, by label. In the axes mode a finding's priority stands
                                                   for its label.
  <!-- prfind:begin --> ... <!-- prfind:end -->    in a review of several PRs, when findings carry `**PR:**` bullets:
                                                   per PR, the findings not done that have it as primary, and as
                                                   primary or also, counted by label; in the axes mode, by suggested
                                                   priority.
  <!-- prs:begin --> ... <!-- prs:end -->          one row per PR in the config's "prs" list: the head the review
                                                   graded, its state on GitHub, the reviewer's latest GitHub review,
                                                   the reviewer agent's recommendation when an entry has one, and the
                                                   user's decision. Needs `gh`; skipped when "prs" is absent.

No block holds a verdict that this script generated. A PR's decision is the `verdict` of its entry in "prs", which
holds what the user ruled, with `verdict_at`, the commit at which the user decided; an entry without one reads "No
decision is recorded." The script shows a decision with its commit, says so when the PR has moved since, and never
changes the config.

With "prs", the script also writes pr-status.json beside the config: what GitHub answered about each PR, and when.
build.py reads it for the Merge order tab of a review of several PRs, which shows the data of the prfind block and of
the PR table again (`merge_order`), so that the tab and the table show one state.

Priorities are computed with build.rate_findings and grades are read with build.load_grades, the parsers the page
uses, so this text and the page cannot disagree. build.py refuses a report whose ratings block or status block is
stale, and a Section 1 that states a finding's grade by hand outside these blocks. Run this script after every change
of an axis or a grade, and before every build."""
import collections
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

STATUS = ("<!-- status:begin -->", "<!-- status:end -->")
PRS = ("<!-- prs:begin -->", "<!-- prs:end -->")
PRFIND = ("<!-- prfind:begin -->", "<!-- prfind:end -->")
DONE = ("FIXED", "DISMISSED", "REFUTED")
# What GitHub answered about the PRs of "prs", written beside the config for build.py.
PR_STATUS = "pr-status.json"
# The words of a PR's two hand-written cells when its entry in "prs" holds none. Nothing else ever fills them.
NO_RECOMMENDATION = "None given."
NO_DECISION = "No decision is recorded."
# The view that build.py adds for a review of several PRs.
MERGE_VIEW = "mergeorder"
# The row of the status block for the findings that carry no grade (the axes mode).
NOT_GRADED = "Not graded"
FINDING_RE = re.compile(r"^###\s+(\d{1,2}\.\d{1,2})\s+(?:\[([^\]]+)\]\s*)?(.*)$", re.M)


def findings(report):
    """[(number, label or None, title)] for every finding heading of Sections 2 and later."""
    return [(m.group(1), m.group(2), m.group(3).strip()) for m in FINDING_RE.finditer(report)
            if not m.group(1).startswith("1.")]


def status_block(report, labels=None, order=None):
    """The status block. `labels` maps a finding number to the name it is counted under: in the axes mode its
    priority, Open Question or Merge Order (build.rating_names), and `order` lists those names as the page orders
    them. Without `labels`, the name is the label in the heading, and the names stand in the order of the report.

    In the axes mode the block also counts the findings that have no grade, in a row "Not graded", and lists them
    among the findings not done: a finding that a follow-up round adds has no grade, and it is not done. The label
    mode leaves such findings out, as it always has."""
    grades, supplied = build.load_grades(report), labels
    named = [(n, lab, t) for n, lab, t in findings(report)] if labels is None else \
            [(s["num"], labels.get(s["num"]), s["title"]) for s in build.finding_sections(report)]
    rows = [(n, lab, t, grades.get(n, {}).get("grade", NOT_GRADED)) for n, lab, t in named
            if lab and (n in grades or supplied is not None)]
    labels = list(dict.fromkeys(lab for _, lab, _, _ in rows))
    if order:
        labels = [name for name in order if name in labels]
    count = collections.Counter((lab, g) for _, lab, _, g in rows)
    order = [g for g in build.GRADE_WORDS + (NOT_GRADED,) if any(g == x for _, _, _, x in rows)]
    out = [STATUS[0], "", "| | " + " | ".join(labels) + " | All |", "|" + "---|" * (len(labels) + 2)]
    for g in order:
        cells = [count[(lab, g)] for lab in labels]
        out.append(f"| {g} | " + " | ".join(map(str, cells)) + f" | {sum(cells)} |")
    tot = [sum(count[(lab, g)] for g in order) for lab in labels]
    out += ["| Total | " + " | ".join(map(str, tot)) + f" | {sum(tot)} |", ""]
    out.append("Findings not done (any grade but " + ", ".join(DONE) + "), by "
               + ("label:" if supplied is None else "priority:"))
    out.append("")
    for lab in labels:
        rest = [(n, t, g) for n, l2, t, g in rows if l2 == lab and g not in DONE]
        out.append(f"- **{lab}:** " + ("none." if not rest else f"{len(rest)}."))
        for n, t, g in rest:
            out.append(f"  - {n} ({g.lower() if g == NOT_GRADED else g}): {t}")
    out += ["", STATUS[1]]
    return "\n".join(out)


def numbers(nums):
    return ", ".join(nums) if nums else "none"


def ratings_block(report, rules, ratings, plain):
    """The ratings block of the axes mode: one row per priority level, from the highest, with the numbers of its
    findings; rows for Open Question, Merge Order, and the settled and the disproven findings; and the priorities that
    a person set against the rules."""
    names = build.rating_names(ratings)
    order = [s["num"] for s in build.finding_sections(report)]
    # A priority that a person set is not a suggestion, so its finding says so in the table.
    of = lambda name: [n + (" (set by a person)" if ratings[n]["set"] else "") for n in order if names.get(n) == name]
    out = [build.RATINGS[0], "", "| Suggested priority | Findings |", "|---|---|",
           f"| {build.OPEN_QUESTION} | {numbers(of(build.OPEN_QUESTION))} |"]
    out += [f"| {lv} | {numbers(of(lv))} |" for lv in rules["levels"]]
    if of(build.MERGE_ORDER):
        out.append(f"| {build.MERGE_ORDER} | {numbers(of(build.MERGE_ORDER))} |")
    # The findings without axes, by their Evidence. A section that gives no Evidence is information, and has no row.
    for value in build.NO_AXES_EVIDENCE:
        nums = [s["num"] for s in build.finding_sections(report) if s["num"] in plain
                and any(k == "Evidence" and t.startswith(value) for k, t in build.top_bullets(s["lines"]))]
        if nums:
            out.append(f"| {value} | {numbers(nums)} |")
    by_hand = [n for n in order if n in ratings and ratings[n]["set"]]
    if by_hand:
        out += ["", "Priorities that a person set, against the priority that the rules compute: "
                + "; ".join(f"{n} ({ratings[n]['priority']}, computed {ratings[n]['computed']})" for n in by_hand)
                + "."]
    out += ["", build.RATINGS[1]]
    return "\n".join(out)


def pr_findings(report, cfg, labels=None):
    """`(by, seen)` from the `**PR:**` bullets that build.load_pr_tags reads. `by` is
    `{pr: {"primary": [(num, label, title, grade)], "touch": [...]}}` for the findings not done: those that name the
    PR as primary, and those that name it as primary or also. `seen` lists the PRs: those of the config in stack
    order, then any other PR that a finding names as primary.

    `labels` is as in status_block: in the axes mode it maps a finding number to its priority, Open Question or Merge
    Order, and that name stands for the label. Without it, the label is the one in the heading. The function counts
    and decides nothing about a PR: neither a label nor a priority gives a verdict on the change."""
    grades, tags = build.load_grades(report), build.load_pr_tags(report)
    stack = [f"#{p['pr']}" for p in cfg.get("prs", [])]
    seen = stack + sorted({t["primary"] for t in tags.values()} - set(stack))
    by = {pr: {"primary": [], "touch": []} for pr in seen}
    named = findings(report) if labels is None else \
        [(s["num"], labels.get(s["num"]), s["title"]) for s in build.finding_sections(report)]
    for n, lab, t in named:
        g = grades.get(n, {}).get("grade")
        if not lab or n not in tags or g in DONE:
            continue
        tag = tags[n]
        by[tag["primary"]]["primary"].append((n, lab, t, g))
        for pr in [tag["primary"]] + tag["also"]:
            by.setdefault(pr, {"primary": [], "touch": []})["touch"].append((n, lab, t, g))
    return by, seen


def count_names(report, labels=None, order=None):
    """The names that the findings of a PR are counted under, in the order of the counts: the labels of the report's
    headings in the label mode, and in the axes mode the names of `labels` in the order of `order`."""
    if labels is None:
        rank = ["Open Question", "Merge Order", "Required", "Requested", "Optional"]
        found = list(dict.fromkeys(lab for _, lab, _ in findings(report) if lab))
        return [lab for lab in rank if lab in found] + [lab for lab in found if lab not in rank]
    found = set(labels.values())
    return [name for name in (order or sorted(found)) if name in found]


def count_text(rows, names):
    """`1 Open Question, 2 High` for the findings `rows` of pr_findings, or `none`."""
    c = collections.Counter(lab for _, lab, _, _ in rows)
    return ", ".join(f"{c[lab]} {lab}" for lab in names if c[lab]) or "none"


def prfind_block(report, cfg, labels=None, order=None):
    """The prfind block: each PR's findings not done, as primary and as primary or also, counted by label or, in the
    axes mode, by suggested priority. `labels` and `order` are as in status_block."""
    by, seen = pr_findings(report, cfg, labels)
    names = count_names(report, labels, order)
    nums = lambda rows: (" (" + ", ".join(n for n, _, _, _ in rows) + ")") if rows else ""
    out = [PRFIND[0], "", "Findings not done, by the PR their `PR` bullet names: as primary (where the cause lives), "
           "and as primary or also (where a necessary part lives), counted by "
           + ("label." if labels is None else "suggested priority."), "",
           "| PR | Not done, primary | Not done, primary or also |", "|---|---|---|"]
    for pr in seen:
        p, t = by[pr]["primary"], by[pr]["touch"]
        out.append(f"| {pr} | {count_text(p, names)}{nums(p)} | {count_text(t, names)} |")
    out += ["", PRFIND[1]]
    return "\n".join(out)


def gh_prs(cfg):
    prs, login = cfg["prs"], cfg.get("reviewer_login")
    repo_owner, repo_name = cfg["repo"].split("/")
    fields = ("title state isDraft mergedAt headRefOid mergeCommit { oid } "
              "commits(last: 100) { nodes { commit { oid } } } "
              + (f'reviews(last: 20, author: "{login}") {{ nodes {{ state commit {{ oid }} }} }}' if login else ""))
    body = " ".join(f"p{p['pr']}: pullRequest(number: {p['pr']}) {{ {fields} }}" for p in prs)
    q = f'query {{ repository(owner: "{repo_owner}", name: "{repo_name}") {{ {body} }} }}'
    r = subprocess.run(["gh", "api", "graphql", "-f", f"query={q}"], capture_output=True, text=True)
    if r.returncode:
        build.fail(f"status.py: the GitHub query failed: {r.stderr.strip()[-300:]}")
    return json.loads(r.stdout)["data"]["repository"]


def same(a, b):
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def check_decisions(cfg):
    """Stops on an entry of "prs" that has a `verdict` and no `verdict_at`, the commit at which the user decided, or
    a `verdict_at` and no `verdict`."""
    for p in cfg.get("prs", []):
        verdict, at = p.get("verdict"), p.get("verdict_at")
        if verdict and not at:
            build.fail(f"prs: #{p['pr']} has a verdict and no verdict_at; give the commit at which the user decided")
        if at and not verdict:
            build.fail(f"prs: #{p['pr']} has a verdict_at and no verdict; a commit of a decision needs the decision")
        if at and not re.fullmatch(r"[0-9a-f]{7,40}", str(at)):
            build.fail(f"prs: verdict_at of #{p['pr']} is {at!r}; give the commit at which the user decided, as 7 to "
                       "40 hex digits")


def decision(p, g):
    """The user's decision on the PR of entry `p`, with the commit at which the user made it, or the words that say
    that none is recorded. When the PR's head, as `g` (GitHub's answer) gives it, is not that commit, the text says
    that the PR has newer commits. It gives their number when GitHub's list of the PR's commits holds the commit of
    the decision and ends at the head; after a rebase it does not, and the text gives no number."""
    if not p.get("verdict"):
        return NO_DECISION
    at = p["verdict_at"]
    note = f"decided at `{at[:11]}`"
    if not same(g["headRefOid"], at):
        oids = [n["commit"]["oid"] for n in (g.get("commits") or {}).get("nodes", [])]
        found = [i for i, oid in enumerate(oids) if same(oid, at)]
        newer = len(oids) - 1 - found[-1] if found and same(oids[-1], g["headRefOid"]) else 0
        note += ("; the PR has " + (f"{newer} newer commit" + ("s" if newer > 1 else "") if newer else "newer commits"))
    return f"{p['verdict']} ({note})"


def pr_rows(cfg, github):
    """One dict per PR of the config's "prs", from the entry and from `github`, what GitHub answered (gh_prs): the
    facts that the PR table of Section 1.2 and the Merge order tab both show. `state` is the cell of the table and
    `state_word` its first words; `review` is None without "reviewer_login". `recommendation` holds what the entry
    holds, or the words that say that it holds none; `decision` is as `decision` gives it."""
    check_decisions(cfg)
    rows = []
    for p in cfg["prs"]:
        g = github[f"p{p['pr']}"]
        if g["state"] == "MERGED":
            word = "MERGED"
            state = f"MERGED {g['mergedAt'][:10]} as `{(g['mergeCommit'] or {}).get('oid', '')[:11]}`"
        elif g["state"] == "CLOSED":
            word = state = "CLOSED"
        else:
            word = state = "OPEN" + (", draft" if g["isDraft"] else "")
            if not same(g["headRefOid"], p.get("graded_head")):
                state += f"; **head moved to `{g['headRefOid'][:11]}`, not graded**"
        review = None
        if cfg.get("reviewer_login"):
            rv = [x for x in g["reviews"]["nodes"] if x["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")]
            if rv:
                review = f"{rv[-1]['state'].lower().replace('_', ' ')} at `{rv[-1]['commit']['oid'][:11]}`"
                if g["state"] == "OPEN" and not same(rv[-1]["commit"]["oid"], g["headRefOid"]):
                    review += " (not the current head)"
            else:
                review = "none"
        rows.append({"pr": f"#{p['pr']}", "number": p["pr"], "title": g.get("title") or "",
                     "graded_head": p.get("graded_head", ""), "state": state, "state_word": word, "review": review,
                     "recommendation": p.get("recommendation") or NO_RECOMMENDATION,
                     "decision": decision(p, g)})
    return rows


def prs_block(cfg, github=None, when=None):
    """The PR table. Two of its cells are written by hand in "prs": the reviewer agent's recommendation, in a column
    that the table has when some entry holds one, and the decision that the user made (the entry's "verdict"). The
    headings keep a reader from taking one for the other."""
    rows = pr_rows(cfg, gh_prs(cfg) if github is None else github)
    recommend = any(p.get("recommendation") for p in cfg["prs"])
    head = ("| PR | Head graded | On GitHub (generated) |"
            + (" Reviewer's GitHub review (generated) |" if cfg.get("reviewer_login") else "")
            + (" Reviewer agent's recommendation |" if recommend else "") + " Decision |")
    out = [PRS[0], "", f"Generated by status.py at {when or now()}.", "", head,
           "|" + "---|" * (head.count("|") - 1)]
    for r in rows:
        row = f"| {r['pr']} | `{r['graded_head']}` | {r['state']} |"
        if r["review"] is not None:
            row += f" {r['review']} |"
        if recommend:
            row += f" {r['recommendation']} |"
        out.append(row + f" {r['decision']} |")
    out += ["", PRS[1]]
    return "\n".join(out)


def stack_of(cfg):
    """`({pr: the PR that it is stacked on, or None}, given)` from the "stacked_on" of each entry of "prs", a PR
    number. `given` is whether any entry has the key; an entry without it is then stacked on no PR of the review."""
    numbers = [p["pr"] for p in cfg["prs"]]
    on = {}
    for p in cfg["prs"]:
        target = p.get("stacked_on")
        if target is None:
            on[p["pr"]] = None
            continue
        if isinstance(target, bool) or not isinstance(target, int):
            build.fail(f"prs: stacked_on of #{p['pr']} is {target!r}; give the number of the PR that it is stacked on")
        if target == p["pr"]:
            build.fail(f"prs: stacked_on of #{p['pr']} names the PR itself")
        if target not in numbers:
            build.fail(f"prs: stacked_on of #{p['pr']} names #{target}, which is no PR of prs")
        on[p["pr"]] = target
    for start in numbers:
        at, passed = start, []
        while at is not None:
            if at in passed:
                build.fail("prs: stacked_on goes in a circle: " + ", ".join(f"#{n}" for n in passed + [at]))
            passed.append(at)
            at = on[at]
    return ({f"#{n}": (f"#{t}" if t is not None else None) for n, t in on.items()},
            any("stacked_on" in p for p in cfg["prs"]))


def merge_order(cfg, report, github, labels=None, order=None):
    """The data of the Merge order tab, `{"given", "names", "prs"}`: for each PR of "prs", its row of the PR table
    (pr_rows), the PR that it is stacked on, and its findings not done as pr_findings gives them (`primary`,
    `touch`), with those of `touch` that are Open Questions or Merge Order findings apart (`questions`). `given` is
    whether the config gives the relation; `names` are the names of the counts. `labels` and `order` are as in
    status_block."""
    on, given = stack_of(cfg)
    by, _ = pr_findings(report, cfg, labels)
    prs = [{**r, "stacked_on": on[r["pr"]], "primary": by[r["pr"]]["primary"], "touch": by[r["pr"]]["touch"],
            "questions": [f for f in by[r["pr"]]["touch"] if f[1] in (build.OPEN_QUESTION, build.MERGE_ORDER)]}
           for r in pr_rows(cfg, github)]
    return {"given": given, "names": count_names(report, labels, order), "prs": prs}


def map_source(data):
    """The map of the PRs as reladraw source: one box per PR and an arrow from a PR to the PR that it is stacked on.
    A PR stands to the right of the PR that it is stacked on, so the PRs merge from left to right; a second PR on the
    same PR goes below everything that is stacked on the first. Without a relation the boxes stand side by side."""
    name = lambda p: f"p{p['number']}"
    box = lambda p, placement="": f'node {name(p)} "{p["pr"]} / {p["state_word"]}"{placement}'
    prs = data["prs"]
    if not data["given"]:
        return "\n".join(box(p, f"  right of {name(prs[i - 1])}" if i else "") for i, p in enumerate(prs))
    nodes, edges = [], []

    def place(p, placement):
        # Returns the lowest box of the PRs stacked on p, or p's own: what the next PR beside p must stand below.
        nodes.append(box(p, placement))
        low = name(p)
        for i, c in enumerate(q for q in prs if q["stacked_on"] == p["pr"]):
            edges.append(f"edge {name(c)} -> {name(p)}  from: left  to: right")
            low = place(c, f"  right of {name(p)}" + (f"  below {low}" if i else ""))
        return low

    low, first = None, None
    for p in (q for q in prs if q["stacked_on"] is None):
        low = place(p, f"  below {low}  left level with {first}" if first else "")
        first = first or name(p)
    return "\n".join(nodes + [""] + edges)


MAP_CAPTION = "An arrow points from a PR to the PR that it is stacked on, which merges first."
MAP_CAPTION_NO_ORDER = "No order was given for these PRs, so the map shows them side by side."


def plain(text):
    """`text` from outside the review (a PR's title) as Markdown that shows its characters and nothing else."""
    text = text.replace("&", "&amp;").replace("<", "&lt;")
    return re.sub(r"([\\`*_\[\]|])", r"\\\1", text)


def merge_order_markdown(data, when):
    """The document of the Merge order tab: the map's place, then one section per PR."""
    names = data["names"]
    links = lambda rows: (" (" + ", ".join(f"[{n}](#s{n})" for n, _, _, _ in rows) + ")") if rows else ""
    out = [f"The state of each PR is what GitHub answered at {when}.", "", "[[diagram:map]]", ""]
    for p in data["prs"]:
        on = "not given" if not data["given"] else p["stacked_on"] or "no PR of this review"
        out += [f"## {p['pr']} {plain(p['title'])}".rstrip(), "",
                f"- **State:** {p['state']}. Head graded: `{p['graded_head']}`."
                + (f" The reviewer's GitHub review: {p['review']}." if p["review"] is not None else ""),
                f"- **Stacked on:** {on}.",
                "- **Findings not done, with this PR as primary:** "
                + count_text(p["primary"], names) + links(p["primary"]),
                f"- **Findings not done, with this PR as primary or also:** {count_text(p['touch'], names)}",
                "- **Open Questions and Merge Order findings not done that name this PR:**"
                + ("" if p["questions"] else " none.")]
        out += [f"  - [{n}](#s{n}) {lab}: {t}" for n, lab, t, _ in p["questions"]]
        out += ["", f"### The reviewing agent's recommendation for {p['pr']}", "", p["recommendation"], "",
                f"### The user's decision on {p['pr']}", "", p["decision"], ""]
    return "\n".join(out)


def load_pr_status(base, cfg):
    """`(github, when)` from pr-status.json, which `main` wrote: what GitHub answered about each PR of "prs"."""
    path = base / PR_STATUS
    if not path.exists():
        build.fail(f"a review of several PRs needs {PR_STATUS}, which status.py writes; run assets/status.py "
                   "review.json")
    saved = json.loads(path.read_text())
    missing = [f"#{p['pr']}" for p in cfg["prs"] if f"p{p['pr']}" not in saved["prs"]]
    if missing:
        build.fail(f"{PR_STATUS} does not hold {', '.join(missing)}; run assets/status.py review.json")
    return saved["prs"], saved["generated"]


def merge_order_view(cfg, report, base, render, labels=None, order=None):
    """The Merge order view of a review of several PRs, for build.py: one document, with the map drawn by `render`
    (build.render_figure). The view shows again what the prfind block and the PR table of Section 1.2 show."""
    github, when = load_pr_status(base, cfg)
    data = merge_order(cfg, report, github, labels, order)
    caption = MAP_CAPTION if data["given"] else MAP_CAPTION_NO_ORDER
    doc = {"id": "prs", "nav": "Merge order",
           "summary": "The map has one box per PR. Under it, each PR has its state, its findings not done, the "
                      "reviewing agent's recommendation, and the user's decision.",
           "md": merge_order_markdown(data, when), "evidence": [], "excluded": [],
           "diagrams": {"map": [render(map_source(data), caption, "merge-map")]}}
    return {"key": MERGE_VIEW, "tab": "Merge order", "title": "Merge order",
            "intro": ["The PRs of this review, and which PR each is stacked on.",
                      "A recommendation on this tab is the reviewing agent's own view. A decision is the user's: the "
                      "tab shows one only when the user has ruled on that PR."],
            "items": [doc], "count": str(len(data["prs"])), "countTitle": "The PRs of this review"}


def replace_block(text, markers, new, name):
    a, b = markers
    if text.count(a) != 1 or text.count(b) != 1:
        build.fail(f"status.py: the report needs exactly one {a} ... {b} pair for the {name} block")
    i, j = text.index(a), text.index(b) + len(b)
    return text[:i] + new + text[j:]


def main(config_path):
    cfg_path = Path(config_path).resolve()
    cfg = json.loads(cfg_path.read_text())
    path = cfg_path.parent / cfg["report"]
    text = path.read_text()
    labels = order = None
    if build.axes_mode(cfg):
        rules = build.load_rules(build.rules_path(cfg, cfg_path.parent))
        ratings, plain = build.rate_findings(text, rules, build.review_purpose(cfg))
        labels, order = build.rating_names(ratings), build.label_order(rules)
        text = replace_block(text, build.RATINGS, ratings_block(text, rules, ratings, plain), "ratings")
    # The status block belongs to a follow-up round: a report without grades has no such block.
    if build.load_grades(text) or STATUS[0] in text:
        text = replace_block(text, STATUS, status_block(text, labels, order), "status")
    if PRFIND[0] in text and build.load_pr_tags(text):
        text = replace_block(text, PRFIND, prfind_block(text, cfg, labels, order), "PR findings")
    if cfg.get("prs"):
        github, when = gh_prs(cfg), now()
        text = replace_block(text, PRS, prs_block(cfg, github, when), "PR")
        (cfg_path.parent / PR_STATUS).write_text(json.dumps({"generated": when, "prs": github}, indent=1) + "\n")
    path.write_text(text)
    print(f"status.py: wrote the generated blocks of {path.name}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        build.fail("usage: status.py <workspace>/review.json")
    main(sys.argv[1])
