// The reader's review notes on the page: a "To fix" or "Wontfix" mark on each finding, comments anchored to selected
// text, and a button that copies both as text to paste to Claude. build.py puts this file into the page after the
// page's own script. The notes are saved in the browser, and in the artifact's database when the page has one.
(function () {
  "use strict";
  var DOCS = JSON.parse(document.getElementById("docs").textContent), META = DOCS.meta || {};
  var FULL_SHA = (META.reviewed || {}).sha || "";
  var SHA = (FULL_SHA || "review").slice(0, 12);
  // The key names the reviewed commit, as the Read and Done marks do: section numbers change between reviews.
  var LOCAL_KEY = (META.storageKey || "code-review") + "-notes-" + SHA;
  var DOC_PATH = "reviews/" + SHA;
  var DECISIONS = [["fix", "To fix"], ["wontfix", "Wontfix"]];
  var DEC_WORD = { fix: "to fix", wontfix: "wontfix" };
  // Text inside these is not the review's text: the page's own controls, drawings, and this script's controls.
  var SKIP = "button, .fstat, svg, script, style, textarea, select, .gra-ui";

  function el(tag, attrs, children) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { if (k === "text") n.textContent = attrs[k]; else n.setAttribute(k, attrs[k]); });
    (children || []).forEach(function (c) { n.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return n;
  }

  // ---------- the notes, and where they are saved ----------
  var state = { v: 1, decisions: {}, comments: [], updatedAt: null, dirty: false };
  function clean(v) {
    var out = { v: 1, decisions: {}, comments: [], updatedAt: typeof v.updatedAt === "string" ? v.updatedAt : null, dirty: !!v.dirty };
    Object.keys(v.decisions || {}).forEach(function (k) { if (DEC_WORD[v.decisions[k]]) out.decisions[k] = v.decisions[k]; });
    (Array.isArray(v.comments) ? v.comments : []).forEach(function (c) {
      if (!c || !c.id || typeof c.text !== "string" || typeof c.quote !== "string") return;
      out.comments.push({ id: String(c.id), scope: String(c.scope || ""), start: +c.start || 0, quote: c.quote, num: c.num ? String(c.num) : null,
                          where: String(c.where || ""), text: c.text, at: c.at || null });
    });
    return out;
  }
  try { state = clean(JSON.parse(window.localStorage.getItem(LOCAL_KEY) || "{}") || {}); } catch (e) { /* start empty */ }
  function saveLocal() { try { window.localStorage.setItem(LOCAL_KEY, JSON.stringify(state)); } catch (e) { /* ignore */ } }

  var db = null, timer = null, chain = Promise.resolve(), edits = 0, statusText = "Saved in this browser only";
  function setStatus(t) { statusText = t; var s = document.getElementById("gra-status"); if (s) s.textContent = t; }
  function writeNow() {
    clearTimeout(timer);
    var at;
    chain = chain.then(function () {
      at = edits;
      setStatus("Saving");
      return db.doc(DOC_PATH).set({ v: 1, sha: FULL_SHA, title: document.title, decisions: state.decisions,
                                    comments: state.comments, updatedAt: state.updatedAt });
    }).then(function () {
      if (edits === at) { state.dirty = false; saveLocal(); }
      setStatus("Saved where Claude can read it");
    }).catch(function () { setStatus("Saved in this browser only (the shared save failed)"); });
    return chain;
  }
  function changed() {
    edits++;
    state.updatedAt = new Date().toISOString();
    state.dirty = true;
    saveLocal();
    drawBar();
    if (!db) { setStatus("Saved in this browser only"); return; }
    clearTimeout(timer);
    timer = setTimeout(writeNow, 800);
  }

  // ---------- the findings and their marks ----------
  function findings() {
    return Array.prototype.map.call(document.querySelectorAll('#report-doc section.finding[data-kind="finding"]'), function (sec) {
      var h = sec.querySelector(":scope > h2, :scope > h3");
      return { num: sec.dataset.num, title: (h && h.dataset.title) || "", sec: sec, h: h };
    });
  }
  function drawDecisions() {
    findings().forEach(function (f) {
      var d = state.decisions[f.num] || "";
      f.sec.classList.toggle("gra-fix", d === "fix");
      f.sec.classList.toggle("gra-wontfix", d === "wontfix");
      f.sec.querySelectorAll(":scope > h2 .gra-dec button, :scope > h3 .gra-dec button").forEach(function (b) {
        b.setAttribute("aria-pressed", b.dataset.dec === d ? "true" : "false");
      });
    });
  }
  function buildDecisions() {
    findings().forEach(function (f) {
      var host = f.h && f.h.querySelector(".fstat");
      if (!host || host.querySelector(".gra-dec")) return;
      var box = el("span", { "class": "gra-ui gra-dec", role: "group", "aria-label": "Your decision on " + f.num });
      DECISIONS.forEach(function (d) {
        var b = el("button", { type: "button", "data-dec": d[0], "aria-pressed": "false", text: d[1],
                               title: d[1] + ": your decision on " + f.num + ". Press again to clear it." });
        b.addEventListener("click", function () {
          if (state.decisions[f.num] === d[0]) delete state.decisions[f.num]; else state.decisions[f.num] = d[0];
          drawDecisions(); changed();
        });
        box.appendChild(b);
      });
      host.insertBefore(box, host.firstChild);
    });
  }

  // ---------- anchoring a comment to text ----------
  // A comment is anchored in one article (the report, or one document of a tab) by the offset of its text among the
  // article's text nodes, and by the text itself, which finds the place again when the offset no longer fits.
  function textNodes(root) {
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) { return n.parentElement && n.parentElement.closest(SKIP) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT; }
    });
    var out = [], n;
    while ((n = w.nextNode())) out.push(n);
    return out;
  }
  function describeRange(range) {
    var startEl = range.startContainer.nodeType === 1 ? range.startContainer : range.startContainer.parentElement;
    var art = startEl && startEl.closest("#main article[id]");
    if (!art || !art.contains(range.endContainer)) return null;
    var pos = 0, start = -1, quote = "", nodes = textNodes(art), firstNode = null;
    for (var i = 0; i < nodes.length; i++) {
      var n = nodes[i], len = n.length;
      if (range.comparePoint(n, 0) > 0) break;
      if (range.comparePoint(n, len) >= 0) {
        var a = n === range.startContainer ? range.startOffset : 0, b = n === range.endContainer ? range.endOffset : len;
        if (b > a) { if (start < 0) { start = pos + a; firstNode = n; } quote += n.data.slice(a, b); }
      }
      pos += len;
    }
    if (start < 0 || !quote.trim()) return null;
    var lead = quote.length - quote.replace(/^\s+/, "").length;
    quote = quote.slice(lead).replace(/\s+$/, "");
    var place = placeOf(art, firstNode.parentElement);
    return { scope: art.id, start: start + lead, quote: quote, num: place.num, where: place.where };
  }
  // The finding that holds an element, and words that name the place for a reader who does not have the page.
  function placeOf(art, at) {
    var sec = at.closest('section.finding[data-kind="finding"]');
    if (sec) {
      var h = sec.querySelector(":scope > h2, :scope > h3");
      return { num: sec.dataset.num, where: "finding " + sec.dataset.num + " (" + ((h && h.dataset.title) || "") + ")" };
    }
    var heads = art.querySelectorAll("h1, h2, h3, h4"), last = null;
    for (var i = 0; i < heads.length; i++) {
      if (heads[i] === at || heads[i].contains(at) || (heads[i].compareDocumentPosition(at) & Node.DOCUMENT_POSITION_FOLLOWING)) last = heads[i]; else break;
    }
    var name = "the report", m = /^doc-([^-]+)-(.+)$/.exec(art.id);
    if (m) {
      var tab = document.querySelector('.tab[data-view="' + m[1] + '"]');
      name = "the tab \"" + (tab ? tab.textContent.trim().replace(/\s*\d+$/, "") : m[1]) + "\", document \"" + m[2] + "\"";
    }
    if (!last) return { num: null, where: name };
    var title = last.dataset.num ? last.dataset.num + " " + (last.dataset.title || "") : textNodes(last).map(function (n) { return n.data; }).join("").trim();
    return { num: null, where: name + ", under the heading \"" + title.trim() + "\"" };
  }
  var BLOCK_PARENT = /^(TABLE|THEAD|TBODY|TFOOT|TR|UL|OL|DL|COLGROUP|SELECT)$/;
  function unmark(id) {
    document.querySelectorAll('mark.gra-mark[data-cid="' + id + '"]').forEach(function (m) {
      var p = m.parentNode;
      while (m.firstChild) p.insertBefore(m.firstChild, m);
      p.removeChild(m); p.normalize();
    });
  }
  // Draws a comment's highlight. Returns false when the comment's text is no longer in its article.
  function mark(c) {
    unmark(c.id);
    var art = c.scope && document.getElementById(c.scope);
    if (!art) return false;
    var nodes = textNodes(art), full = nodes.map(function (n) { return n.data; }).join("");
    var at = full.substr(c.start, c.quote.length) === c.quote ? c.start : -1;
    if (at < 0) {
      var i = full.indexOf(c.quote);
      while (i >= 0) { if (at < 0 || Math.abs(i - c.start) < Math.abs(at - c.start)) at = i; i = full.indexOf(c.quote, i + 1); }
    }
    if (at < 0) return false;
    var end = at + c.quote.length, pos = 0, parts = [];
    nodes.forEach(function (n) {
      var a = Math.max(at, pos) - pos, b = Math.min(end, pos + n.length) - pos;
      if (b > a && n.data.slice(a, b).trim() && !BLOCK_PARENT.test(n.parentNode.nodeName)) parts.push([n, a, b]);
      pos += n.length;
    });
    parts.reverse().forEach(function (p) {
      var r = document.createRange();
      r.setStart(p[0], p[1]); r.setEnd(p[0], p[2]);
      r.surroundContents(el("mark", { "class": "gra-mark", "data-cid": c.id, title: "Your comment: " + c.text }));
    });
    return true;
  }
  function markAll() { state.comments.forEach(function (c) { c.lost = !mark(c); }); }

  // ---------- the comment box ----------
  var pop = null;
  function closePop() { if (pop) { pop.remove(); pop = null; } }
  function placePop(box, rect) {
    document.body.appendChild(box);
    var w = box.offsetWidth, left = Math.max(8, Math.min(rect.left + window.scrollX, window.scrollX + document.documentElement.clientWidth - w - 8));
    box.style.left = left + "px";
    box.style.top = (rect.bottom + window.scrollY + 6) + "px";
  }
  function shortQuote(q, max) {
    q = q.replace(/\s+/g, " ").trim();
    return q.length <= max ? q : q.slice(0, Math.floor(max * 0.6)) + " [...] " + q.slice(q.length - Math.floor(max * 0.3));
  }
  // The editor for a new comment (c has no id) or for a saved one.
  function openEditor(c, rect) {
    closePop(); hideAsk();
    var ta = el("textarea", { rows: "4", "aria-label": "Your comment", placeholder: "Your comment on this text" });
    ta.value = c.text || "";
    var save = el("button", { type: "button", "class": "gra-primary", text: "Save" }), cancel = el("button", { type: "button", text: "Cancel" });
    pop = el("div", { "class": "gra-ui gra-pop", role: "dialog", "aria-label": "Comment" }, [
      el("div", { "class": "gra-where", text: "On " + c.where }),
      el("blockquote", { text: shortQuote(c.quote, 220) }), ta,
      el("div", { "class": "gra-row" }, [el("span", { "class": "gra-hint", text: "Ctrl+Enter saves" }), cancel, save])]);
    function commit() {
      var text = ta.value.trim();
      if (!text) { ta.focus(); return; }
      if (!c.id) {
        c.id = "c" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
        state.comments.push(c);
        var sel = window.getSelection(); if (sel) sel.removeAllRanges();
      }
      c.text = text; c.at = new Date().toISOString();
      c.lost = !mark(c);
      closePop(); changed();
    }
    save.addEventListener("click", commit);
    cancel.addEventListener("click", closePop);
    ta.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); commit(); }
      if (e.key === "Escape") closePop();
    });
    placePop(pop, rect);
    ta.focus();
  }
  function openComment(c, rect) {
    closePop();
    var edit = el("button", { type: "button", text: "Edit" }), del = el("button", { type: "button", text: "Delete" }), close = el("button", { type: "button", text: "Close" });
    pop = el("div", { "class": "gra-ui gra-pop", role: "dialog", "aria-label": "Your comment" }, [
      el("div", { "class": "gra-where", text: "Your comment on " + c.where }),
      el("p", { "class": "gra-text", text: c.text }),
      el("div", { "class": "gra-row" }, [del, edit, close])]);
    edit.addEventListener("click", function () { openEditor(c, rect); });
    del.addEventListener("click", function () { removeComment(c); closePop(); });
    close.addEventListener("click", closePop);
    placePop(pop, rect);
  }
  function removeComment(c) {
    unmark(c.id);
    state.comments = state.comments.filter(function (x) { return x !== c; });
    changed();
  }

  // The "Comment" button that follows a selection of the review's text.
  var ask = null, pending = null;
  function hideAsk() { if (ask) ask.hidden = true; pending = null; }
  function onSelection() {
    var sel = window.getSelection();
    if (pop && pop.querySelector("textarea")) return;
    if (!sel || sel.isCollapsed || !sel.rangeCount) { hideAsk(); return; }
    var range = sel.getRangeAt(0), d = describeRange(range);
    if (!d) { hideAsk(); return; }
    var rects = range.getClientRects(), rect = rects.length ? rects[rects.length - 1] : range.getBoundingClientRect();
    pending = { d: d, rect: { left: rect.right - 40, bottom: rect.bottom } };
    if (!ask) {
      ask = el("button", { type: "button", "class": "gra-ui gra-ask", text: "Comment", title: "Comment on the selected text" });
      ask.addEventListener("mousedown", function (e) { e.preventDefault(); });
      ask.addEventListener("click", function () { if (pending) openEditor(pending.d, pending.rect); });
      document.body.appendChild(ask);
    }
    ask.hidden = false;
    ask.style.left = Math.max(8, rect.right + window.scrollX - 40) + "px";
    ask.style.top = (rect.bottom + window.scrollY + 6) + "px";
  }

  // ---------- the text for Claude ----------
  function commentLines(c, indent) {
    return [indent + "- Comment on the text \"" + shortQuote(c.quote, 400) + "\":"]
      .concat(c.text.split("\n").map(function (l) { return indent + "  > " + l; }));
  }
  function reviewText() {
    var fs = findings(), byNum = {}, count = { fix: 0, wontfix: 0, none: 0 }, loose = [];
    fs.forEach(function (f) { byNum[f.num] = []; count[state.decisions[f.num] || "none"]++; });
    state.comments.forEach(function (c) { if (c.num && byNum[c.num]) byNum[c.num].push(c); else loose.push(c); });
    var out = ["My notes on the review page \"" + document.title + "\"" + (FULL_SHA ? " (reviewed commit " + SHA + ")" : "") + ".",
      "Each finding has my mark: to fix, wontfix, or undecided. Undecided means that I set no mark on it.",
      "Each comment gives the text of the page that I selected, and then what I say about that text.",
      "",
      "Marks: " + count.fix + " to fix, " + count.wontfix + " wontfix, " + count.none + " undecided. Comments: " + state.comments.length + ".",
      "", "## Findings", ""];
    fs.forEach(function (f) {
      out.push("- " + f.num + " [" + (DEC_WORD[state.decisions[f.num]] || "undecided") + "] " + f.title);
      byNum[f.num].forEach(function (c) { out.push.apply(out, commentLines(c, "  ")); });
    });
    if (loose.length) {
      out.push("", "## Comments outside the findings", "");
      loose.forEach(function (c) { out.push("- In " + c.where + ":"); out.push.apply(out, commentLines(c, "  ")); });
    }
    return out.join("\n") + "\n";
  }
  function toast(msg) {
    var t = el("div", { "class": "toast", role: "status", text: msg });
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 2600);
  }
  function manualCopy(text) {
    var ta = el("textarea", { readonly: "", "aria-label": "Text to copy" });
    ta.value = text;
    var close = el("button", { type: "button", "class": "fold-btn", text: "Close" });
    var box = el("div", { "class": "copybox" }, [el("div", null, [
      el("p", { style: "margin:0", text: "The browser did not allow the copy. The text is selected: press Ctrl+C or Cmd+C, then paste it to Claude." }), ta, close])]);
    close.addEventListener("click", function () { box.remove(); });
    document.body.appendChild(box);
    ta.focus(); ta.select();
  }
  function copyReview() {
    var text = reviewText(), msg = "Copied your notes. Paste them to Claude.";
    if (db) writeNow();
    try { navigator.clipboard.writeText(text).then(function () { toast(msg); }, function () { manualCopy(text); }); }
    catch (e) { manualCopy(text); }
  }

  // ---------- the bar and the list of comments ----------
  var bar = null, list = null;
  function goTo(c) {
    var art = document.getElementById(c.scope);
    var hash = "#" + (c.num ? "s" + c.num : art && art.id !== "report-doc" ? art.id.replace(/^doc-/, "") : "report");
    if (location.hash === hash) window.dispatchEvent(new Event("hashchange")); else location.hash = hash;
    setTimeout(function () {
      var m = document.querySelector('mark.gra-mark[data-cid="' + c.id + '"]');
      if (!m) return;
      for (var p = m.parentElement; p; p = p.parentElement) if (p.nodeName === "DETAILS") p.open = true;
      m.scrollIntoView({ block: "center" });
      openComment(c, m.getBoundingClientRect());
    }, 120);
  }
  function drawList() {
    list.innerHTML = "";
    if (!state.comments.length) { list.appendChild(el("p", { "class": "gra-hint", text: "No comments yet. Select text in the review, then press Comment." })); return; }
    state.comments.forEach(function (c) {
      var go = el("button", { type: "button", "class": "gra-item" }, [
        el("span", { "class": "gra-where", text: c.where + (c.lost ? " (this text is no longer on the page)" : "") }),
        el("span", { "class": "gra-q", text: "\"" + shortQuote(c.quote, 120) + "\"" }),
        el("span", { "class": "gra-text", text: c.text })]);
      go.addEventListener("click", function () { list.hidden = true; goTo(c); });
      list.appendChild(go);
    });
  }
  function drawBar() {
    if (!bar) return;
    var n = { fix: 0, wontfix: 0, none: 0 };
    findings().forEach(function (f) { n[state.decisions[f.num] || "none"]++; });
    document.getElementById("gra-counts").textContent = n.fix + " to fix, " + n.wontfix + " wontfix, " + n.none + " undecided, "
      + state.comments.length + (state.comments.length === 1 ? " comment" : " comments");
    if (!list.hidden) drawList();
  }
  function buildBar() {
    list = el("div", { "class": "gra-list", id: "gra-list", hidden: "" });
    var counts = el("button", { type: "button", id: "gra-counts", "class": "gra-counts", title: "Show your comments", "aria-controls": "gra-list" });
    var copy = el("button", { type: "button", id: "gra-copy", "class": "gra-primary", text: "Copy my notes for Claude",
                              title: "Copy every mark and comment as text. Paste the text to Claude." });
    counts.addEventListener("click", function () { list.hidden = !list.hidden; if (!list.hidden) drawList(); });
    copy.addEventListener("click", copyReview);
    bar = el("div", { "class": "gra-ui gra-bar", role: "region", "aria-label": "Your notes on this review" }, [
      list, el("div", { "class": "gra-row" }, [counts, copy]), el("div", { "class": "gra-hint", id: "gra-status", text: statusText })]);
    document.body.appendChild(bar);
    drawBar();
  }

  var CSS = [
    ".gra-dec { display: inline-flex; border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }",
    ".gra-dec button { font: 500 12px/1 var(--font-sans); color: var(--muted); background: none; border: 0; padding: 4px 8px; cursor: pointer; white-space: nowrap; }",
    ".gra-dec button + button { border-left: 1px solid var(--line); }",
    ".gra-dec button:hover { color: var(--ink); }",
    ".gra-dec button[data-dec=fix][aria-pressed=true] { background: #b4530a; color: #fff; }",
    ".gra-dec button[data-dec=wontfix][aria-pressed=true] { background: #56606e; color: #fff; }",
    "section.finding.gra-fix { box-shadow: inset 3px 0 0 #b4530a; }",
    "section.finding.gra-wontfix { box-shadow: inset 3px 0 0 #56606e; }",
    "section.finding.gra-wontfix > h2 > a, section.finding.gra-wontfix > h3 > a { text-decoration: line-through; }",
    "mark.gra-mark { background: rgba(245, 190, 40, 0.42); color: inherit; border-bottom: 2px solid #c98a00; cursor: pointer; border-radius: 2px; }",
    ".gra-ask { position: absolute; z-index: 55; font: 600 12px/1 var(--font-sans); padding: 6px 10px; border-radius: 6px; border: 1px solid var(--accent); background: var(--accent); color: var(--surface); cursor: pointer; box-shadow: 0 2px 8px rgba(0,0,0,0.25); }",
    ".gra-pop { position: absolute; z-index: 56; width: min(420px, calc(100vw - 16px)); display: grid; gap: 8px; padding: 12px; background: var(--surface); color: var(--ink); border: 1px solid var(--line); border-radius: 10px; box-shadow: 0 6px 24px rgba(0,0,0,0.28); font: 14px/1.45 var(--font-sans); }",
    ".gra-pop blockquote { margin: 0; padding: 2px 0 2px 10px; border-left: 3px solid #c98a00; color: var(--muted); font-size: 13px; max-height: 6em; overflow: auto; }",
    ".gra-pop textarea { width: 100%; box-sizing: border-box; font: 14px/1.45 var(--font-sans); background: var(--bg); color: var(--ink); border: 1px solid var(--line); border-radius: 6px; padding: 8px; resize: vertical; }",
    ".gra-text { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }",
    ".gra-where { font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }",
    ".gra-hint { font-size: 12px; color: var(--muted); margin: 0; }",
    ".gra-row { display: flex; gap: 8px; align-items: center; justify-content: flex-end; flex-wrap: wrap; }",
    ".gra-row .gra-hint { margin-right: auto; }",
    ".gra-pop button, .gra-bar button { font: 500 13px/1 var(--font-sans); padding: 7px 10px; border-radius: 6px; border: 1px solid var(--line); background: var(--surface); color: var(--ink); cursor: pointer; }",
    ".gra-pop button:hover, .gra-bar button:hover { border-color: var(--accent); }",
    ".gra-pop button.gra-primary, .gra-bar button.gra-primary { background: var(--accent); border-color: var(--accent); color: var(--surface); font-weight: 600; }",
    ".gra-bar { position: fixed; right: 12px; bottom: 12px; z-index: 50; display: grid; gap: 6px; padding: 8px 10px; max-width: calc(100vw - 24px); box-sizing: border-box; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: 0 4px 18px rgba(0,0,0,0.22); font-family: var(--font-sans); }",
    ".gra-bar .gra-counts { font-variant-numeric: tabular-nums; }",
    ".gra-bar #gra-status { text-align: right; }",
    ".gra-list { display: grid; gap: 6px; width: min(460px, calc(100vw - 46px)); max-height: 50vh; overflow: auto; }",
    ".gra-bar button.gra-item { display: grid; gap: 3px; text-align: left; line-height: 1.4; font-weight: 400; }",
    ".gra-q { color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }",
    "@media print { .gra-bar, .gra-ask, .gra-pop { display: none; } }"
  ].join("\n");

  // ---------- boot ----------
  document.head.appendChild(el("style", { text: CSS }));
  buildDecisions(); drawDecisions(); markAll(); buildBar();
  var selTimer = null;
  document.addEventListener("selectionchange", function () { clearTimeout(selTimer); selTimer = setTimeout(onSelection, 180); });
  document.addEventListener("click", function (e) {
    var m = e.target.closest && e.target.closest("mark.gra-mark");
    if (m) {
      var sel = window.getSelection();
      if (sel && !sel.isCollapsed) return;
      var c = state.comments.filter(function (x) { return x.id === m.dataset.cid; })[0];
      if (c) openComment(c, m.getBoundingClientRect());
      return;
    }
    if (pop && !pop.contains(e.target) && !(e.target.closest && e.target.closest(".gra-ui")) && !pop.querySelector("textarea")) closePop();
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && pop && !pop.querySelector("textarea")) closePop(); });

  // The artifact's database, when the page has one. A read comes first; notes changed in this browser and not yet
  // saved there win over what the database holds.
  if (window.claude && window.claude.use) {
    window.claude.use("db").then(function (ns) {
      if (!ns) return;
      return ns.doc(DOC_PATH).get().then(function (snap) {
        db = ns;
        if (state.dirty) { writeNow(); return; }
        if (!snap.exists) { setStatus("Saved where Claude can read it"); return; }
        var remote = clean(snap.data() || {});
        state.comments.forEach(function (c) { unmark(c.id); });
        state = remote; state.dirty = false;
        saveLocal(); drawDecisions(); markAll(); drawBar();
        setStatus("Saved where Claude can read it");
      });
    }).catch(function () { /* the browser's copy stays */ });
  }

  window.ReviewNotes = { text: reviewText, state: function () { return state; } };
})();
