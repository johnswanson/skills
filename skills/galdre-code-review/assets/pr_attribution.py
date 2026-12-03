#!/usr/bin/env python3
"""Blame each finding's cited lines at the reviewed commit and map the commits to the PRs of a review of several PRs.

Usage: pr_attribution.py <workspace>/review.json [--out <dir>]
       pr_attribution.py link <workspace>/review.json <#pr> <path:a[-b]>

The second form prints a finding's `**Where to comment:**` bullet: a link to the PR's Files tab at the first of the
lines that the PR's diff shows, or the shown line nearest to them (`comment_link`).

Writes `pr-attribution.json` and `pr-attribution.txt` beside the config (or in --out): per finding, each cited range
with the number of its lines that each PR wrote, the totals, and the citations that did not resolve. The listing is
evidence for the reviewer's `**PR:**` bullet; it decides nothing. A finding's cause can sit in master's code that a PR
exposes, or in a PR whose lines the finding does not cite.

Config keys read (paths relative to the config):
  repo_dir      a checkout of the repository that holds `reviewed_sha`.
  reviewed_sha  the commit to blame at: the reviewed commit, or the new head in a follow-up round.
  report        the final report.
  prs           the PRs, bottom of the stack first: [{"pr": 123, "graded_head": "<sha>", "commits": ["<sha>", ...]}].
                A PR without "commits" owns the commits `git rev-list <previous PR's graded_head>..<its graded_head>`;
                the bottom PR's range starts at "prs_base". Give "commits" for PRs that are not stacked.
  prs_base      the commit the bottom PR sits on. A blamed commit that is no PR's and is an ancestor of it is "master".
                Needed when some PR has no "commits".
  path_aliases  short prefixes the report uses for folders, as for the page.

Citations: the paths with line ranges in each finding's `**Where:**` bullet. When the report has a citation table (a
table whose first header cell is `Finding` and that has a column headed `At the new head`), a finding with rows there is
blamed at the table's citations instead, since its Where bullet cites the earlier commit's lines."""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import status  # noqa: E402

REF_RE = re.compile(r"((?:[\w.\-]+/)*[\w.\-]+\.[A-Za-z]{1,5})(?::(\d+)(?:-(\d+))?)?")
CONT_RE = re.compile(r"`:(\d+)(?:-(\d+))?`")
NOT_IN_PR = "not in a PR"


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"pr_attribution: git {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def commit_map(repo, cfg):
    """{full sha: "#<pr>"} from the config's prs."""
    out, prev = {}, cfg.get("prs_base")
    for p in cfg.get("prs", []):
        tag = f"#{p['pr']}"
        if p.get("commits"):
            shas = [git(repo, "rev-parse", c).stdout.strip() for c in p["commits"]]
        else:
            if not prev or not p.get("graded_head"):
                sys.exit(f"pr_attribution: PR {tag} has no \"commits\"; give them, or \"graded_head\" and \"prs_base\"")
            shas = git(repo, "rev-list", f"{prev}..{p['graded_head']}").stdout.split()
        for s in shas:
            out.setdefault(s, tag)
        prev = p.get("graded_head", prev)
    return out


def refs_in(text):
    """[(path, first line or None, last line or None)] from inline-code citations, `path:12-34` and `:56-78` after one."""
    out, last = [], None
    for code in re.findall(r"`[^`\n]+`", text):
        c = CONT_RE.fullmatch(code)
        if c and last:
            out.append((last, int(c.group(1)), int(c.group(2) or c.group(1))))
            continue
        m = REF_RE.fullmatch(code.strip("`"))
        if m and ("/" in m.group(1) or m.group(2)):
            last = m.group(1)
            a = m.group(2)
            out.append((last, int(a) if a else None, int(m.group(3) or a) if a else None))
    return out


def finding_sections(report):
    """{number: text} for each finding of Sections 2 and later, from its heading to the next heading."""
    heads = list(re.finditer(r"^#{2,3}\s+\d{1,2}(?:\.\d{1,2})?\.?\s.*$", report, re.M))
    nums = {n: (lab, t) for n, lab, t in status.findings(report)}
    out = {}
    for i, h in enumerate(heads):
        m = status.FINDING_RE.match(h.group(0))
        if m and m.group(1) in nums:
            out[m.group(1)] = report[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(report)]
    return out


def where_text(section):
    m = re.search(r"^- \*\*Where:\*\*(.*?)(?=^- \*\*|^\S|\Z)", section, re.S | re.M)
    return m.group(1) if m else ""


def table_refs(report):
    """{finding: refs} from the `At the new head` column of the report's citation table, if any."""
    out = {}
    for block in re.findall(r"(?:^\|.*\|[ \t]*\n?)+", report, re.M):
        rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in block.strip().splitlines()]
        if len(rows) < 3 or rows[0][0] != "Finding":
            continue
        col = next((i for i, h in enumerate(rows[0]) if h.lower().startswith("at the new head")), None)
        if col is None:
            continue
        for r in rows[2:]:
            if len(r) > col and re.fullmatch(r"\d{1,2}\.\d{1,2}", r[0]):
                out.setdefault(r[0], []).extend(refs_in(r[col]))
    return out


