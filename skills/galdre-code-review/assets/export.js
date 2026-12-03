// The Markdown export of a review: the text that "Copy as text" copies, and that a folder build writes as review.md.
// The page holds this file inline; build.py runs it with node (`node export.js < review.json > review.md`).
var ReviewExport = (function () {
  "use strict";
  var KIND = { add: "Added", requires: "Added requires", diff: "Changed existing code" };

  function demote(text, k) {
    var inFence = false, pad = new Array(k + 1).join("#");
    return text.split("\n").map(function (l) {
      if (/^\s*```/.test(l)) inFence = !inFence;
      return !inFence && /^#{1,6} /.test(l) ? pad + l : l;
    }).join("\n");
  }
  function plain(html) {
    return html.replace(/<code>(.*?)<\/code>/g, "`$1`").replace(/<[^>]+>/g, "")
      .replace(/&ldquo;|&rdquo;/g, '"').replace(/&rsquo;/g, "'").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">");
  }
  function fence(lang, code) { return "```" + lang + "\n" + code + "\n```"; }

  // The grades of a follow-up round, in the order the page lists them. build.py reads them from the report's bullets
  // `**At <sha>:** <GRADE>.` and gives each graded finding's last one as docs.grades[num] = {grade, grade_sha}.
  var GRADES = [
    { key: "open", word: "OPEN", name: "Open" },
    { key: "fixed", word: "FIXED", name: "Fixed" },
    { key: "changed", word: "CHANGED", name: "Changed" },
    { key: "refuted", word: "REFUTED", name: "Refuted" },
    { key: "unverifiable", word: "UNVERIFIABLE", name: "Unverifiable" },
    { key: "dismissed", word: "DISMISSED", name: "Dismissed" }
  ];
  // {key, word, name, sha} for finding `num`, or null when it has no grade.
  function gradeOf(docs, num) {
    var g = (docs.grades || {})[num];
    if (!g) return null;
    var def = GRADES.filter(function (d) { return d.word === g.grade; })[0];
    return def ? { key: def.key, word: def.word, name: def.name, sha: g.grade_sha } : null;
  }
  function gradeTag(g) { return "[" + g.name + " at " + g.sha + "]"; }
  // The commit that most grades name: the newest round's head, which the page's grade column is headed with.
  function gradeSha(docs) {
    var n = {}, best = null;
    Object.keys(docs.grades || {}).forEach(function (k) {
      var s = docs.grades[k].grade_sha;
      n[s] = (n[s] || 0) + 1;
      if (!best || n[s] > n[best]) best = s;
    });
    return best;
  }
  // [{key, name, n}] for each grade that some finding has, in the order of GRADES.
  function gradeCounts(docs) {
    var nums = Object.keys(docs.grades || {});
    return GRADES.map(function (d) {
      return { key: d.key, name: d.name, n: nums.filter(function (k) { return docs.grades[k].grade === d.word; }).length };
    }).filter(function (c) { return c.n; });
  }
  // ---------- the axes mode ----------
  // docs.axes holds the axes with their levels, the priority levels, the rules and the two bracketed labels;
  // docs.findings maps a finding number to its axis levels, its sentences of fact and its priority (build.py).
  // The tag of a finding's priority, for its heading: "[High]", or "[High, set by a person]". A finding without a
  // priority has none: Open Question and Merge Order stand in the heading already.
  function priorityTag(docs, num) {
    var r = (docs.findings || {})[num];
    return r && r.priority ? "[" + r.priority + (r.set ? ", set by a person" : "") + "]" : "";
  }
  // The sentence about the axes that the rules in use do not test: "Fix says how large the correction is, and
  // Evidence says whether the claim is proven; neither changes the priority." Empty when the rules test every axis.
  function asideText(ax) {
    var rest = ax.axes.filter(function (a) { return ax.inputs.indexOf(a.name) < 0; })
      .map(function (a) { return a.name + " says " + a.says; });
    if (!rest.length) return "";
    if (rest.length === 1) return rest[0] + "; it does not change the priority.";
    return rest.slice(0, -1).join(", ") + ", and " + rest[rest.length - 1] + "; " +
           (rest.length === 2 ? "neither changes" : "none of them changes") + " the priority.";
  }
  // How the priority is computed, as data that the page shows as tables and lists and the export as Markdown: the
  // sentences, the grid of base ranks, the adjustments, the cases outside the grid, the purpose of the change, and
  // the levels of every axis with their meanings.
  function ratingsParts(docs) {
    var ax = docs.axes, g = ax.grid, lowest = ax.levels[ax.levels.length - 1], highest = ax.levels[0];
    var tested = ax.inputs;
    var outside = Object.keys(ax.outside).map(function (k) {
      return g.colAxis + " " + k + ": " + ax.outside[k] + ", with no adjustment.";
    });
    if (ax.questionOnly) outside.push(g.colAxis + " " + ax.questionOnly + ": no priority. The finding is an Open Question.");
    return {
      intro: "Each finding carries " + ax.axes.map(function (a) { return a.name; }).join(", ").replace(/, ([^,]*)$/, " and $1") +
             ". The page build computes the suggested priority of a finding from " + tested.slice(0, -1).join(", ") + " and " +
             tested[tested.length - 1] + ", in the steps below. " + asideText(ax) + " No reviewer writes a priority. The levels, from the highest: " +
             ax.levels.join(", ") + ".",
      gridIntro: g.rowAxis + " and " + g.colAxis + " give the base rank:",
      grid: g,
      adjustIntro: "Adjustments, each of one level. Each is tested against the base rank; the adjustments that apply are added " +
                   "together, and the result stays between " + lowest + " and " + highest + ".",
      adjustments: ax.adjustments,
      outsideIntro: "Outside the grid:",
      outside: outside,
      purpose: ax.purpose ? "The purpose of the change under review, as this review recorded it: " + ax.purpose + "."
                          : "This review recorded no purpose of the change under review.",
      notes: ["An Open Question and a Merge Order finding have no priority. A priority that a person set against this computation " +
              "is marked \"set by a person\", and the computed priority is given with it."],
      levels: levelGroups(ax)
    };
  }
  // The levels of every axis with their meanings, one entry per axis; an axis with scales (Consequence: Code and
  // Prose) gives one entry per scale, named "Consequence, Code".
  function levelGroups(ax) {
    var out = [];
    ax.axes.forEach(function (a) {
      if (!a.groups || !a.groups.length) { out.push({ axis: a.name, states: a.states, levels: a.levels }); return; }
      a.groups.forEach(function (g) {
        out.push({ axis: a.name + ", " + g, states: a.states, levels: a.levels.filter(function (l) { return l.group === g; }) });
      });
    });
    return out;
  }
  function ratingsText(docs) {
    var p = ratingsParts(docs), g = p.grid, out = ["### How the suggested priority is computed", "", p.intro, ""];
    var grouped = g.rowGroups && g.rowGroups.length ? g.rowGroups : [{ name: "", rows: g.rows }];
    out.push("1. " + p.gridIntro, "", "| " + g.rowAxis + " | " + g.cols.map(function (c) { return g.colAxis + " " + c; }).join(" | ") + " |",
             "|---|" + g.cols.map(function () { return "---|"; }).join(""));
    grouped.forEach(function (grp) {
      if (grp.name) out.push("| **" + grp.name + "** |" + g.cols.map(function () { return " |"; }).join(""));
      grp.rows.forEach(function (r) {
        out.push("| " + r + " | " + g.cols.map(function (c) { return g.cells[r + "|" + c]; }).join(" | ") + " |");
      });
    });
    out.push("", "2. " + p.adjustIntro, "");
    p.adjustments.forEach(function (t) { out.push("   - " + t); });
    if (!p.adjustments.length) out.push("   - This review's rules have no adjustment.");
    out.push("", "3. " + p.outsideIntro, "");
    p.outside.forEach(function (t) { out.push("   - " + t); });
    out.push("", p.purpose, "", p.notes.join("\n\n"), "", "### The axes and their levels", "", "| Axis | Level | Meaning |", "|---|---|---|");
    p.levels.forEach(function (a) {
      a.levels.forEach(function (l) { out.push("| " + a.axis + " | " + l.name + " | " + l.meaning + " |"); });
    });
    return out.join("\n");
  }
  // The ratings of one finding, for a reader who does not have the review: the priority and how it came about, the
  // five axes with their sentences, and the one-line meaning of each level that the finding uses.
  function findingRatings(docs, num) {
    var r = docs.findings[num], ax = docs.axes, out = [];
    var levels = " The priority levels, from the highest: " + ax.levels.join(", ") + ".";
    if (r.set) {
      out.push("Priority: **" + r.priority + "**, set by a person: " + r.set + " The review's rules compute " + r.computed +
               " from the ratings below: " + r.how + levels, "");
    } else if (r.priority) {
      out.push("Suggested priority: **" + r.priority + "**. The review's rules compute it from the ratings below: " + r.how + levels, "");
    } else {
      out.push("**" + ax.brackets[r.label].name + ".** " + ax.brackets[r.label].meaning + " It has no priority.", "");
    }
    var meanings = [];
    ax.axes.forEach(function (a) {
      var level = r.levels[a.name];
      if (!level) return;
      out.push("- **" + a.name + ":** " + level + "." + (r.facts[a.name] ? " " + r.facts[a.name] : ""));
      var def = a.levels.filter(function (l) { return l.name === level; })[0];
      if (def) meanings.push("- " + a.name + " (" + a.states + (def.group ? "; " + level + " is a level for " + def.group.toLowerCase() : "") +
                             "), " + level + ": " + def.meaning);
    });
    out.push("", "What these levels mean:", "", meanings.join("\n"), "",
             "The priority is computed from " + ax.inputs.slice(0, -1).join(", ") + " and " + ax.inputs[ax.inputs.length - 1] + ". " +
             asideText(ax), "");
    return out.join("\n");
  }
  // True for the key of a bullet that holds an axis or the priority, such as "Consequence:".
  function isAxisKey(docs, key) {
    return key === "Priority:" || docs.axes.axes.some(function (a) { return key === a.name + ":"; });
  }

  // A stack review's PR of finding `num` as a tag, `[PR #13, also #12]`, or "" when it has none.
  function prTag(docs, num) {
    var t = (docs.prTags || {})[num];
    return t ? "[PR " + t.primary + (t.also.length ? ", also " + t.also.join(", ") : "") + "]" : "";
  }
  // A heading of a finding, `### 2.1 [Label] Title`, with its tags after the label: in the axes mode its priority,
  // in a follow-up round its grade, and in a review of several PRs its PR.
  function tagHeadings(docs, text) {
    if (!docs.grades && !docs.findings && !docs.prTags) return text;
    var names = docs.labels.filter(function (l) { return !l.priority; })
      .map(function (l) { return l.name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("|");
    var head = new RegExp("^(#{2,3} (\\d{1,2}(?:\\.\\d{1,2})?)\\.?\\s+(?:\\[(?:" + names + ")\\]\\s*)?)(.*)$");
    var inFence = false;
    return text.split("\n").map(function (l) {
      if (/^\s*```/.test(l)) inFence = !inFence;
      var m = !inFence && head.exec(l);
      if (!m) return l;
      var g = gradeOf(docs, m[2]), tags = [priorityTag(docs, m[2]), g ? gradeTag(g) : "", prTag(docs, m[2])].filter(Boolean);
      return tags.length ? m[1] + tags.join(" ") + " " + m[3] : l;
    }).join("\n");
  }
  // One diagram as text: its caption and reladraw source; a diagram with a fix variant gives both, labeled.
  function diagramText(dg) {
    var one = function (label, d) {
      return "*" + label + d.caption + "*" + (d.source ? "\n\n" + fence("reladraw", d.source.trim()) : "");
    };
    return dg.fix ? one("Diagram, the problem: ", dg) + "\n\n" + one("Diagram, the fix: ", dg.fix) : one("Diagram: ", dg);
  }
  function exportDiagrams(text, diagrams) {
    if (!diagrams) return text;
    return text.replace(/^\[\[diagram:([\w.\-]+)\]\]$/gm, function (line, key) {
      return (diagrams[key] || []).map(diagramText).join("\n\n");
    });
  }

  // The parts an export can hold, in tab order. `def` is whether "Copy as text" holds the part by default: the report,
  // test code and proposals; not the raw documents. A view's "copy" setting in review.json overrides its default.
  function viewPart(v) {
    return { key: v.key, name: v.tab, def: typeof v.copy === "boolean" ? v.copy : (v.kind === "code" || v.kind === "proposal") };
  }
  function parts(docs) {
    var out = [];
    docs.views.forEach(function (v) { if (v.placement === "before-report") out.push(viewPart(v)); });
    out.push({ key: "report", name: "Report", def: true });
    docs.views.forEach(function (v) { if (v.placement !== "before-report") out.push(viewPart(v)); });
    return out;
  }
  function partNames(ps) { return ps.map(function (p) { return p.name; }).join(", "); }

  // opts.include(part) chooses the parts (default: every part); opts.marks lists the viewer's Read and Done marks as
  // [{num, read, done}].
  function markdown(docs, opts) {
    opts = opts || {};
    var include = opts.include || function () { return true; };
    var all = parts(docs), on = all.filter(include), left = all.filter(function (p) { return !include(p); });
    var views = {};
    docs.views.forEach(function (v) { views[v.key] = v; });
    var out = [], part = 0;
    out.push("# " + docs.meta.title, "", plain(docs.copyIntro), "");
    out.push("This copy holds: " + partNames(on) + "." + (left.length ? " It leaves out: " + partNames(left) + "." : ""), "");
    if (docs.meta.pr) out.push("- PR: " + docs.meta.pr.url);
    if (docs.meta.ticket) out.push("- Ticket: " + docs.meta.ticket.url);
    out.push("- Reviewed commit: " + (docs.meta.reviewed.url || docs.meta.reviewed.sha + " (" + docs.meta.reviewed.label + ")"));
    var counts = gradeCounts(docs);
    if (counts.length) {
      out.push("- Grades at " + gradeSha(docs) + ": " + counts.map(function (c) { return c.n + " " + c.name.toLowerCase(); }).join(", ") +
               ". Each graded finding's heading gives its grade, for example [Fixed at " + gradeSha(docs) + "].");
    }
    if (docs.axes) {
      out.push("- Priorities: each finding's heading gives its suggested priority, for example [" + docs.axes.levels[0] +
               "]. The section \"How the suggested priority is computed\" below says how.");
    }
    out.push("");
    out.push(docs.axes ? "## How to read this review" : "## Label definitions", "");
    docs.howto.forEach(function (p) { out.push(plain(p), ""); });
    if (docs.axes) out.push(ratingsText(docs), "");
    on.forEach(function (p) {
      if (p.key === "report") { reportText(out, docs, ++part, opts.marks || []); return; }
      viewText(out, views[p.key], ++part);
    });
    return out.join("\n");
  }
  function reportText(out, docs, part, marks) {
    var report = tagHeadings(docs, docs.report).replace(/^## (\d+)\. (.*)$/gm, function (line, n) {
      var text = docs.summaries[n] ? line + "\n\n**Section summary.**\n\n" + docs.summaries[n].replace(/\]\(#s[\d.]+\)/g, "]") : line;
      var figs = (docs.diagrams || {})[n] || [];
      return figs.length ? text + "\n\n" + figs.map(diagramText).join("\n\n") : text;
    });
    out.push("# Part " + part + ": Final report", "", report.replace(/^# .*\n/, ""), "");
    if (marks.length) {
      out.push("## Marks of the viewer who copied this text", "");
      marks.forEach(function (m) {
        out.push("- " + m.num + ": " + ["read", "done"].filter(function (k) { return m[k]; }).join(", "));
      });
      out.push("");
    }
  }
  function viewText(out, v, part) {
    out.push("# Part " + part + ": " + v.title, "", v.intro.map(plain).join("\n\n"), "");
    v.items.forEach(function (d) {
      var codeLike = v.kind === "code" || v.kind === "proposal";
      if (codeLike && d.patch) { out.push("## " + d.nav, "", fence("diff", d.patch), ""); return; }
      if (codeLike) {
        out.push("## " + d.path, "");
        if (d.ns) out.push("Namespace: `" + d.ns + "`", "");
        d.blocks.forEach(function (b) {
          out.push("### " + KIND[b.kind] + " at line " + b.line + (b.names.length ? ": " + b.names.join(", ") : ""), "",
            fence(b.kind === "diff" ? "diff" : d.lang, b.code), "");
        });
        return;
      }
      out.push("## " + v.title + " " + d.id + ": " + d.nav, "", "Summary: " + plain(d.summary), "", demote(exportDiagrams(d.md, d.diagrams), 2), "");
      if (d.evidence && d.evidence.length) {
        out.push("### Evidence files", "");
        d.evidence.forEach(function (f) { out.push("#### " + f.name, "", fence(f.lang === "plaintext" ? "" : f.lang, f.code), ""); });
      }
      if (d.excluded && d.excluded.length) {
        out.push("Cited files that only copy repository content at a commit:", "");
        d.excluded.forEach(function (f) { out.push("- `" + f.name + "`: `" + f.cmd + "`"); });
        out.push("");
      }
    });
    if (v.patch) out.push("## All tests as one patch", "", "Apply it to the reviewed commit with `" + v.applyCmd + "`.", "",
                          fence("diff", v.patch), "");
  }

  // ---------- one finding, for a reader who does not have the review ----------
  var TEST_START = /^\s*(?:it|test)\("([^"]+)"|^\(deftest\s+(?:\^:?[\w\-]+\s+)?([\w\-!?*<>]+)/;
  // The explanation of a status above a finding's tests. The config's status_notes (docs.statusNotes) add to it and
  // replace an entry of the same status.
  var STATUS_TEXT = {
    "Test fails": "The test below asserts the correct behavior and fails at the reviewed commit.",
    "Gap test": "No test pinned this behavior. The test below passes at the reviewed commit and fails when the behavior is broken on purpose."
  };
  function statusNote(docs, status) {
    var notes = docs.statusNotes || {}, own = Object.prototype.hasOwnProperty;
    if (own.call(notes, status)) return notes[status];
    if (own.call(STATUS_TEXT, status)) return STATUS_TEXT[status];
    // A qualified status ("Confirmed (one half); Traced ...") takes the note of its first word.
    var head = status.split(" ")[0];
    return own.call(notes, head) ? notes[head] : STATUS_TEXT[head];
  }
  var DROPPED = /^(Tests?|Files?|Sources?):$/;

  // The lines of finding `num`: its heading and everything up to the next heading of level 1 to 3.
  function findingLines(report, num) {
    var lines = report.split("\n"), head = new RegExp("^#{2,3} " + num.replace(/\./g, "\\.") + "\\.?\\s"), out = [], inFence = false;
    for (var i = 0; i < lines.length; i++) {
      var l = lines[i];
      if (out.length) {
        if (/^\s*```/.test(l)) inFence = !inFence;
        if (!inFence && /^#{1,3} /.test(l)) break;
        out.push(l);
      } else if (head.test(l)) out.push(l);
    }
    return out;
  }
  // The top-level bullets of a finding, each with its bold key (`Severity:`, or the config's first_key) and its full
  // text, continuation lines and sub-bullets included.
  function bullets(lines) {
    var items = [];
    lines.forEach(function (l) {
      if (/^- /.test(l)) items.push({ key: ((/^- \*\*([^*]+)\*\*/.exec(l) || [])[1] || "").trim(), text: l });
      else if (items.length) items[items.length - 1].text += "\n" + l;
    });
    items.forEach(function (b) { b.text = b.text.replace(/\s+$/, ""); });
    return items;
  }
  // The code of one test, from the added test code: the lines from its first line to the next test's.
  function testCode(docs, name) {
    var found = null;
    docs.views.forEach(function (v) {
      if (found || v.kind !== "code") return;
      v.items.forEach(function (d) {
        (d.blocks || []).forEach(function (b) {
          if (found || b.names.indexOf(name) < 0) return;
          if (b.kind === "diff") { found = { path: d.path, lang: "diff", code: b.code }; return; }
          var lines = b.code.split("\n"), start = -1, end = lines.length;
          for (var i = 0; i < lines.length; i++) {
            var m = TEST_START.exec(lines[i]);
            if (!m) continue;
            if (start >= 0) { end = i; break; }
            if ((m[1] || m[2]) === name) start = i;
          }
          if (start < 0) return;
          var own = lines.slice(start, end), pad = /^\s*/.exec(own[0])[0].length;
          found = { path: d.path, lang: d.lang,
                    code: own.map(function (l) { return l.slice(Math.min(pad, /^\s*/.exec(l)[0].length)); }).join("\n").replace(/\s+$/, "") };
        });
      });
    });
    return found;
  }
  function reviewName(docs, id) {
    var name = null;
    docs.views.forEach(function (v) { v.items.forEach(function (d) { if (d.id === id && !d.path) name = d.nav; }); });
    return name;
  }
  function evidenceNames(docs) {
    var names = {};
    docs.views.forEach(function (v) { v.items.forEach(function (d) { (d.evidence || []).forEach(function (f) { names[f.name] = 1; }); }); });
    return names;
  }
  // "report 04" becomes "reviewer report 04 (Security)"; "Section 2.1" says it is a section of the review.
  function sayReferences(docs, text) {
    return text
      .replace(/\breport (\d{2}) \((findings? [^)]*)\)/g, function (all, id, which) {
        var name = reviewName(docs, id);
        return name ? which + " of reviewer report " + id + " (" + name + ")" : all;
      })
      .replace(/\b(reports?) (\d{2})\b(?! \()/g, function (all, word, id) {
        var name = reviewName(docs, id);
        return name ? "reviewer " + word + " " + id + " (" + name + ")" : all;
      })
      .replace(/\b(Sections?) (\d{1,2}\.\d{1,2}(?:(?:, | and )\d{1,2}\.\d{1,2})*)/g, "$1 $2 of the review");
  }

  // The parts of finding `num` that its Copy text holds, or null when the report has no such finding: `title`, its
  // title after its tags; `body`, its ratings or its label, its bullets, and the code of its tests and of the
  // proposals that correct it, under headings that start with `sub` ("##"); `sources`, the text of its Source bullet;
  // `cited`, the evidence files that it names.
  function findingParts(docs, num, sub) {
    var lines = findingLines(docs.report, num);
    if (!lines.length) return null;
    var names = docs.labels.filter(function (l) { return !l.priority; })
      .map(function (l) { return l.name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("|");
    var head = new RegExp("^#{2,3} \\d{1,2}(?:\\.\\d{1,2})?\\.?\\s+(?:\\[(" + names + ")\\]\\s*)?(.*)$").exec(lines[0]);
    var label = head[1], title = head[2];
    var rated = docs.axes ? docs.findings[num] : null;
    var items = bullets(lines.slice(1)), kept = [], tests = [], sources = "", status = "";
    items.forEach(function (b) {
      if (/^Tests?:$/.test(b.key)) {
        (b.text.match(/`[^`]+`/g) || []).forEach(function (t) { tests.push(t.slice(1, -1).replace(/^[\w.\-]+\//, "")); });
      } else if (/^Sources?:$/.test(b.key)) {
        sources = b.text.replace(/^- \*\*[^*]+\*\*\s*/, "").replace(/\.\s*$/, "");
      }
      if (docs.axes) {
        // The axes mode reads the status from Evidence. The ratings of a rated finding are written out below, so its
        // axis bullets are dropped here.
        if (b.key === "Evidence:") status = ((/\*\*Evidence:\*\*\s*([^.]+)/.exec(b.text) || [])[1] || "").trim();
        if (rated && isAxisKey(docs, b.key)) return;
      } else if (b.key === docs.firstKey + ":") {
        status = ((/\*\*Status:\*\*\s*([^.]+)/.exec(b.text) || [])[1] || "").trim();
      }
      if (!DROPPED.test(b.key)) kept.push(sayReferences(docs, b.text));
    });
    var out = [];
    var grade = gradeOf(docs, num);
    // The heading's tags: in the axes mode the priority, or the bracketed label of a finding that has none; the grade;
    // the PR.
    var tags = [priorityTag(docs, num) || (rated ? "[" + docs.axes.brackets[rated.label].name + "]" : ""),
                grade ? gradeTag(grade) : "", prTag(docs, num)].filter(Boolean);
    if (rated) {
      out.push(findingRatings(docs, num));
    } else if (label) {
      var cls = docs.labels.filter(function (l) { return l.name === label; })[0].cls;
      var def = docs.howto.filter(function (p) { return p.indexOf("label " + cls) >= 0; })[0];
      out.push("Label: **" + label + "**." + (def ? " " + plain(def) : ""), "");
    }
    out.push(kept.join("\n"), "");

    if (tests.length) {
      out.push(sub + " " + (tests.length > 1 ? "Tests" : "Test"), "");
      if (statusNote(docs, status)) out.push(statusNote(docs, status), "");
      tests.forEach(function (t) {
        var c = testCode(docs, t);
        out.push("`" + t + "`" + (c ? ", in `" + c.path + "`:" : " (its code is not in the review's added test code)."), "");
        if (c) out.push(fence(c.lang, c.code), "");
      });
    }
    docs.views.forEach(function (v) {
      if (v.kind !== "proposal") return;
      v.items.forEach(function (d) {
        if (!d.patch || (d.findings || []).indexOf(num) < 0) return;
        out.push(sub + " Proposed change: " + d.nav, "", plain(d.summary), "", "Apply it to the reviewed commit with `" + d.applyCmd + "`.", "",
                 fence("diff", d.patch.replace(/\s+$/, "")), "");
      });
    });

    var ev = evidenceNames(docs), cited = [];
    (lines.join("\n").match(/`[^`\s]+`/g) || []).forEach(function (t) {
      var n = t.slice(1, -1);
      if (ev[n] && cited.indexOf(n) < 0) cited.push(n);
    });
    return { title: tags.join(" ") + (tags.length ? " " : "") + title, body: out, sources: sources, cited: cited };
  }
  // "This finding comes from a code review of PR #12 (<url>), at commit <sha> (<url>).", with `subject` in place of
  // "This finding comes".
  function comesFrom(docs, subject) {
    var meta = docs.meta, pr = meta.pr ? "PR #" + meta.pr.number + " (" + meta.pr.url + ")" : null;
    return subject + " from a " + docs.reviewKind.toLowerCase() + (pr ? " of " + pr : "") + ", at commit " + meta.reviewed.sha.slice(0, 12) +
           " (" + (meta.reviewed.url || meta.reviewed.label) + ").";
  }
  function codeList(names) { return andList(names.map(function (n) { return "`" + n + "`"; })); }
  // "a", "a and b", "a, b, and c".
  function andList(xs) {
    return xs.length < 3 ? xs.join(" and ") : xs.slice(0, -1).join(", ") + ", and " + xs[xs.length - 1];
  }
  function tidy(out) { return out.join("\n").replace(/\n{3,}/g, "\n\n").replace(/\s+$/, "") + "\n"; }

  // The Markdown text of finding `num` for a reader who does not have the review: its bullets, the code of its tests
  // and of the proposals that correct it, and where the rest of the review is. opts.url is the page's address.
  function findingText(docs, num, opts) {
    opts = opts || {};
    var p = findingParts(docs, num, "##");
    if (!p) return null;
    var out = ["# Review finding " + num + ": " + p.title, "", comesFrom(docs, "This finding comes"), ""].concat(p.body);
    var where = ["## The rest of the review", ""];
    where.push("This text holds only finding " + num + " of the review's final report." +
               (p.sources ? " The finding summarizes " + sayReferences(docs, p.sources) + "." : ""));
    where.push("The full review also holds the reviewer reports" + (p.cited.length ? ", the evidence files this finding cites (" +
               p.cited.map(function (n) { return "`" + n + "`"; }).join(", ") + ")" : ", their evidence files") +
               ", and the other findings. Ask for any of them if you need more detail" +
               (opts.url ? "; the review is at " + opts.url + "." : "."));
    out.push(where.slice(0, 2).join("\n") + where.slice(2).join(" "));
    return tidy(out);
  }

  // The Markdown text of the findings `nums`, in the order of the report, as the Copy button of each gives it: the line
  // that names the review once, then each finding with its sources, then where the rest of the review is. One finding
  // gives its own Copy text, with opts.url + "#s<num>" as its address; no finding of the report gives null. opts.url is
  // the page's address without a fragment.
  function findingsText(docs, nums, opts) {
    opts = opts || {};
    var at = function (n) { return docs.report.search(new RegExp("^#{2,3} " + n.replace(/\./g, "\\.") + "\\.?\\s", "m")); };
    var found = nums.filter(function (n, i) { return nums.indexOf(n) === i && at(n) >= 0; })
      .sort(function (a, b) { return at(a) - at(b); });
    if (!found.length) return null;
    if (found.length === 1) return findingText(docs, found[0], { url: opts.url ? opts.url + "#s" + found[0] : null });
    var out = ["# Review findings " + andList(found), "", comesFrom(docs, "These findings come"), ""];
    found.forEach(function (num) {
      var p = findingParts(docs, num, "###");
      out.push("## Review finding " + num + ": " + p.title, "");
      out = out.concat(p.body);
      var said = (p.sources ? ["Finding " + num + " summarizes " + sayReferences(docs, p.sources) + "."] : [])
        .concat(p.cited.length ? [(p.sources ? "It" : "Finding " + num) + " cites the evidence " +
                                  (p.cited.length > 1 ? "files " : "file ") + codeList(p.cited) + "."] : []);
      if (said.length) out.push("### Sources of finding " + num, "", said.join(" "), "");
    });
    out.push("## The rest of the review", "", "This text holds only findings " + andList(found) + " of the review's final report. " +
             "The full review also holds the reviewer reports, their evidence files, and the other findings. Ask for any of them " +
             "if you need more detail" + (opts.url ? "; the review is at " + opts.url + "." : "."));
    return tidy(out);
  }

  return { KIND: KIND, GRADES: GRADES, ratingsParts: ratingsParts, gradeOf: gradeOf, gradeSha: gradeSha, gradeCounts: gradeCounts, parts: parts, partNames: partNames, markdown: markdown, findingText: findingText, findingsText: findingsText };
})();

if (typeof module !== "undefined") {
  module.exports = ReviewExport;
  if (require.main === module) {
    var input = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", function (d) { input += d; });
    process.stdin.on("end", function () { process.stdout.write(ReviewExport.markdown(JSON.parse(input)) + "\n"); });
  }
}
