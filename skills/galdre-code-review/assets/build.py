#!/usr/bin/env python3
"""Build the code-review page from a review workspace.

Usage: build.py <workspace>/review.json

The config names every input; paths in it are relative to the config file. Its `layout` chooses the output: one HTML
file ("file", the default), or a folder to publish whole ("folder"). See references/page-format.md for the
report conventions and assets/review.example.json for the config shape. The build fails, rather than guessing,
when an input is missing, a cited file is absent, or a document still refers to the reviewer's machine.

A finding is read in one of two modes. In the axes mode (the default) a finding carries five rated axes, and the
build computes its suggested priority from them by the rules of assets/priority.json. In the label mode (a config
that gives `labels`) a finding carries one bracketed label in its heading.
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent
sys.path.insert(0, str(ASSETS))
# The reladraw renderer shared with the other page builders, in the diagrams skill.
sys.path.insert(0, str(ASSETS.parent.parent / "diagrams"))
import reladraw_themes  # noqa: E402

DEF_RE = re.compile(r"^\((deftest|defn-?|defmacro|def)\s+(?:\^:?[\w\-./]+\s+)?([\w\-!?*<>]+)", re.M)
IT_RE = re.compile(r'^\s*(?:it|test)\("([^"]+)"', re.M)
REQUIRE_RE = re.compile(r"^\s*\[[\w.\-]+(\s+:as\s+[\w.\-]+)?(\s+:refer\s+.*)?\]\)?$")
LANG = {".clj": "clojure", ".cljc": "clojure", ".cljs": "clojure", ".ts": "typescript", ".tsx": "typescript",
        ".js": "javascript", ".jsx": "javascript", ".sql": "sql", ".json": "json", ".yaml": "yaml", ".yml": "yaml",
        ".patch": "diff", ".diff": "diff"}
DEFAULT_FORBIDDEN = ["/Users/", "/home/", "scratch/"]
# The labels that the table at the top shows at first, of those the config has; with none of them, its first two.
DEFAULT_GLANCE = ("Open Question", "Required", "Requested")
# The colour slots that template.html defines for labels.
LABEL_SLOTS = ("rqd", "eye", "req", "opt", "nit")
LABEL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 \-]*$")
# ---------------------------------------------------------------- the axes mode ------------------------------------
# The five axes of a finding, in the order the page shows them, with the one-line meaning of each level. This is the
# one place that names the levels: the parser, the rules check, the page and the export all read it. The levels and
# meanings are those of references/axes.md: for Consequence and Fix the sentence of the level's table, for
# the other axes that sentence without its examples and its words to the rater. `sentence`: the report gives one sentence of fact after the
# level. `rules`: a rules file may test the axis. `says`: what the axis tells the reader, for the sentence that the
# page writes about an axis that the rules in use do not test.
AXES = [
    # Consequence has two scales, and a finding is on exactly one: `groups` lists them with their levels. The scale
    # of a finding's level is the finding's kind (Code or Prose).
    {"name": "Consequence", "states": "the worst outcome", "sentence": True, "rules": True, "groups": [
        ("Code", [
            ("Severe", "Data that the product is trusted with is lost, corrupted, or shown to someone who must not "
                       "see it; a security boundary fails; or the service is down for its users. The harm is done "
                       "before anyone sees it, or it cannot be undone by correcting an input."),
            ("Wrong", "A feature gives a wrong result or fails."),
            ("Fragile", "Nothing is wrong today, and a later change can break the behavior without anyone noticing: "
                        "no test pins it, a guard holds only by convention."),
            ("Friction", "The code costs more to read, change, test or run than it needs to, and no result is "
                         "wrong.")]),
        ("Prose", [
            ("False", "Formal documentation is false or misleading: it states or implies something the code does "
                      "not do, or leaves out a fact so that a reader acts wrongly. A reader acts on it, and wastes "
                      "the time until they find out."),
            ("Unclear", "Formal documentation is true, and has a clarity finding by the clear-communication skill: "
                        "it can be read two ways, or the reader cannot tell what is meant."),
            ("Untidy", "Any other fault in a text: false or misleading comments, names and descriptions inside test "
                       "code; out-of-date descriptions of merged PRs; style, wrapping and redundancy in text that "
                       "is true.")])]},
    # `grid`: the levels that are columns of the grid, which describe a supported state that is known to occur.
    # `question_only`: the level that only an Open Question may have.
    {"name": "Reached", "states": "the condition under which the outcome happens", "sentence": True, "rules": True,
     "grid": ("Always", "Common", "Rare"), "question_only": "Unknown",
     "levels": [
        ("Always", "No condition is needed: every use of the changed path, or every reader of the text."),
        ("Common", "A condition is needed that normal use produces as a matter of course."),
        ("Rare", "A condition is needed that normal use does not produce as a matter of course: a particular "
                 "configuration, order of steps, timing, or a failure."),
        ("Unsupported", "A state that the product does not support."),
        ("Unknown", "The review could not find out whether the state occurs.")]},
    {"name": "Fix", "states": "the smallest correction", "says": "how large the correction is", "sentence": True,
     "rules": True, "levels": [
        ("Line", "A few lines, with no new logic: a corrected sentence, a changed condition, a renamed thing, even "
                 "in several files."),
        ("Local", "New or changed logic inside one unit (a function, a namespace, a module), with its tests."),
        ("Design", "A change to a contract, a stored format or a structure, or to several units together.")]},
    {"name": "Evidence", "states": "how the review knows", "says": "whether the claim is proven", "sentence": False,
     "rules": False, "levels": [
        ("Test fails", "A repository test asserts the correct behavior and fails on the reviewed commit."),
        ("Gap test", "A repository test passes on the reviewed commit and fails with the step it pins removed."),
        ("Probe run", "Code that is not a repository test ran and showed the behavior."),
        ("Code reading", "Traced in the code, or read in the text, and not run, because a run is impossible; the "
                         "finding says why.")]},
    {"name": "Change", "states": "how the reviewed commit compares with the base commit", "sentence": False,
     "rules": True, "levels": [
        ("NEW", "The thing at fault did not exist at the base commit, or the problem does not occur there."),
        ("WORSE", "The thing at fault existed at the base commit with the same problem, and the change makes it more "
                  "frequent, more severe, or reachable by more routes."),
        ("SAME", "The problem occurs at the base commit in the same way."),
        ("BETTER", "The problem occurs at the base commit in a wider form, and the change narrows it; never a flaw "
                   "in what the change adds.")]},
]
for _axis in AXES:
    if "groups" in _axis:
        _axis["levels"] = [level for _, levels in _axis["groups"] for level in levels]
AXIS = {a["name"]: a for a in AXES}
# The meaning of each Change class in the report's Terms table: the full definition of references/classification.md,
# "Evidence and Change". The levels of AXES carry the short form, which the chips show.
CHANGE_TERMS = {
    "NEW": "The thing at fault did not exist at the base commit, or it existed and the problem does not occur there. A "
           "flaw in something that the change adds is NEW: a feature that does not do what it is meant to do, a guard "
           "with a hole, a guarantee that the change states and does not keep. This holds even when the product was "
           "worse off without the thing: compare the problem at the two commits, never the product with and without "
           "the feature.",
    "WORSE": "The thing at fault existed at the base commit with the same problem, and the change makes the problem "
             "more frequent, more severe, or reachable by more routes.",
    "SAME": "The thing at fault existed at the base commit, and the problem occurs there in the same way.",
    "BETTER": "The thing at fault existed at the base commit with the problem in a wider form, and the change narrows "
              "the problem without removing it. BETTER is never the class of a flaw in what the change adds.",
}
# The name that the page gives to the scale of a finding's Consequence level.
KIND = "Kind"
AXIS_NAMES = [a["name"] for a in AXES]
RATED_AXES = [a["name"] for a in AXES if a["sentence"]]
RULE_AXES = [a["name"] for a in AXES if a["rules"]]
# What the change under review is for: a fact about the whole review, which the config gives as `purpose`. The page
# shows it beside the rules, and an adjustment of the priority rules may test it.
PURPOSES = ("feature", "fix", "refactor")
# The grid: one axis as rows, and the `grid` levels of another as columns.
GRID_ROWS, GRID_COLS = "Consequence", "Reached"
# The Evidence values of a finding that has no axes, with the meaning of each.
NO_AXES_EVIDENCE = {
    "Settled": "The owner has chosen the behavior, and the review agrees with the choice; the finding says who chose "
               "what.",
    "Disproven": "A run showed that the suspected problem does not occur.",
}
# The bullets of the label mode, which the axes mode refuses.
OLD_KEYS = ("Severity", "Status", "Base")
OPEN_QUESTION, MERGE_ORDER = "Open Question", "Merge Order"
# The two bracketed labels of the axes mode. A finding with either has no priority.
BRACKET_LABELS = {
    OPEN_QUESTION: {"key": "oq", "cls": "eye",
                    "meaning": "Nobody yet knows whether the current behavior is acceptable; the review cannot "
                               "answer the question, and a person must."},
    MERGE_ORDER: {"key": "mo", "cls": "mo",
                  "meaning": "The code is right on its own PR and fails once another PR is merged under it. The PR "
                             "that merges second corrects it."},
}
# The colour slots of the priority levels, by position; levels after the fourth share the last slot.
PRIORITY_SLOTS = ("rqd", "req", "opt", "nit")
RATINGS = ("<!-- ratings:begin -->", "<!-- ratings:end -->")
DOC_HEAD = '<!doctype html>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'


def fail(msg):
    raise SystemExit(f"build: {msg}")


def lang_of(path):
    return LANG.get(Path(path).suffix, "plaintext")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def file_ns(repo, path):
    # a proposal patch can create a file that the worktree does not have yet
    if not path.endswith((".clj", ".cljc", ".cljs")) or not (Path(repo) / path).exists():
        return None
    head = (Path(repo) / path).read_text().split("\n", 4)
    m = re.search(r"\(ns\s+(?:\^[^\s]+\s+)?([\w.\-]+)", "\n".join(head))
    return m.group(1) if m else None


def test_names(code):
    return ([m.group(2) for m in DEF_RE.finditer(code) if m.group(1) == "deftest"] + IT_RE.findall(code))


def all_names(code):
    return [m.group(2) for m in DEF_RE.finditer(code)] + IT_RE.findall(code)


def blocks_for(diff_text):
    """The added code of one file's diff: pure additions as plain code, hunks that change lines as diffs."""
    blocks = []
    for h in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@.*?\n(.*?)(?=^@@ |\Z)", diff_text, re.M | re.S):
        start, body = int(h.group(1)), h.group(2).rstrip("\n").split("\n")
        if any(l.startswith("-") for l in body):
            # a hunk can change a test and add new ones after it; the added lines carry their names
            added = "\n".join(l[1:] for l in body if l.startswith("+"))
            blocks.append({"kind": "diff", "line": start, "code": "\n".join(body), "names": all_names(added)})
            continue
        line, run, run_start = start, [], None
        for l in body + [" "]:
            if l.startswith("+"):
                if run_start is None:
                    run_start = line
                run.append(l[1:])
            else:
                if run:
                    code = "\n".join(run).strip("\n")
                    kind = "requires" if all(REQUIRE_RE.match(x) for x in run if x.strip()) else "add"
                    blocks.append({"kind": kind, "line": run_start, "code": code, "names": all_names(code)})
                run, run_start = [], None
            line += 1
    return blocks