class Repo:
    def __init__(self, path, sha, pr_of, base, aliases):
        self.path, self.sha, self.pr_of, self.base, self.aliases = path, sha, pr_of, base, aliases
        self.files = set(git(path, "ls-tree", "-r", "--name-only", sha).stdout.split())
        self._owner = {}

    def resolve(self, p):
        for short, full in self.aliases.items():
            if p.startswith(short) and full + p[len(short):] in self.files:
                return full + p[len(short):]
        if p in self.files:
            return p
        hits = [f for f in self.files if f.endswith("/" + p)]
        return hits[0] if len(hits) == 1 else None

    def owner(self, sha):
        if sha in self.pr_of:
            return self.pr_of[sha]
        if sha not in self._owner:
            anc = self.base and git(self.path, "merge-base", "--is-ancestor", sha, self.base, check=False).returncode == 0
            self._owner[sha] = "master" if anc else NOT_IN_PR
        return self._owner[sha]

    def blame(self, path, a, b):
        args = ["blame", "--porcelain"] + (["-L", f"{a},{b}"] if a else []) + [self.sha, "--", path]
        r = git(self.path, *args, check=False)
        if r.returncode:
            return None
        shas = [ln.split()[0] for ln in r.stdout.splitlines() if re.match(r"^[0-9a-f]{40} \d+ \d+", ln)]
        return Counter(self.owner(s) for s in shas)


def attribute(report, repo, names=None):
    """Per finding: its label, its title, its blamed citations and their totals. `names` (the axes mode) maps a
    finding number to the name it is counted under, its suggested priority, Open Question or Merge Order
    (build.rating_names); that name then stands for the label of the heading."""
    secs, table = finding_sections(report), table_refs(report)
    labels = {n: (lab if names is None else names.get(n), t) for n, lab, t in status.findings(report)}
    result = {}
    for num, sec in secs.items():
        from_table = num in table
        refs = table[num] if from_table else refs_in(where_text(sec))
        rows, unresolved, seen = [], [], set()
        for p, a, b in refs:
            cite = p + (f":{a}" + (f"-{b}" if b != a else "") if a else "")
            path = repo.resolve(p)
            key = (path or p, a, b)
            if key in seen:
                continue
            seen.add(key)
            if not path:
                unresolved.append({"citation": cite, "why": f"no such file at {repo.sha[:11]}, or several match"})
                continue
            c = repo.blame(path, a, b)
            if c is None:
                unresolved.append({"citation": cite, "why": f"lines out of range at {repo.sha[:11]}"})
                continue
            full = path + cite[len(p):]
            rows.append({"citation": full, "lines": dict(c.most_common())})
        totals = sum((Counter(r["lines"]) for r in rows), Counter())
        result[num] = {"label": labels[num][0], "title": labels[num][1],
                       "source": "citation table" if from_table else "Where", "citations": rows,
                       "totals": dict(totals.most_common()), "unresolved": unresolved}
    return result


def listing(result, sha, none="no label"):
    """The listing as text. `none` is what stands in the brackets of a finding that has no label; in the axes mode,
    of one that has no priority (a Settled record, a disproven finding)."""
    out = [f"Lines of each finding's citations at {sha[:11]}, by the PR whose commit last wrote them (git blame).",
           "A lead for the **PR:** bullet, not the attribution: judge where the cause lives.", ""]
    for num, f in result.items():
        out.append(f"## {num} [{f['label'] or none}] {f['title']}")
        if f["source"] != "Where":
            out.append("   (citations from the citation table)")
        if not f["citations"] and not f["unresolved"]:
            out.append("   no citation")
        for r in f["citations"]:
            out.append(f"   {r['citation']}: " + ", ".join(f"{pr} {n}" for pr, n in r["lines"].items()))
        for u in f["unresolved"]:
            out.append(f"   UNRESOLVED {u['citation']} ({u['why']})")
        if f["totals"]:
            out.append("   total: " + ", ".join(f"{pr} {n}" for pr, n in f["totals"].items()))
        out.append("")
    return "\n".join(out)


DIFF_CONTEXT = 3  # the lines of context GitHub shows around a change; a line inside them can take a comment


def pr_heads(cfg, pr):
    """(the commit the PR sits on, its graded head) for "#<n>" or "<n>", from the config's stack."""
    prev = cfg.get("prs_base")
    for p in cfg.get("prs", []):
        if str(p["pr"]) == str(pr).lstrip("#"):
            if not prev:
                sys.exit(f"pr_attribution: PR #{p['pr']} is the bottom of the stack; give \"prs_base\"")
            return prev, p["graded_head"]
        prev = p.get("graded_head", prev)
    sys.exit(f"pr_attribution: PR {pr} is not in the config's \"prs\"")


