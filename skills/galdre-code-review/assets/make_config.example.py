"""Stage page copies of the review's documents and evidence, with local paths removed, and write review.json.

Copy this file to <workspace>/page/make_config.py and fill in the settings below. Then, from the workspace:

    python3 page/make_config.py
    python3 <skill>/assets/status.py review.json
    python3 <skill>/assets/build.py review.json

The script rewrites page/docs/, page/evidence/ and review.json on every run, so edit the sources and the settings,
never the staged copies.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

WS = Path(__file__).resolve().parent.parent
PAGE = WS / "page"

# ---------------------------------------------------------------- settings ---------------------------------------
REPO = "<owner>/<repo>"                 # the GitHub repository, for links
PR = 12345                              # None for a branch or a local merge
REPO_DIR = "worktrees/head"             # the review worktree, relative to the workspace
REVIEWED_SHA = None                     # None: read from REPO_DIR's HEAD
REVIEWED_URL = ""                       # "": the commit on GitHub; None: a commit that exists only locally
BASE = "<base short sha>"
REPORT = "final-report.md"
MAX_EVIDENCE = 120_000                  # bytes; a larger evidence file is listed as excluded, not copied

# Substitutions for this review, applied first in clean(): (regex, replacement).
EXTRA_SUBS = []
# Substitutions for documents only: workspace file names that a document cites, replaced by what the page shows.
DOC_SUBS = [
    (r"`(?:reviews/)?evidence/\d\d/([\w.\-]+)`", r"`\1`"),
    (r"`?(?:reviews/)?evidence/\d\d/?`?", "the evidence files"),
    (r"`(?:reviews/)?(\d\d)-[\w-]+\.md`", r"report \1"),
    (r"COMMON-CONTEXT(?:\.md)?", "the review's common context"),
]
# Cited files that the page does not include, with the command that shows them or the reason.
EXCLUDED = {
    "full.diff": f"git diff {BASE} <reviewed sha>",
}

# (number, source file under reviews/, tab name, one-paragraph summary). Evidence: reviews/evidence/<number>/.
REVIEWS = [
    ("01", "01-security.md", "Security", "<What the reviewer ran, and its findings in a paragraph.>"),
]
# (id, source file, tab name, summary, [evidence folders]).
TEST_REPORTS = [
    ("ta", "tests/A-report.md", "Test A: <area>", "<What test writer A wrote and ran.>", ["agents/twa"]),
]
CHECKS = [
    ("base", "checks/base-commit.md", "Proven findings at the base commit", "<What the check ran and found.>",
     ["checks/evidence/base"]),
]
FOLLOWUP = []                           # follow-up grade reports, in the CHECKS form; [] before a follow-up round
TEST_FILES = [                          # (id, tab name, path in the repository) of each test file the review changed
    ("api", "API tests", "test/my_app/some_module/api_test.clj"),
]
PROPOSALS = []                          # proposal entries as in review.example.json; [] for none
EXISTING_TESTS = []                     # tests the report names that were in the repository before the review

TITLE = "<What the PR does>: review results"
PAGE_TITLE = "<Two To Four Word Name>"
SUBTITLE = "One sentence on what the page gives the reader."
PURPOSE = "feature"                     # what the change is for: "feature", "fix" or "refactor"
PRIORITY_RULES = None                   # None: the skill's assets/priority.json; or a rules file in the workspace
HOWTO = None                            # None: the build's standard paragraphs; or a list of the review's own
COPY_INTRO = "This text contains the review of <PR #12345> at commit <abcdef12>: the final report and the code of the review's tests."
METHOD_SUMMARY = "The reviewers and their perspectives, the test writers, the checks, and how the findings were rated."
LAYOUT = "file"                         # "file": one HTML file; "folder": a folder to publish whole (needs node)
# ------------------------------------------------------------------------------------------------------------------


def path_subs():
    """Local path prefixes, most specific first. They run before DOC_SUBS, which match workspace-relative names."""
    root = subprocess.check_output(["git", "-C", str(WS), "rev-parse", "--show-toplevel"], text=True).strip()
    return [
        (re.escape(str(WS)) + "/?", ""),
        (re.escape(root) + "/?", ""),
        (re.escape(str(Path.home())) + "/", "~/"),
        (r"/Users/[\w.-]+/", "~/"),
        (r"/home/[\w.-]+/", "~/"),
        (r"/private/tmp/[^\s`'\"]*", "<tmp>"),
        (r"/tmp/[^\s`'\"]*", "<tmp>"),
    ]


def name_subs():
    """Workspace folder names that remain after DOC_SUBS."""
    name = re.escape(WS.name)
    return [
        (rf"scratch/{name}/", ""),
        (name, "review"),
        (re.escape(REPO_DIR), "<review worktree>"),
        (r"worktrees/[\w-]+", "<worktree>"),
        (r"(?:reviews|checks)/evidence/(?:[\w-]+/)?", ""),
    ]


PATH_SUBS, NAME_SUBS = EXTRA_SUBS + path_subs(), name_subs()


def clean(text, doc=False):
    for pat, rep in PATH_SUBS + (DOC_SUBS if doc else []) + NAME_SUBS:
        text = re.sub(pat, rep, text)
    return text


def stage_doc(src, dest_name, ev_dirs):
    """Write a cleaned copy of `src` to page/docs/ and of each file in `ev_dirs` to page/evidence/<doc>/. Returns
    the item's file, evidence_dir, evidence and excluded keys."""
    text = clean((WS / src).read_text(), doc=True)
    out = PAGE / "docs" / dest_name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    ev_dest = PAGE / "evidence" / Path(dest_name).stem
    if ev_dest.exists():
        shutil.rmtree(ev_dest)
    ev_dest.mkdir(parents=True)
    evidence, excluded, seen = [], {}, set()
    files = [p for d in ev_dirs if (WS / d).exists() for p in sorted((WS / d).rglob("*")) if p.is_file()]
    for p in files:
        if p.name in seen:
            continue
        seen.add(p.name)
        if p.name in EXCLUDED or p.stat().st_size > MAX_EVIDENCE:
            if f"`{p.name}`" in text:
                excluded[p.name] = EXCLUDED.get(p.name, f"Not included ({p.stat().st_size // 1024} KB).")
            continue
        try:
            body = p.read_text()
        except UnicodeDecodeError:
            continue
        (ev_dest / p.name).write_text(clean(body))
        evidence.append(p.name)
    return {"file": f"page/docs/{dest_name}", "evidence_dir": f"page/evidence/{Path(dest_name).stem}",
            "evidence": evidence, "excluded": excluded}