def check_text(name, text, forbidden):
    for f in forbidden:
        if f in text:
            fail(f"{name} contains {f!r}; replace it with a commit reference, a link, or an included evidence file")


def places_of(value, f, path="data"):
    """The paths, in the page's data, of each text that holds `f`."""
    if isinstance(value, str):
        return [path] if f in value else []
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in places_of(v, f, f"{path}.{k}")]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in places_of(v, f, f"{path}[{i}]")]
    return []


def check_output(name, text, payload, forbidden):
    """Fails when a file that the build writes holds a string of `forbidden`, as check_text does for an input. The
    checks of the inputs do not cover the text that the build adds or computes."""
    for f in forbidden:
        places = places_of(payload, f)
        if places:
            where = ", ".join(places[:5]) + (", ..." if len(places) > 5 else "")
        elif f in text:
            where = f"line {text[:text.index(f)].count(chr(10)) + 1}"
        else:
            continue
        fail(f"{name} contains {f!r} ({where}); remove it from the input that gives that part of the page")


def load_doc_view(base, view, forbidden):
    items = []
    for it in view["items"]:
        text = (base / it["file"]).read_text()
        check_text(it["file"], text, forbidden)
        doc = {"id": it["id"], "nav": it["nav"], "summary": it["summary"], "md": text, "evidence": [], "excluded": []}
        if "short" in it:
            doc["short"] = it["short"]
        if "fold_sections" in it:
            if not isinstance(it["fold_sections"], bool):
                fail(f"{it['id']}: fold_sections must be true or false")
            doc["foldSections"] = it["fold_sections"]
        if it.get("diagrams"):
            doc["diagrams"] = load_doc_diagrams(base / it["diagrams"], f"{view['key']}-{it['id']}", it["id"], text)
        ev_dir = base / it.get("evidence_dir", "")
        for f in it.get("evidence", []):
            p = ev_dir / f
            if not p.exists():
                fail(f"{it['id']}: evidence file {p} is missing")
            code = p.read_text().rstrip()
            check_text(f"{it['id']}: evidence file {f}", code, forbidden)
            doc["evidence"].append({"name": f, "lang": lang_of(f), "code": code})
        for name, cmd in it.get("excluded", {}).items():
            if f"`{name}`" not in text:
                fail(f"{it['id']}: excluded file {name} is never cited")
            doc["excluded"].append({"name": name, "cmd": cmd})
        items.append(doc)
    out = {"key": view["key"], "tab": view["tab"], "title": view["title"], "intro": view["intro"], "items": items}
    # The number beside the tab: the view's own count when it gives one (a test view of doc pages counts its tests),
    # otherwise the pages.
    if "count" in view:
        if "count_title" not in view:
            fail(f"view {view['key']}: count needs count_title, the hover text that says what is counted")
        out["count"], out["countTitle"] = str(view["count"]), view["count_title"]
    if view.get("placement"):
        out["placement"] = view["placement"]
    return out


def untracked_diff(repo, path):
    """The diff that adds the whole of `path`, when git does not track the file; otherwise "". `git diff <commit>`
    leaves out a file that was never added, and a review adds its new test files without staging them."""
    if not (Path(repo) / path).is_file():
        return ""
    if git(repo, "ls-files", "--", path).strip():
        return ""
    # --no-index compares two files outside the index; it exits with 1 when they differ.
    r = subprocess.run(["git", "-C", str(repo), "diff", "--no-index", "--", "/dev/null", path],
                       capture_output=True, text=True)
    if r.returncode not in (0, 1):
        fail(f"cannot read the untracked file {path}: {r.stderr.strip()}")
    return r.stdout


def load_code_view(base, view, repo, against):
    items, names, patch_parts = [], [], []
    for f in view["files"]:
        path = f["path"]
        diff = git(repo, "diff", against, "--", path)
        if not diff.strip():
            diff = untracked_diff(repo, path)
        if not diff.strip():
            fail(f"no changes in {path} against {against}")
        patch_parts.append(diff)
        is_new = "\nnew file mode" in diff[:400]
        blocks = blocks_for(diff)
        items.append({"id": f["id"], "nav": f["nav"], "path": path, "ns": file_ns(repo, path), "lang": lang_of(path),
                      "isNew": is_new, "blocks": blocks})
        for b in blocks:
            code = b["code"]
            if b["kind"] == "diff":
                code = "\n".join(l[1:] for l in code.split("\n") if l.startswith("+"))
            for n in test_names(code):
                names.append({"name": n, "doc": f["id"]})
    # The whole patch belongs to the view, not to a page of it: a button in the view's header copies it.
    return {"key": view["key"], "tab": view["tab"], "title": view["title"], "intro": view["intro"], "kind": "code",
            "items": items, "patch": "".join(patch_parts), "applyCmd": "git apply review-tests.patch",
            "count": str(len(names)),
            "countTitle": f"{len(names)} tests the review added, in {len(items)} files"}, names


def load_proposal_view(base, view, repo, forbidden):
    """A view of source changes the review proposes but did not apply. Each proposal is a patch file, which must apply
    to the review worktree; the page shows each changed file as code and the whole patch with an apply command."""
    items = []
    for p in view["proposals"]:
        patch_path = base / p["patch"]
        if not patch_path.exists():
            fail(f"proposal {p['id']}: patch {patch_path} is missing")
        patch = patch_path.read_text()
        check_text(p["patch"], patch, forbidden)
        r = subprocess.run(["git", "-C", str(repo), "apply", "--check", str(patch_path)], capture_output=True, text=True)
        if r.returncode != 0:
            fail(f"proposal {p['id']}: patch does not apply to the review worktree: {r.stderr.strip()}")
        out_name = p.get("patch_out", Path(p["patch"]).name)
        for m in re.finditer(r"^diff --git a/(\S+) b/\S+\n.*?(?=^diff --git |\Z)", patch, re.M | re.S):
            path = m.group(1)
            items.append({"id": f"{p['id']}-{len(items) + 1}", "short": "file", "nav": f"{p['nav']}: {Path(path).name}", "path": path,
                          "ns": file_ns(repo, path), "lang": lang_of(path), "isNew": False,
                          "blocks": blocks_for(m.group(0)), "findings": p.get("findings", [])})
        items.append({"id": p["id"], "short": "patch", "nav": f"{p['nav']}: the patch", "patch": patch,
                      "tag": "PROPOSED CHANGE AS ONE PATCH", "applyCmd": f"git apply {out_name}",
                      "summary": p["summary"], "findings": p.get("findings", []), "out": out_name})
    return {"key": view["key"], "tab": view["tab"], "title": view["title"], "intro": view["intro"], "kind": "proposal",
            "items": items}


def render_reladraw(source, key):
    """One reladraw source as two inline SVGs, light and dark, ids prefixed by `key` (diagrams/reladraw_themes.py)."""
    try:
        return reladraw_themes.render(source, re.sub(r"[^A-Za-z0-9_-]", "-", key))
    except reladraw_themes.RenderError as e:
        fail(str(e))