def diff_lines(repo, parent, head, path):
    """The new-side lines of `path` that the PR's diff (`parent`..`head`) shows: each changed line and its context."""
    out = set()
    diff = git(repo, "diff", f"-U{DIFF_CONTEXT}", parent, head, "--", path).stdout
    for h in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff, re.M):
        start, count = int(h.group(1)), int(h.group(2) if h.group(2) is not None else 1)
        out.update(range(start, start + count))
    return out


def comment_link(repo, gh_repo, pr, parent, head, path, a, b=None):
    """A permalink a reviewer can comment at, for the lines `a`..`b` of `path`: the first of them that the PR's diff
    shows, as `https://github.com/<repo>/pull/<n>/files#diff-<sha256 of path>R<line>`; else the shown line nearest to
    them; and when the PR's diff does not show `path` at all, the lines in the file at the PR's head
    (`.../blob/<head>/<path>#L<a>-L<b>`), which is no place to comment but shows the code."""
    import hashlib
    b = b or a
    shown = diff_lines(repo, parent, head, path)
    if shown:
        inside = [n for n in range(a, b + 1) if n in shown]
        line = inside[0] if inside else min(shown, key=lambda n: (min(abs(n - a), abs(n - b)), n))
        anchor = hashlib.sha256(path.encode()).hexdigest()
        return f"https://github.com/{gh_repo}/pull/{str(pr).lstrip('#')}/files#diff-{anchor}R{line}", line
    head_full = git(repo, "rev-parse", head).stdout.strip()
    return f"https://github.com/{gh_repo}/blob/{head_full}/{path}#L{a}" + (f"-L{b}" if b != a else ""), None


def main_link(argv):
    """`pr_attribution.py link <review.json> <#pr> <path:a[-b]>`: print the Markdown of a Where to comment bullet."""
    if len(argv) != 3:
        sys.exit("usage: pr_attribution.py link <workspace>/review.json <#pr> <path:a[-b]>")
    cfg_path = Path(argv[0]).resolve()
    cfg = json.loads(cfg_path.read_text())
    repo_path = cfg_path.parent / cfg.get("repo_dir", "worktrees/head")
    m = re.fullmatch(r"(.+?):(\d+)(?:-(\d+))?", argv[2])
    if not m:
        sys.exit(f"pr_attribution: {argv[2]!r} is not path:line or path:a-b")
    path, a, b = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
    path = Repo(repo_path, cfg["reviewed_sha"], {}, None, cfg.get("path_aliases", {})).resolve(path) or path
    parent, head = pr_heads(cfg, argv[1])
    url, line = comment_link(repo_path, cfg["repo"], argv[1], parent, head, path, a, b)
    pr = "#" + str(argv[1]).lstrip("#")
    where = f"{path}:{line}" if line else f"{path}:{a}" + (f"-{b}" if b != a else "")
    note = "" if line else " (the PR's diff does not show this file; the link shows the code at the PR's head)"
    print(f"- **Where to comment:** [{pr}, `{where}`]({url}){note}")


def main(argv):
    if argv and argv[0] == "link":
        return main_link(argv[1:])
    if not argv or argv[0].startswith("-"):
        sys.exit(__doc__)
    cfg_path = Path(argv[0]).resolve()
    out_dir = Path(argv[argv.index("--out") + 1]).resolve() if "--out" in argv else cfg_path.parent
    cfg = json.loads(cfg_path.read_text())
    if not cfg.get("prs"):
        sys.exit("pr_attribution: the config lists no \"prs\"")
    base = cfg_path.parent
    repo_path = base / cfg.get("repo_dir", "worktrees/head")
    pr_of = commit_map(repo_path, cfg)
    repo = Repo(repo_path, cfg["reviewed_sha"], pr_of, cfg.get("prs_base"), cfg.get("path_aliases", {}))
    report = (base / cfg["report"]).read_text()
    # In the axes mode a finding's suggested priority stands where the label mode has the label of the heading.
    names = None
    if build.axes_mode(cfg):
        rules = build.load_rules(build.rules_path(cfg, base))
        names = build.rating_names(build.rate_findings(report, rules, build.review_purpose(cfg))[0])
    result = attribute(report, repo, names)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "pr-attribution.json").write_text(json.dumps(result, indent=1) + "\n")
    (out_dir / "pr-attribution.txt").write_text(listing(result, repo.sha, "no label" if names is None else "no priority"))
    n_un = sum(len(f["unresolved"]) for f in result.values())
    print(f"pr_attribution: {len(result)} findings, {sum(1 for f in result.values() if f['citations'])} with blamed "
          f"citations, {n_un} unresolved citations; wrote {out_dir / 'pr-attribution.txt'}")


if __name__ == "__main__":
    main(sys.argv[1:])