def item(id_, nav, summary, **staged):
    return {"id": id_, "nav": nav, "summary": summary, **staged}


def doc_items(rows):
    return [item(i, nav, s, **stage_doc(src, f"{i}-{Path(src).name}", dirs)) for i, src, nav, s, dirs in rows]


def doc_view(key, tab, title, intro, items, **extra):
    return {"key": key, "tab": tab, "title": title, "intro": intro, "items": items, **extra} if items else None


reviewed = REVIEWED_SHA or subprocess.check_output(["git", "-C", str(WS / REPO_DIR), "rev-parse", "HEAD"],
                                                   text=True).strip()
views = [
    doc_view("method", "Methodology", "Methodology",
             ["How the review was done: the reviewers, the test writers, the checks, any follow-up round, and how "
              "the findings were rated."],
             [item("method", "Methodology", METHOD_SUMMARY, fold_sections=True,
                   **stage_doc("page/methodology.md", "methodology.md", []))],
             placement="before-report"),
    doc_view("reviews", "Reviews", "Reviewer reports",
             ["These are the reports of the reviewers, one perspective each."],
             [item(n, nav, s, **stage_doc(f"reviews/{f}", f, [f"reviews/evidence/{n}"])) for n, f, nav, s in REVIEWS]),
    {"key": "tests", "tab": "Tests", "title": "Test code", "kind": "code",
     "intro": ["These pages contain the code that this review added to each test file. Each page shows only the "
               "changed code.",
               "New tests assert the correct behavior and fail on the reviewed commit, except the gap tests, which "
               "pass."],
     "files": [{"id": i, "nav": nav, "path": p} for i, nav, p in TEST_FILES]} if TEST_FILES else None,
    doc_view("testreports", "Test reports", "Test writer reports",
             ["These are the reports of the test writers: the result and the failure output of each test, the "
              "controls and the revert checks."], doc_items(TEST_REPORTS)),
    doc_view("checks", "Checks", "Checks",
             ["The base-commit check compares each proven finding with the base commit; the Change of each such "
              "finding in the report comes from it."], doc_items(CHECKS)),
    doc_view("followup", "Follow-up", "Follow-up grade reports",
             ["These are the reports of the follow-up graders, each with its evidence files."], doc_items(FOLLOWUP)),
    {"key": "proposals", "tab": "Proposals", "title": "Proposed changes", "kind": "proposal",
     "intro": ["These pages contain source changes that this review proposes and verified, but did not apply."],
     "proposals": PROPOSALS} if PROPOSALS else None,
]
views = [v for v in views if v]

forbidden = ["/Users/", "/home/", "/private/tmp", "scratch/", WS.name, "reviews/evidence", "checks/evidence"]
if (WS / "worktrees").is_dir():
    forbidden += [f"worktrees/{p.name}" for p in sorted((WS / "worktrees").iterdir())]

cfg = {
    "title": TITLE, "page_title": PAGE_TITLE, "subtitle": SUBTITLE,
    "repo": REPO, "repo_dir": REPO_DIR, "reviewed_sha": reviewed,
    "tests_diff_against": "HEAD", "report": REPORT, "purpose": PURPOSE,
    "coverage": {"reports": ["reviews/[0-9]*.md"], "ledger": "coverage.json"},
    "existing_tests": EXISTING_TESTS,
    "howto_view": "method", "copy_intro": COPY_INTRO,
    "views": views, "forbidden": forbidden, "layout": LAYOUT,
}
if PR:
    cfg["pr"] = PR
if REVIEWED_URL != "":
    cfg["reviewed_url"] = REVIEWED_URL
if PRIORITY_RULES:
    cfg["priority_rules"] = PRIORITY_RULES
if HOWTO:
    cfg["howto"] = HOWTO
for key, f in (("summaries", "summaries.json"), ("diagrams", "diagrams.py")):
    if (WS / f).exists():
        cfg[key] = f
(WS / "review.json").write_text(json.dumps(cfg, indent=2) + "\n")
print("wrote review.json")