def render_figure(fig, caption, key):
    """`{svg, caption, source}` for one fig: reladraw source text, or a function that returns a diagrams_lib D."""
    return {"svg": render_reladraw(fig, key) if isinstance(fig, str) else fig().svg(), "caption": caption,
            "source": fig if isinstance(fig, str) else None}


def render_diagram_module(path, prefix):
    """`{key: [{svg, caption, source, fix?}]}` from the module at `path`, which defines
    `DIAGRAMS = {key: [(fig, caption)]}`. An entry may add a third element, `{"fix": fig, "fix_caption": text}`: the
    same mechanism with the fix drawn in green, which the page shows behind a Problem | Fix switch.
    `prefix` keeps SVG ids unique across modules."""
    spec = importlib.util.spec_from_file_location(f"review_diagrams_{prefix}".replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = {}
    for key, figs in mod.DIAGRAMS.items():
        out[str(key)] = []
        for i, entry in enumerate(figs):
            if len(entry) not in (2, 3):
                fail(f"diagram {key}[{i}]: an entry is (fig, caption) or (fig, caption, {{\"fix\": ..., \"fix_caption\": ...}})")
            fig_id = f"rd{prefix}{key}-{i}".replace(".", "-")
            dg = render_figure(entry[0], entry[1], fig_id)
            if len(entry) == 3:
                opts = entry[2]
                if set(opts) != {"fix", "fix_caption"} or not str(opts["fix_caption"]).strip():
                    fail(f"diagram {key}[{i}]: the third element needs exactly the keys fix and fix_caption")
                dg["fix"] = render_figure(opts["fix"], opts["fix_caption"], fig_id + "-fix")
            out[str(key)].append(dg)
    return out


def load_diagrams(base, cfg):
    """The final report's diagrams, keyed by section number. Prefer reladraw; use D when reladraw cannot say the
    arrangement."""
    if not cfg.get("diagrams"):
        return {}
    return render_diagram_module(base / cfg["diagrams"], "")


DIAGRAM_SLOT_RE = re.compile(r"^\[\[diagram:([\w.\-]+)\]\]$", re.M)


def load_doc_diagrams(path, prefix, doc_id, md):
    """A document's own diagrams. Its Markdown places each with a line `[[diagram:<key>]]`; every key needs exactly
    one such line, and every line a key."""
    if not path.exists():
        fail(f"{doc_id}: diagrams module {path.name} is missing")
    figs = render_diagram_module(path, prefix)
    slots = DIAGRAM_SLOT_RE.findall(md)
    for k in figs:
        if slots.count(k) != 1:
            fail(f"{doc_id}: diagram {k} needs exactly one [[diagram:{k}]] line, found {slots.count(k)}")
    for k in slots:
        if k not in figs:
            fail(f"{doc_id}: [[diagram:{k}]] names no diagram in {path.name}")
    return figs


def site_dir(base, cfg):
    """The output folder of the folder layout, emptied. The build removes only a folder that holds a page it wrote."""
    out = base / cfg.get("out_dir", "site")
    if out.resolve() in (base.resolve(), *base.resolve().parents):
        fail(f"out_dir {out} is the workspace or a folder that holds it")
    if out.exists():
        page = out / "index.html"
        if not (page.exists() and '<script id="docs"' in page.read_text()):
            fail(f"{out} exists and holds no page that this build wrote; remove it or choose another out_dir")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    return out


def axes_mode(cfg):
    """True unless the config gives `labels`. A config with `labels` is read in the label mode."""
    return "labels" not in cfg


def load_vocabulary(cfg):
    """The finding vocabulary of the page, from the config: `status_notes`, `review_kind` and `failing_status` in both
    modes; `labels`, `glance_labels` and `first_key` in the label mode. In the axes mode the labels are the priority
    levels, which main() adds, and the first bullet that the page reads is Evidence."""
    if axes_mode(cfg):
        for k in ("glance_labels", "first_key"):
            if k in cfg:
                fail(f"{k} belongs to the label mode, and this config gives no labels; remove {k}, or give labels "
                     f"for a review that uses its own labels in place of the axes")
        return {"labels": [], "glanceLabels": [], "firstKey": "Evidence", **common_vocabulary(cfg)}
    if "priority_rules" in cfg:
        fail("priority_rules belongs to the axes mode, and this config gives labels; remove one of the two")
    labels = cfg["labels"]
    if not isinstance(labels, list) or not labels:
        fail("labels must be a non-empty list of {\"name\", \"cls\"}")
    for l in labels:
        if not isinstance(l, dict) or not LABEL_NAME_RE.match(str(l.get("name", ""))):
            fail(f"label {l!r} needs a name of letters, digits, spaces and hyphens")
        if l.get("cls") not in LABEL_SLOTS:
            fail(f"label {l['name']!r} has cls {l.get('cls')!r}; use one of {', '.join(LABEL_SLOTS)}")
    for k in ("name", "cls"):
        values = [l[k] for l in labels]
        if len(set(values)) != len(values):
            fail(f"two labels have the same {k}")
    cls_of = {l["name"]: l["cls"] for l in labels}
    glance = cfg.get("glance_labels", [n for n in DEFAULT_GLANCE if n in cls_of] or [l["name"] for l in labels[:2]])
    for name in glance:
        if name not in cls_of:
            fail(f"glance_labels names {name!r}, which is not a label")
    first_key = cfg.get("first_key", "Severity")
    if not isinstance(first_key, str) or not first_key or ":" in first_key or "*" in first_key:
        fail(f"first_key {first_key!r} must be a word, without ':' or '*'")
    return {"labels": [{"name": l["name"], "cls": l["cls"]} for l in labels],
            "glanceLabels": [cls_of[n] for n in glance], "firstKey": first_key, **common_vocabulary(cfg)}


def common_vocabulary(cfg):
    notes = cfg.get("status_notes", {})
    if not isinstance(notes, dict):
        fail("status_notes must map a status to its explanation")
    kind = cfg.get("review_kind", "Code review")
    if not isinstance(kind, str) or not kind.strip():
        fail("review_kind must be a non-empty string, such as \"Contract review\"")
    failing = cfg.get("failing_status", "Test fails")
    if not isinstance(failing, str) or not failing.strip():
        fail("failing_status must be a non-empty string, such as \"Confirmed\"")
    return {"statusNotes": notes, "reviewKind": kind, "failingStatus": failing}


# ---------------------------------------------------------------- priority rules ----------------------------------
def axis_levels(axis):
    return [name for name, _ in AXIS[axis]["levels"]]


def level_group(axis, level):
    """The group of `level` on an axis that has groups (Consequence: "Code" or "Prose"); None otherwise."""
    for group, levels in AXIS[axis].get("groups", []):
        if any(name == level for name, _ in levels):
            return group
    return None


def load_rules(path):
    """The priority rules of the file at `path`, checked. The file is an object with:

    - `levels`: the priority levels, from the highest.
    - `grid`: `{<Consequence>: {<Reached>: <level>}}`, the base rank, for every level of Consequence and every level
      of Reached that is a column of the grid.
    - `outside`: `{<Reached>: <level>}` for the levels of Reached that are not columns (Unsupported); such a finding
      gets that level with no adjustment. The level that only an Open Question has (Unknown) gets no priority.
    - `adjustments`: a list; each has `text` (the sentence that the page shows), `when` and optionally `unless` (each
      maps an input to the values it accepts), `shift` (1: one level up; -1: one level down), and optionally
      `base_in` (the base ranks that it applies to). The inputs are Consequence, Reached, Fix, Change and `purpose`.

    Evidence tells whether a claim is proven and never changes the priority, so a condition on it is refused."""
    path = Path(path)
    name = path.name

    def bad(msg):
        fail(f"priority rules {name}: {msg}")

    try:
        data = json.loads(path.read_text())
    except OSError as e:
        bad(f"cannot read the file: {e}")
    except ValueError as e:
        bad(f"not valid JSON: {e}")
    keys = {"about", "levels", "grid", "outside", "adjustments"}
    if not isinstance(data, dict) or set(data) - keys or not {"levels", "grid"} <= set(data):
        bad("the file is an object with the keys levels, grid, outside and adjustments (and an optional about)")
    levels = data["levels"]
    if not isinstance(levels, list) or not levels or len(set(map(str, levels))) != len(levels):
        bad("levels must be a non-empty list of different names")
    for lv in levels:
        if not isinstance(lv, str) or not LABEL_NAME_RE.match(lv):
            bad(f"level {lv!r} needs a name of letters, digits, spaces and hyphens")
        if lv in BRACKET_LABELS:
            bad(f"{lv!r} is a label of the report and cannot be a priority level")

    def level(value, where):
        if value not in levels:
            bad(f"{where} gives the level {value!r}, which is not in levels ({', '.join(levels)})")
        return value

    rows, cols = axis_levels(GRID_ROWS), list(AXIS[GRID_COLS]["grid"])
    grid = data["grid"]
    if not isinstance(grid, dict) or set(grid) != set(rows):
        bad(f"grid needs one entry for each level of {GRID_ROWS} ({', '.join(rows)}), and nothing else")
    for row in rows:
        if not isinstance(grid[row], dict) or set(grid[row]) != set(cols):
            bad(f"grid, {row}: needs one level for each of {', '.join(cols)}, and nothing else")
        for col in cols:
            level(grid[row][col], f"grid, {row}, {col}")
    # Every level of the column axis is in the grid, or in `outside`, or belongs to an Open Question alone.
    rest = [lv for lv in axis_levels(GRID_COLS) if lv not in cols and lv != AXIS[GRID_COLS].get("question_only")]
    outside = data.get("outside", {})
    if not isinstance(outside, dict) or set(outside) != set(rest):
        bad(f"outside needs one level for each of {', '.join(rest)}, and nothing else")
    for k in rest:
        level(outside[k], f"outside, {k}")

    def condition(cond, where):
        if not isinstance(cond, dict):
            bad(f"{where} must be an object that maps an input to a list of values")
        for key, accepted in cond.items():
            if key == "Evidence":
                bad(f"{where} puts a condition on Evidence. Evidence tells whether the claim is proven and never "
                    f"changes the priority; remove the condition")
            if key not in RULE_AXES and key != "purpose":
                bad(f"{where} names the input {key!r}; use one of {', '.join(RULE_AXES)}, purpose")
            known = list(PURPOSES) if key == "purpose" else axis_levels(key)
            if not isinstance(accepted, list) or not accepted:
                bad(f"{where}: {key} needs a non-empty list of values")
            for v in accepted:
                if v not in known:
                    bad(f"{where}: {key} has no value {v!r}; use one of {', '.join(known)}")
        return {k: list(cond[k]) for k in RULE_AXES + ["purpose"] if k in cond}

    adjustments = []
    raw = data.get("adjustments", [])
    if not isinstance(raw, list):
        bad("adjustments must be a list")
    for i, a in enumerate(raw, 1):
        where = f"adjustment {i}"
        if not isinstance(a, dict) or set(a) - {"text", "when", "unless", "shift", "base_in"}:
            bad(f"{where} is an object with the keys text, when, unless, shift and base_in")
        if not isinstance(a.get("text"), str) or not a["text"].strip():
            bad(f"{where} needs a text: the sentence that the page shows for it")
        if a.get("shift") not in (1, -1) or isinstance(a.get("shift"), bool):
            bad(f"{where}: shift must be 1 (one level up) or -1 (one level down)")
        if not a.get("when"):
            bad(f"{where} needs a when with at least one input")
        base_in = a.get("base_in")
        if base_in is not None:
            if not isinstance(base_in, list) or not base_in:
                bad(f"{where}: base_in needs a non-empty list of levels")
            for lv in base_in:
                level(lv, f"{where}, base_in")
        adjustments.append({"text": a["text"].strip(), "when": condition(a["when"], f"{where}, when"),
                            "unless": condition(a.get("unless", {}), f"{where}, unless"), "shift": a["shift"],
                            "base_in": list(base_in) if base_in else None})
    return {"levels": list(levels), "grid": {r: {c: grid[r][c] for c in cols} for r in rows},
            "outside": {k: outside[k] for k in rest}, "adjustments": adjustments}


def rule_inputs(rules):
    """The axes that the rules test, in the order of the axes: the two axes of the grid, and every axis that an
    adjustment names. The page says that the priority is computed from these, and that the other axes do not change
    it."""
    named = {GRID_ROWS, GRID_COLS}
    for a in rules["adjustments"]:
        named |= set(a["when"]) | set(a["unless"])
    return [name for name in AXIS_NAMES if name in named]


def condition_holds(cond, values):
    """True when every input that `cond` names has one of the values that it accepts. `values` maps each axis, and
    "purpose", to the finding's value or None; an input without a value meets no condition."""
    return all(values.get(key) in accepted for key, accepted in cond.items())


def condition_text(cond, verb=" "):
    """"Change BETTER, purpose fix" for a condition; with verb " is ", "Consequence is Severe"."""
    return ", ".join(f"{key}{verb}{' or '.join(accepted)}" for key, accepted in cond.items())


def compute_priority(rules, levels, purpose=None):
    """`(priority, base rank, how)` for a finding with the axis levels `levels`, `{axis: level}`, in a review whose
    change has the purpose `purpose`. The base rank comes from the grid. Each adjustment that applies shifts it by
    one level; an adjustment with `base_in` is tested against the base rank, not against the result of another
    adjustment. The shifts are added, and the result is kept between the lowest and the highest level. `how` is the
    sentence that says so for this finding, which the page shows. A level of Reached outside the grid gives its own
    priority, with no base rank and no adjustment."""
    names = rules["levels"]
    row, col = levels[GRID_ROWS], levels[GRID_COLS]
    if col in rules["outside"]:
        return rules["outside"][col], None, f"{GRID_COLS} {col}: {rules['outside'][col]}, with no adjustment."
    base = rules["grid"][row][col]
    values = {**levels, "purpose": purpose}
    shift, parts = 0, []
    for a in rules["adjustments"]:
        if not condition_holds(a["when"], values):
            continue
        name = condition_text(a["when"])
        if a["unless"] and condition_holds(a["unless"], values):
            parts.append(f"{name}: no change ({condition_text(a['unless'], ' is ')}).")
        elif a["base_in"] and base not in a["base_in"]:
            parts.append(f"{name}: no change (the base rank is {base}).")
        else:
            shift += a["shift"]
            parts.append(f"{name}: one level {'up' if a['shift'] > 0 else 'down'}.")
    at = names.index(base) - shift
    final = names[max(0, min(len(names) - 1, at))]
    if not parts:
        return final, base, f"{row}, {col}: {base}. No adjustment applies."
    end = f"{final}, the {'highest' if at < 0 else 'lowest'} level." if not 0 <= at < len(names) else f"{final}."
    return final, base, f"{row}, {col}: {base}. {' '.join(parts)} {end}"


# ---------------------------------------------------------------- the findings of the axes mode -------------------
SECTION_HEAD_RE = re.compile(r"^(#{2,3})\s+(\d{1,2}(?:\.\d{1,2})?)\.?\s+(.*)$")
HEAD_LABEL_RE = re.compile(r"^\[([^\]]+)\]\s*(.*)$")
BULLET_KEY_RE = re.compile(r"^- \*\*([^*]+?):\*\*\s*")


def report_sections(report):
    """The numbered `##` and `###` headings of the report, in order: dicts with num, depth (2 or 3), label (the text
    of a bracket at the start of the title, or None), title, and lines (the text under the heading, up to the next
    heading of level 1 to 3)."""
    out, cur, in_fence = [], None, False
    for line in report.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence and re.match(r"^#{1,3} ", line):
            m, cur = SECTION_HEAD_RE.match(line), None
            if m:
                lm = HEAD_LABEL_RE.match(m.group(3).strip())
                cur = {"num": m.group(2), "depth": len(m.group(1)), "label": lm.group(1).strip() if lm else None,
                       "title": (lm.group(2) if lm else m.group(3)).strip(), "lines": []}
                out.append(cur)
            continue
        if cur is not None:
            cur["lines"].append(line)
    return out


def finding_sections(report):
    """The sections that can be findings, as the page reads them: from Section 2 on, every `###` section, and every
    `##` section that has no `###` section under it."""
    secs = report_sections(report)
    out = []
    for i, s in enumerate(secs):
        if int(s["num"].split(".")[0]) < 2:
            continue
        nxt = secs[i + 1] if i + 1 < len(secs) else None
        if s["depth"] == 3 or not (nxt and nxt["depth"] == 3):
            out.append(s)
    return out


def top_bullets(lines):
    """The top-level bullets of a section: `[(key, text)]`, the key without its colon ("" for a bullet with no bold
    key), the text after the key with its continuation lines. A line that is not indented and follows a blank line
    ends the bullet before it."""
    items, in_fence, blank, open_ = [], False, False, False
    for line in lines:
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and line.startswith("- "):
            m = BULLET_KEY_RE.match(line)
            items.append([m.group(1).strip() if m else "", line[m.end():] if m else line[2:]])
            open_ = True
        elif not line.strip():
            blank = True
            continue
        elif open_ and (in_fence or line[:1] in " \t" or not blank):
            items[-1][1] += "\n" + line
        else:
            open_ = False
        blank = False
    return [(k, t.strip()) for k, t in items]


def one_line(text):
    return re.sub(r"\s+", " ", text).strip()


def level_and_sentence(text):
    """("Severe", "The run overwrites the table.") from the text of a bullet `Severe. The run overwrites the table.`"""
    m = re.match(r"^([^.]*)\.\s*(.*)$", one_line(text))
    return (m.group(1).strip(), m.group(2).strip()) if m else (one_line(text), "")


def rate_findings(report, rules, purpose=None):
    """The findings of a report in the axes mode: `(ratings, plain)`. `ratings` maps a finding number to its axes and
    priority; `plain` lists the numbers of the sections that carry no axes (Settled, disproven, information).
    `purpose` is what the change under review is for (the config's `purpose`). The build stops, with a message that
    names the finding, on any bullet that it cannot read as the format says."""
    ratings, plain = {}, []
    for s in finding_sections(report):
        num, label = s["num"], s["label"]
        title = s["title"] if len(s["title"]) <= 70 else s["title"][:67] + "..."
        where = f'Section {num} ("{title}")'
        if label is not None and label not in BRACKET_LABELS:
            fail(f"{where}: the heading carries the label [{label}]. In the axes format only [{OPEN_QUESTION}] and "
                 f"[{MERGE_ORDER}] are labels; a finding carries its axes in its first bullets, and the build "
                 f"computes its priority (give labels in the config for a review that uses its own labels)")
        bullets = top_bullets(s["lines"])
        for old in OLD_KEYS:
            if any(k == old or f"**{old}:**" in t for k, t in bullets):
                fail(f"{where}: a **{old}:** bullet belongs to the label format. In the axes format a finding has "
                     f"**Consequence:**, **Reached:**, **Fix:** and `**Evidence:** <value>. **Change:** <value>.`")
        got = {}
        for k, t in bullets:
            if k in AXIS_NAMES or k == "Priority":
                if k in got:
                    fail(f"{where}: two **{k}:** bullets; a finding has one")
                got[k] = t
        if "Evidence" in got:
            m = re.fullmatch(r"([^.*]+)\.(?:\s*\*\*Change:\*\*\s*([^.*]+)\.)?", one_line(got["Evidence"]))
            if not m:
                fail(f"{where}: the Evidence bullet must read `**Evidence:** <value>.`, or `**Evidence:** <value>. "
                     f"**Change:** <value>.`, with nothing else in it")
            got["Evidence"] = m.group(1).strip()
            if m.group(2):
                if "Change" in got:
                    fail(f"{where}: two **Change:** values; a finding has one")
                got["Change"] = m.group(2).strip() + "."
        if "Change" in got:
            m = re.fullmatch(r"([^.*]+)\.", one_line(got["Change"]))
            if not m:
                fail(f"{where}: Change must read `**Change:** <value>.`, with nothing else after it")
            got["Change"] = m.group(1).strip()
        if label is None and got.get("Evidence") in NO_AXES_EVIDENCE:
            extra = [k for k in got if k != "Evidence"]
            if extra:
                fail(f"{where}: a finding with Evidence {got['Evidence']} has no axes and no priority; remove its "
                     f"{', '.join('**' + k + ':**' for k in extra)} bullet(s)")
            plain.append(num)
            continue
        if label is None and not got:
            if any(k == "Problem" for k, _ in bullets):
                fail(f"{where}: the section has a **Problem:** bullet and no axes. A finding needs **Consequence:**, "
                     f"**Reached:**, **Fix:** and **Evidence:**; a finding that is settled or disproven needs "
                     f"`**Evidence:** Settled.` or `**Evidence:** Disproven.`")
            plain.append(num)
            continue
        # A finding with axes. An Open Question (a question about a fact of the context, for example) and a Merge
        # Order finding may leave out Consequence, Reached and Fix.
        needed = ["Evidence"] if label is not None else RATED_AXES + ["Evidence"]
        for axis in needed:
            if axis not in got:
                fail(f"{where}: the **{axis}:** bullet is missing")
        levels, facts = {a: None for a in AXIS_NAMES}, {}
        for axis in AXIS_NAMES:
            if axis not in got:
                continue
            level, sentence = level_and_sentence(got[axis]) if AXIS[axis]["sentence"] else (got[axis], "")
            if level not in axis_levels(axis):
                hint = (f" (a finding with Evidence {level} carries no other axis)" if level in NO_AXES_EVIDENCE
                        else "")
                fail(f"{where}: {axis} has no level {level!r}; use one of {', '.join(axis_levels(axis))}{hint}")
            if AXIS[axis]["sentence"]:
                if not sentence:
                    fail(f"{where}: **{axis}:** {level} has no sentence. Write the fact after the level: "
                         f"`**{axis}:** {level}. <{AXIS[axis]['states']}, in one sentence>.`")
                facts[axis] = sentence
            levels[axis] = level
        for a in AXES:
            if a.get("question_only") and levels[a["name"]] == a["question_only"] and label != OPEN_QUESTION:
                fail(f"{where}: {a['name']} is {a['question_only']}, and the finding is not an Open Question. Find "
                     f"out whether the state occurs, or make the finding an [{OPEN_QUESTION}] that names who can "
                     f"answer")
        # The kind of the finding is the scale of its Consequence level; None when it gives no Consequence.
        r = {"label": None, "kind": level_group(GRID_ROWS, levels[GRID_ROWS]), "levels": levels, "facts": facts,
             "priority": None, "computed": None, "base": None, "how": None, "set": None}
        if label is not None:
            if "Priority" in got:
                fail(f"{where}: a finding labelled [{label}] has no priority; remove its **Priority:** bullet")
            r["label"] = BRACKET_LABELS[label]["key"]
        else:
            r["computed"], r["base"], r["how"] = compute_priority(rules, levels, purpose)
            r["priority"] = r["computed"]
            if "Priority" in got:
                level, note = level_and_sentence(got["Priority"])
                if level not in rules["levels"]:
                    fail(f"{where}: **Priority:** names the level {level!r}, which the priority rules do not have; "
                         f"use one of {', '.join(rules['levels'])}")
                if not note:
                    fail(f"{where}: **Priority:** {level} does not say who set it and why. Only a person sets a "
                         f"priority: `**Priority:** {level}. <who set it, and the reason>.`")
                r["priority"], r["set"] = level, note
            r["label"] = f"p{rules['levels'].index(r['priority'])}"
        ratings[num] = r
    return ratings, plain


def priority_labels(rules, ratings):
    """The labels of the page in the axes mode, in the order of its filters and its tally: Open Question, the priority
    levels, and Merge Order when a finding has it. Each has a key, which a finding's `label` names, and a colour
    slot."""
    oq, mo = BRACKET_LABELS[OPEN_QUESTION], BRACKET_LABELS[MERGE_ORDER]
    labels = [{"key": oq["key"], "name": OPEN_QUESTION, "cls": oq["cls"]}]
    labels += [{"key": f"p{i}", "name": lv, "cls": PRIORITY_SLOTS[min(i, len(PRIORITY_SLOTS) - 1)], "priority": True}
               for i, lv in enumerate(rules["levels"])]
    if any(r["label"] == mo["key"] for r in ratings.values()):
        labels.append({"key": mo["key"], "name": MERGE_ORDER, "cls": mo["cls"]})
    return labels


def rating_names(ratings):
    """`{finding number: name}` for the findings of the axes mode: the priority, or Open Question or Merge Order."""
    key_name = {v["key"]: k for k, v in BRACKET_LABELS.items()}
    return {n: r["priority"] or key_name[r["label"]] for n, r in ratings.items()}


def label_order(rules):
    """The names that a finding of the axes mode can be counted under, as the page orders them."""
    return [OPEN_QUESTION] + rules["levels"] + [MERGE_ORDER]


def axes_payload(rules, purpose=None):
    """What the page and the export need to show the axes and to explain the priority: the axes with their levels and
    meanings, the priority levels, the grid of base ranks, the levels outside the grid, the adjustments, the purpose
    of the change, and the two bracketed labels."""
    col = AXIS[GRID_COLS]
    return {
        "axes": [{"name": a["name"], "states": a["states"], "says": a.get("says", a["states"]),
                  "sentence": a["sentence"], "rules": a["rules"],
                  "groups": [g for g, _ in a.get("groups", [])],
                  "levels": [{"name": n, "meaning": m, "group": level_group(a["name"], n)} for n, m in a["levels"]]}
                 for a in AXES],
        "levels": rules["levels"], "inputs": rule_inputs(rules),
        # The kind of a finding: the group of its level on the row axis. The page filters by it.
        "kind": {"name": KIND, "axis": GRID_ROWS, "values": [g for g, _ in AXIS[GRID_ROWS].get("groups", [])]},
        "grid": {"rowAxis": GRID_ROWS, "colAxis": GRID_COLS, "rows": axis_levels(GRID_ROWS), "cols": list(col["grid"]),
                 "rowGroups": [{"name": g, "rows": [n for n, _ in lv]} for g, lv in AXIS[GRID_ROWS].get("groups", [])],
                 "cells": {f"{r}|{c}": rules["grid"][r][c] for r in axis_levels(GRID_ROWS) for c in col["grid"]}},
        "outside": rules["outside"], "questionOnly": col.get("question_only"),
        "adjustments": [a["text"] for a in rules["adjustments"]],
        "purpose": purpose,
        "brackets": {v["key"]: {"name": k, "meaning": v["meaning"]} for k, v in BRACKET_LABELS.items()},
    }


def check_ratings_block(report, rules, ratings, plain):
    """In the axes mode the report states its priorities only through the generated block of Section 1.3: it must
    exist and match the findings' axes."""
    import status
    a, b = RATINGS
    if report.count(a) != 1 or report.count(b) != 1:
        fail(f"the report needs one {a} ... {b} block in Section 1.3, which lists the findings by priority; place "
             "the two markers there and run assets/status.py review.json")
    current = report[report.index(a):report.index(b) + len(b)]
    if current.strip() != status.ratings_block(report, rules, ratings, plain).strip():
        fail("the report's ratings block does not match the findings' axes; run assets/status.py review.json")


def review_purpose(cfg):
    """The config's `purpose`: what the change under review is for, or None when the config does not say."""
    purpose = cfg.get("purpose")
    if purpose is not None and purpose not in PURPOSES:
        fail(f"purpose is {purpose!r}; use one of {', '.join(PURPOSES)}, or leave the key out")
    return purpose


def rules_path(cfg, base):
    return base / cfg["priority_rules"] if cfg.get("priority_rules") else ASSETS / "priority.json"


def test_bullet_names(report):
    """The test names that the report's `**Test:**` and `**Tests:**` bullets give: each entry in backticks, without
    its namespace. A backticked word anywhere else in the report is not a test name."""
    names = []
    for s in report_sections(report):
        for k, t in top_bullets(s["lines"]):
            if k in ("Test", "Tests"):
                names += [m.group(1) for m in re.finditer(r"`(?:[\w.\-]+/)?([a-z0-9\-]+-test)`", t)]
    return names


# The grades of a follow-up round, in the order of the status block, with the meanings of the table in
# references/follow-up-round.md.
GRADES = (
    ("OPEN", "The finding is still true at the new head. Its test still fails for the same reason, or the cited code "
             "still does what the finding says."),
    ("FIXED", "The finding is not true at the new head, because the code or the text changed, and the change removes "
              "the problem."),
    ("CHANGED", "The finding is not true as written at the new head, because the code changed (or the PR was closed), "
                "but the change does not simply fix it: the finding needs a new look. The sentence says what changed."),
    ("REFUTED", "The finding was not true at the reviewed commit either: its claim or its citation was wrong when "
                "written."),
    ("UNVERIFIABLE", "This round cannot decide. The sentence says what is missing: for example, the test no longer runs "
                     "because its setup broke."),
    ("DISMISSED", "Both sides agree not to fix it in the PRs under review: the owner moved it to a backlog or ruled it "
                  "unimportant, and the review accepts that. The sentence says who dismissed it and where it went. "
                  "Like FIXED, it counts as done."),
)
GRADE_WORDS = tuple(word for word, _ in GRADES)
# The Terms row of a follow-up round's two commits, from the terms of references/follow-up-round.md.
ROUND_TERM = ("Reviewed commit, new head",
              "Reviewed commit: the commit that the earlier round examined. New head: the commit that this round "
              "examines.")
REPORT_HEADING_RE = re.compile(r"^#{2,3}\s+(\d{1,2}(?:\.\d{1,2})?)\.?\s")
GRADE_RE = re.compile(r"^- \*\*At ([0-9a-f]{7,40}):\*\*\s*([A-Za-z]+)\b")
# any bullet that starts like a grade; one that GRADE_RE does not match would silently keep an older grade
AT_BULLET_RE = re.compile(r"^- \*\*At [^*]*[0-9a-f]{7,40}")


def load_grades(report):
    """`{finding number: {"grade", "grade_sha"}}` from the follow-up rounds' bullets `**At <sha>:** <GRADE>.`. A
    finding can have one bullet per round; the last one is its current grade. Empty for a report with no such bullet.
    The build stops on a bullet that starts as a grade and has another form, and on a grade in a disproven finding
    or in a Settled record of the axes mode."""
    grades, num, in_fence, disproven, settled = {}, None, False, set(), set()
    for line in report.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        h = REPORT_HEADING_RE.match(line)
        if h:
            num = h.group(1)
            continue
        if num and re.search(r"\*\*(?:Status|Evidence):\*\* Disproven\b", line):
            disproven.add(num)
        # a Settled record of the axes mode; the label mode's `**Status:** Settled` may carry a grade
        if num and re.match(r"- \*\*Evidence:\*\*\s+Settled\b", line):
            settled.add(num)
        m = GRADE_RE.match(line)
        if not m:
            if AT_BULLET_RE.match(line):
                fail(f"Section {num}: a grade bullet must read `- **At <sha>:** <GRADE>. <sentence>`, with nothing "
                     f"but the sha between `At` and the colon, and the colon inside the bold; put any note after "
                     f"the grade: {line.strip()[:120]!r}")
            continue
        sha, word = m.group(1), m.group(2)
        if word not in GRADE_WORDS:
            fail(f"Section {num}: unknown grade {word!r} at {sha}; use one of {', '.join(GRADE_WORDS)}")
        if num is None or num.split(".")[0] == "1":
            fail(f"a grade bullet at {sha} is outside a finding; put it under the finding's heading")
        grades[num] = {"grade": word, "grade_sha": sha}
    graded_disproven = sorted(disproven & set(grades))
    if graded_disproven:
        fail(f"Section(s) {', '.join(graded_disproven)}: a disproven finding has nothing to regrade, and its grade "
             f"would be counted with the live findings; remove its At bullets")
    graded_settled = sorted(settled & set(grades))
    if graded_settled:
        fail(f"Section(s) {', '.join(graded_settled)}: a Settled record takes no grade: the owner chose the behavior, "
             f"and the generated status leaves the record out; remove its At bullets")
    return grades


PR_BULLET_RE = re.compile(r"^- \*\*PR:\*\*\s+(#\d+|master)(?:\s+\(also ([^)]*)\))?")


def load_pr_tags(report):
    """`{finding number: {"primary": "#13", "also": ["#12"]}}` from each finding's bullet
    `**PR:** #<n> (also #<m>, ...)`, for a review of a stack of PRs. Empty when no finding has one; a finding with
    two such bullets fails the build."""
    tags, num, in_fence = {}, None, False
    for line in report.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        h = REPORT_HEADING_RE.match(line)
        if h:
            num = h.group(1)
            continue
        m = PR_BULLET_RE.match(line)
        if not m:
            if line.startswith("- **PR:**"):
                fail(f"Section {num}: a PR bullet must read `- **PR:** #<n> (also #<m>, ...)`: {line.strip()[:120]!r}")
            continue
        if num is None or num.split(".")[0] == "1" or num in tags:
            fail(f"Section {num}: a PR bullet must be under a finding's heading, once")
        also = [x.strip() for x in (m.group(2) or "").split(",") if x.strip()]
        bad = [x for x in also if not re.fullmatch(r"#\d+|master", x)]
        if bad:
            fail(f"Section {num}: the also list of a PR bullet names {bad}; write PRs as #<n>")
        tags[num] = {"primary": m.group(1), "also": also}
    return tags


def pr_tags_missing(report, pr_tags, ratings=None):
    """The numbers of the findings that need a `**PR:**` bullet and have none, in a report where some finding has
    one. In the label mode every `### N.M` heading from Section 2 on needs one. In the axes mode (`ratings` given)
    every finding needs one, which is every section that has a rating bullet: a finding with axes, an Open Question,
    a Merge Order finding, a Settled record and a disproven finding. A section of information needs none."""
    if ratings is None:
        import status
        return [n for n, _, _ in status.findings(report) if n not in pr_tags]
    return [s["num"] for s in finding_sections(report) if s["num"] not in pr_tags
            and (s["num"] in ratings or any(k == "Evidence" for k, _ in top_bullets(s["lines"])))]


GRADE_STATEMENT_RE = re.compile(r"\b(OPEN|FIXED|CHANGED|REFUTED|UNVERIFIABLE|DISMISSED|still open|is open|are open|"
                                r"is fixed|are fixed|was fixed|were fixed)\b")


# ---------------------------------------------------------------- standard text --------------------------------------
def standard_terms(grades):
    """The `(term, meaning)` rows that the build adds to the report's Terms table in the axes mode: each Evidence value
    and each Change class, with the meanings of AXES, NO_AXES_EVIDENCE and CHANGE_TERMS, and, when the report has
    grades, the two commits of a round and each grade."""
    def low(s):
        return s[0].lower() + s[1:]
    rows = [(v, "Evidence: " + low(m)) for v, m in AXIS["Evidence"]["levels"] + list(NO_AXES_EVIDENCE.items())]
    rows += [(v, "Change: " + low(CHANGE_TERMS[v])) for v in axis_levels("Change")]
    if grades:
        rows.append(ROUND_TERM)
        rows += [(w, "A grade: " + low(m)) for w, m in GRADES]
    return rows


def with_standard_terms(report, rows):
    """`report` with each of `rows` that its Terms table lacks, added at the end of the table. The Terms table is the
    first table, outside code blocks, whose first header cell is `Term`, as the page finds it. A row of the review
    with the same term, ignoring case and backticks, keeps its own meaning. A report without such a table is returned
    unchanged."""
    def term(line):
        return line.strip().strip("|").split("|")[0].strip().strip("`").lower()
    lines, fence = report.split("\n"), False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fence = not fence
        if fence or not line.lstrip().startswith("|") or term(line) != "term":
            continue
        end = i + 2
        while end < len(lines) and lines[end].lstrip().startswith("|"):
            end += 1
        have = {term(x) for x in lines[i + 2:end]}
        lines[end:end] = [f"| {t} | {m} |" for t, m in rows if t.lower() not in have]
        return "\n".join(lines)
    return report


# What a tab holds, for the standard paragraphs of "How to use this report": by the view's kind for test code and
# proposals, otherwise by the view key of assets/review.example.json and assets/make_config.example.py, or of a tab
# that the build adds. Each is the rest of a sentence that starts "The <tab> tab". A view with another key is named
# and not described.
TAB_KIND_HOLDS = {
    "code": "holds the code of the tests that the review added.",
    "proposal": "holds source changes that the review proposes and verified, but did not apply.",
}
TAB_KEY_HOLDS = {
    "method": "says how the review was done.",
    "spec": "holds the parts of the specification that the findings refer to.",
    "reviews": "holds the reviewer reports, each with its evidence files.",
    "testreports": "holds the test writers' reports: the result of each test, the controls and the revert checks.",
    "checks": "holds the base-commit checks, which give each proven finding its Change.",
    "followup": "holds the follow-up grade reports, each with its evidence files.",
    "design": "holds an alternate design, which is a proposal for discussion and not a finding.",
    "coverage": "lists every item of the reviewer reports, with the report section that carries it or the reason it "
                "was left out.",
}
REPORT_HOLDS = "holds the report: the findings, and the table and the grid of them."


def tab_holds(view):
    """The rest of the sentence "The <tab> tab ..." for `view`, or None for a view that the build does not know. The
    Merge order tab has a paragraph of its own."""
    return TAB_KIND_HOLDS.get(view.get("kind")) or TAB_KEY_HOLDS.get(view["key"])


def and_list(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def standard_howto(cfg, views, grades, kind):
    """The paragraphs of "How to use this report" for a config in the axes mode that gives no `howto`: what the page
    reviewed, how to read a finding, its axes and its suggested priority, and, where they apply, the grades of a
    follow-up round, the PRs of a review of several PRs, the review's own priority rules and the other tabs. `views`
    are the page's views, the Merge order tab among them."""
    prs, sha = cfg.get("prs", []), cfg["reviewed_sha"][:8]
    subject = ("PRs " + and_list([f"#{p['pr']}" for p in prs]) if len(prs) > 1
               else f"PR #{cfg['pr']}" if cfg.get("pr") else "a change")
    out = [f"This page gives the results of a {kind[0].lower() + kind[1:]} of {subject}. The review examined commit "
           f"<code>{sha}</code>."]
    if len(prs) > 1:
        out.append("Each finding names the PR that holds its cause, as a chip on its heading, and Section 1 lists each "
                   "PR with the head that the review examined. The Merge order tab shows which PR is stacked on which, "
                   "and for each PR the findings not done, the reviewing agent's recommendation and the user's "
                   "decision.")
    out.append("Each section of the report starts with a summary of its patterns. "
               + ("Some summaries have a diagram, where red shows the problem and green shows a proposed fix. "
                  if cfg.get("diagrams") else "")
               + "Select <b>+</b> to show the findings of a section, and <b>+</b> next to a finding to show its details.")
    out.append("Each finding carries five axes. Consequence is the worst outcome, Reached is the condition under which "
               "it happens, and Fix is the smallest correction; each has a level and one sentence of fact. Evidence "
               "says how the review knows, and Change compares the reviewed commit with the base commit. A folded "
               "finding shows the five levels as chips; an open finding shows the sentences. Each level shows its "
               "meaning when you hover over it.")
    out.append("The heading of a finding carries its suggested priority. No reviewer wrote it: the page build computes "
               "it from the finding's Consequence, Reached and Change, as the fold at the end of this panel shows. Fix "
               "says how large the correction is, and Evidence says whether the claim is proven; neither changes the "
               "priority. If you disagree with a priority, look for the axis that you disagree with."
               + (" This review uses priority rules of its own; Section 1.3 says what changed."
                  if cfg.get("priority_rules") else ""))
    out.append("An <span class=\"label eye\">Open Question</span> finding is one where nobody yet knows whether the "
               "current behavior is acceptable: whether it is a defect or intended, whether a risk can be accepted, or "
               "whether the state occurs at all. The review cannot answer the question, and a person must; the finding "
               "names who answers and gives each answer with its cost. It has no priority.")
    out.append("A finding with Evidence Settled has no axes: the owner has chosen its behavior, and the finding says "
               "who chose what.")
    if grades:
        at = f"at <code>{sha}</code>" if len(prs) <= 1 else "at the latest regrade of its PR"
        out.append(f"Each finding of an earlier round has a badge with its grade {at}: open, fixed, changed, refuted, "
                   "unverifiable or dismissed."
                   + (" Each PR is regraded at its own head, and the last of the finding's lines that start with "
                      "<b>At</b> names that commit." if len(prs) > 1 else "")
                   + " A finding that is fixed, refuted or dismissed counts as done. A finding that is new in the "
                   "latest round has no grade.")
    out.append("The table at the top of the Report tab lists every finding with its priority and its axes. Each header "
               "sorts. The toggles above it all start on: turn one off to hide the findings that have its value, in "
               "the table and in the report. The grid above the filters shows the findings by Consequence and "
               "Reached; select a cell to show only its findings. Check the box at the start of a row to select its "
               "finding, or the box at the top of that column to select every row shown; <b>Copy selected</b> copies "
               "the selected findings, shown or hidden, as one text in the order of the report.")
    out.append(("Each test name is a link to the code of the test. " if any(v.get("kind") == "code" for v in views)
                else "") + "Each finding has a <b>Read</b> box and a <b>Done</b> box. This browser keeps your marks; "
               "they do not travel with a copy of the page.")
    here = next((v for v in views if v["key"] == cfg.get("howto_view")), None)
    tabs = ([v["tab"] for v in views if v.get("placement") == "before-report" and v is not here] + ["Report"]
            + [v["tab"] for v in views if v.get("placement") != "before-report" and v is not here])
    others = [v for v in views if v is not here]
    holds = [f"The {v['tab']} tab {tab_holds(v)}" for v in others if tab_holds(v)]
    if here:
        out.append(f"This panel sits on the {here['tab']} tab"
                   + (f", which {tab_holds(here)}" if tab_holds(here) else ".")
                   + f" The other tabs are {and_list(tabs)}. " + " ".join([f"The Report tab {REPORT_HOLDS}"] + holds))
    else:
        out.append(" ".join(["This panel sits at the top of the Report tab."]
                            + ([f"The other tabs are {and_list(tabs[1:])}."] if len(tabs) > 1 else []) + holds))
    return out


def check_generated_status(report, labels=None, order=None):
    """A follow-up round's Section 1 states grades only through generated blocks: the status block must exist and
    match the grades, and no sentence outside the generated blocks, the tables and 1.1 Terms may pair a finding number
    with a grade word. A regrade does not update a status written by hand. `labels` is
    `{finding number: name}` in the axes mode, where a finding's priority stands for its label, and `order` lists
    those names as the page orders them."""
    import status
    a, b = status.STATUS
    if report.count(a) != 1 or report.count(b) != 1:
        fail(f"a follow-up round's report needs one {a} ... {b} block in Section 1; run assets/status.py review.json "
             "after placing the markers")
    current = report[report.index(a):report.index(b) + len(b)]
    if current.strip() != status.status_block(report, labels, order).strip():
        fail("the report's status block is stale; run assets/status.py review.json")
    m = re.search(r"^## 1\. .*$", report, re.M)
    if not m:
        return
    end = report.find("\n## ", m.end())
    sec = report[m.start():end if end != -1 else len(report)]
    for x, y in (status.STATUS, status.PRS, status.PRFIND, RATINGS):
        sec = re.sub(re.escape(x) + ".*?" + re.escape(y), "", sec, flags=re.S)
    sec = re.sub(r"^### 1\.1 .*?(?=^### )", "", sec, flags=re.S | re.M)
    nums = {n for n, _, _ in status.findings(report)}
    bad = []
    for para in re.split(r"\n\s*\n", sec):
        if para.lstrip().startswith("|"):
            continue
        for sent in re.split(r"(?<=[.;:])\s+", para):
            if GRADE_STATEMENT_RE.search(sent) and any(re.search(r"(?<![\d.])" + re.escape(n) + r"(?![\d])", sent) for n in nums):
                bad.append(" ".join(sent.split())[:160])
    if bad:
        fail("Section 1 states a finding's grade by hand; that goes stale. Move it into the finding's At bullet, or "
             "let the generated status block carry it:\n  - " + "\n  - ".join(bad))


def main(config_path):
    cfg_path = Path(config_path).resolve()
    base = cfg_path.parent
    cfg = json.loads(cfg_path.read_text())
    repo = Path(cfg["repo_dir"]) if cfg.get("repo_dir") else Path(git(base, "rev-parse", "--show-toplevel").strip())
    if not repo.is_absolute():
        repo = base / repo
    forbidden = cfg.get("forbidden", DEFAULT_FORBIDDEN)
    vocabulary = load_vocabulary(cfg)
    if "howto" not in cfg and not axes_mode(cfg):
        fail("a config in the label mode gives its own howto, with a paragraph that defines each label; the standard "
             "paragraphs describe the axes mode")
    # The view whose tab shows the "How to use this report" panel, instead of the Report tab.
    if "howto_view" in cfg and cfg["howto_view"] not in [v["key"] for v in cfg["views"]]:
        fail(f"howto_view {cfg['howto_view']!r} names no view; use one of {', '.join(v['key'] for v in cfg['views'])}")
    gh = f"https://github.com/{cfg['repo']}"

    report = (base / cfg["report"]).read_text()
    check_text(cfg["report"], report, forbidden)
    # A follow-up round's grades. Without any, the page shows no grade UI, and the data has no "grades" key.
    grades = load_grades(report)
    rules = ratings = None
    if axes_mode(cfg):
        # The findings' axes, and the priority that the rules compute from them.
        rules_file = rules_path(cfg, base)
        rules = load_rules(rules_file)
        check_text(rules_file.name, rules_file.read_text(), forbidden)
        purpose = review_purpose(cfg)
        ratings, plain = rate_findings(report, rules, purpose)
        check_ratings_block(report, rules, ratings, plain)
        vocabulary["labels"] = priority_labels(rules, ratings)
        by_name = rating_names(ratings)
        print("ratings: " + ", ".join(f"{sum(1 for v in by_name.values() if v == l['name'])} {l['name']}"
                                      for l in vocabulary["labels"])
              + f"; {len(plain)} sections without axes" + (f" ({', '.join(plain)})" if plain else ""))
    if grades:
        if ratings is not None:
            check_generated_status(report, rating_names(ratings), label_order(rules))
        else:
            check_generated_status(report)
    # Every item of every source report must have a place in the final report, or a reason it has none.
    import coverage
    gaps, note = coverage.problems(cfg_path)
    if gaps:
        fail(f"coverage is incomplete ({len(gaps)} problems; run assets/coverage.py check review.json):\n  - "
             + "\n  - ".join(gaps[:20]) + ("\n  - ..." if len(gaps) > 20 else ""))
    print(f"coverage: {note}")
    summaries = cfg.get("summaries") or {}
    if isinstance(summaries, str):
        summaries = json.loads((base / summaries).read_text())

    reviewed = cfg["reviewed_sha"]
    views, names = [], []
    for v in cfg["views"]:
        if v.get("kind") == "code":
            cv, names = load_code_view(base, v, repo, cfg.get("tests_diff_against", "HEAD"))
            views.append(cv)
        elif v.get("kind") == "proposal":
            views.append(load_proposal_view(base, v, repo, forbidden))
        else:
            views.append(load_doc_view(base, v, forbidden))
        # whether "Copy as text" includes the view by default; without it, test code and proposals only
        if "copy" in v:
            views[-1]["copy"] = bool(v["copy"])

    # The Coverage tab: what the merge into the final report left out, and why. Not in "Copy as text" by default.
    cov_docs = coverage.documents(cfg_path)
    if cov_docs:
        for d in cov_docs:
            check_text(f"coverage ({d['nav']})", d["md"], forbidden)
            d.update(evidence=[], excluded=[])
        views.append({"key": "coverage", "tab": "Coverage", "title": "Coverage",
                      "intro": ["Every finding, table row and checks entry of the reviewer reports, with the report "
                                "section that carries it or the reason it was left out."],
                      "items": cov_docs, "copy": False})

    # every test that a **Test:** or **Tests:** bullet of the report names must exist in the test code
    known = {n["name"] for n in names}
    for name in test_bullet_names(report):
        if name not in known and name not in cfg.get("existing_tests", []):
            fail(f"the report names test {name}, which is not in the test code (list pre-existing tests in "
                 f"existing_tests)")

    meta = {
        "title": cfg["title"], "subtitle": cfg.get("subtitle", ""), "storageKey": f"cr-{cfg.get('pr', reviewed[:8])}",
        "pr": {"number": cfg["pr"], "url": f"{gh}/pull/{cfg['pr']}"} if cfg.get("pr") else None,
        "ticket": cfg.get("ticket"),
        "reviewed": {"sha": reviewed, "url": cfg.get("reviewed_url", f"{gh}/commit/{reviewed}"),
                     "label": cfg.get("reviewed_label", "reviewed commit")},
        # File references in the report link to `blob` + path; none when the reviewed commit is not on GitHub.
        "source": {"blob": cfg["source_url"] if "source_url" in cfg
                   else (None if cfg.get("reviewed_url", "") is None else f"{gh}/blob/{reviewed}/"),
                   "aliases": cfg.get("path_aliases", {})},
    }
    layout = cfg.get("layout", "file")
    if layout not in ("file", "folder"):
        fail(f'layout is {layout!r}; use "file" or "folder"')
    if layout == "folder":
        meta["textFiles"] = ["review.md", "review.json"]
        node = shutil.which("node") or fail("the folder layout writes review.md with node, which is not installed")
    payload = {
        "meta": meta, "report": report, "summaries": summaries, "diagrams": load_diagrams(base, cfg),
        "views": views, "testNames": names,
        "copyIntro": cfg.get("copy_intro", ""), **vocabulary,
    }
    if "howto_view" in cfg:
        payload["howtoView"] = cfg["howto_view"]
    if grades:
        payload["grades"] = grades
    if ratings is not None:
        payload["axes"], payload["findings"] = axes_payload(rules, purpose), ratings
    # A stack review's PR of each finding: a chip on its heading and a PR filter. The order is the stack's (the config's
    # "prs"), then any other PR the bullets name (closed PRs, master).
    pr_tags = load_pr_tags(report)
    # The cards: citations that exist at the commit each part describes, one quotation per cited text location, and a
    # place to comment when no PR's diff shows the cited lines (assets/cards.py).
    import cards
    card_problems = cards.check(report, repo, reviewed, cfg.get("path_aliases", {}), grades, stack=bool(pr_tags))
    if card_problems:
        fail(f"{len(card_problems)} card problems:\n  - " + "\n  - ".join(card_problems[:30])
             + ("\n  - ..." if len(card_problems) > 30 else ""))
    if pr_tags:
        missing = pr_tags_missing(report, pr_tags, ratings)
        if missing:
            fail(f"Section(s) {', '.join(missing)}: a review of several PRs gives every finding a `- **PR:**` bullet "
                 + ("after its first bullet" if ratings is None else "after its rating bullets"))
        order = [f"#{p['pr']}" for p in cfg.get("prs", [])]
        for t in pr_tags.values():
            for pr in [t["primary"]] + t["also"]:
                if pr not in order:
                    order.append(pr)
        payload["prTags"], payload["prOrder"] = pr_tags, order
    if cfg.get("prs"):
        # A recorded decision of the user names the commit at which the user made it.
        import status
        status.check_decisions(cfg)
    # The Merge order tab of a review of several PRs: the first tab after the Report (assets/status.py).
    if len(cfg.get("prs", [])) > 1:
        if any(v["key"] == status.MERGE_VIEW for v in views):
            fail(f"a view has the key {status.MERGE_VIEW!r}, which the build gives to the Merge order tab")
        counted = (rating_names(ratings), label_order(rules)) if ratings is not None else (None, None)
        merge = status.merge_order_view(cfg, report, base, render_figure, *counted)
        check_text("the Merge order tab", merge["items"][0]["md"], forbidden)
        views.insert(0, merge)
    # The text that every review shares, from the build: the "How to use this report" paragraphs when the config
    # gives none, and in the axes mode the standard rows of the Terms table.
    payload["howto"] = cfg["howto"] if "howto" in cfg else standard_howto(cfg, views, grades, vocabulary["reviewKind"])
    if ratings is not None:
        payload["report"] = with_standard_terms(report, standard_terms(grades))
    # Escape every "<" as \u003c, a valid JSON escape: then no "</script" or "<!--" in the data can end or change the
    # <script> element that holds it.
    blob = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    template = (ASSETS / "template.html").read_text()
    # The export script goes in before the data, so that no "/*EXPORT*/" in the data is replaced.
    html = (template.replace("{{PAGE_TITLE}}", cfg["page_title"])
            .replace("/*EXPORT*/", (ASSETS / "export.js").read_text())
            .replace("/*ANNOTATE*/", (ASSETS / "annotate.js").read_text()).replace("/*DOCS*/", blob))
    # The finished page, before anything is written. Its data is also review.json and the patches beside the page.
    check_output("the built page", html, payload, forbidden)
    if layout == "folder":
        # The template is a page body that an Artifact publish wraps in a document; a folder is served as it is.
        html = DOC_HEAD + html
        data = json.dumps(payload, ensure_ascii=False, indent=1)
        r = subprocess.run([node, str(ASSETS / "export.js")], input=data, capture_output=True, text=True)
        if r.returncode != 0:
            fail(f"export.js failed: {r.stderr.strip()}")
        check_output("review.md", r.stdout, payload, forbidden)
        out_dir = site_dir(base, cfg)
        out = out_dir / "index.html"
        (out_dir / "review.json").write_text(data + "\n")
        (out_dir / "review.md").write_text(r.stdout)
    else:
        out_dir, out = base, base / cfg.get("out", "review.html")
    out.write_text(html)
    patches = [v["patch"] for v in views if v.get("kind") == "code" and v.get("patch")]
    if patches:
        (out_dir / "review-tests.patch").write_text(patches[0])
    for i in (i for v in views if v.get("kind") == "proposal" for i in v["items"] if i.get("patch")):
        (out_dir / i["out"]).write_text(i["patch"])
    n_files = sum(len(v["items"]) for v in views if v.get("kind") == "code")
    print(f"wrote {out} ({len(html):,} bytes); {len(names)} tests in {n_files} files")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        fail("usage: build.py <workspace>/review.json")
    main(sys.argv[1])
