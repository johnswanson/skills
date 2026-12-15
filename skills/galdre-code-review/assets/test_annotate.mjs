// Checks the reader's notes (annotate.js) on a built review page in a headless browser, with a stand-in for the
// artifact's database.
// usage: CHROME=/path/to/chrome-headless-shell node test_annotate.mjs PAGE_DIR
//   PAGE_DIR: a folder with the built page as index.html. The page needs three findings and one tab beside the report.
// It writes shot-*.png beside PAGE_DIR. It cannot reach the real database, a real clipboard paste, or a Claude session.
import { spawn } from "node:child_process";
import fs from "node:fs";
const out = process.argv[2], port = 8793, dport = 9335;
const srv = spawn("python3", ["-m", "http.server", String(port), "--bind", "127.0.0.1"], { cwd: out, stdio: "ignore" });
const chrome = spawn(process.env.CHROME,
  ["--no-sandbox", "--remote-debugging-port=" + dport, "--user-data-dir=" + out + "/../chrome-profile-annotate", "--window-size=1500,1000", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let fail = 0;
const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) fail++; };
try {
  let tabs; for (let i = 0; i < 40; i++) { try { tabs = await (await fetch(`http://127.0.0.1:${dport}/json`)).json(); break; } catch (e) { await sleep(250); } }
  const ws = new WebSocket(tabs.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  let id = 0; const wait = {}; const errs = [];
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id && wait[d.id]) wait[d.id](d); if (d.method === "Runtime.exceptionThrown") errs.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text); };
  const send = (method, params = {}) => new Promise(r => { wait[++id] = r; ws.send(JSON.stringify({ id, method, params })); });
  const ev = async expr => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${expr}})()`, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails)); return r.result.result.value; };
  await send("Runtime.enable"); await send("Page.enable");
  // The stand-in database keeps its documents in localStorage under "stubdb", so that they outlast a reload.
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `
    (function(){ var load=function(){try{return JSON.parse(localStorage.getItem("stubdb")||"{}")}catch(e){return {}}};
      window.__docs=load; window.__copied=[];
      var db={doc:function(p){return{get:function(){var d=load();return Promise.resolve({exists:p in d,data:function(){return Object.freeze(d[p])}})},
        set:function(v){var d=load();d[p]=JSON.parse(JSON.stringify(v));localStorage.setItem("stubdb",JSON.stringify(d));return new Promise(function(r){setTimeout(r,30)})}}}};
      if(!window.__nodb) window.claude={use:function(n){return new Promise(function(r){setTimeout(function(){r(n==="db"?db:null)},50)})}};
      try{Object.defineProperty(navigator,"clipboard",{value:{writeText:function(t){window.__copied.push(t);return Promise.resolve()}},configurable:true})}catch(e){}
    })();` });
  const go = async hash => { await send("Page.navigate", { url: `http://127.0.0.1:${port}/index.html#${hash}` }); await sleep(300); await send("Page.reload");
    for (let i = 0; i < 80; i++) { await sleep(250); if (await ev(`return !!window.ReviewNotes && !!document.querySelector(".gra-bar")`)) break; } await sleep(400); };
  const shot = async name => { const r = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(out + "/../" + name, Buffer.from(r.result.data, "base64")); };
  const HELP = `
    var secs=[...document.querySelectorAll('#report-doc section.finding[data-kind="finding"]')];
    var head=s=>s.querySelector(":scope > h2, :scope > h3");
    var tick=ms=>new Promise(r=>setTimeout(r,ms||60));
    var texts=root=>{var w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),o=[],n;while((n=w.nextNode()))if(n.data.trim()&&!n.parentElement.closest("button,.fstat,svg,.gra-ui"))o.push(n);return o};
    var selectIn=async(root,a,b)=>{var t=texts(root),r=document.createRange();r.setStart(t[0],Math.min(a,t[0].length-1));var l=t[t.length-1];r.setEnd(l,Math.max(1,l.length-b));
      var s=getSelection();s.removeAllRanges();s.addRange(r);await tick(350);return r.toString()};
    var openSec=async s=>{location.hash="#s"+s.dataset.num;await tick(200);};
    var comment=async(text,ctrl)=>{var ask=document.querySelector(".gra-ask");if(!ask||ask.hidden)return "no Comment button";ask.click();await tick();
      var ta=document.querySelector(".gra-pop textarea");if(!ta)return "no editor";ta.value=text;
      if(ctrl)ta.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",ctrlKey:true,bubbles:true}));else document.querySelector(".gra-pop .gra-primary").click();await tick();return "ok"};
    var para=s=>[...s.querySelectorAll("p")].find(p=>!p.closest(".gra-ui")&&texts(p).length&&p.textContent.trim().length>30);
    var st=()=>ReviewNotes.state();`;

  await ev(`localStorage.clear()`).catch(() => {});
  await go("report");
  await ev(`localStorage.clear()`); await go("report");
  const n = await ev(`${HELP} return {f:secs.length, d:document.querySelectorAll(".gra-dec").length, b:document.querySelectorAll(".gra-dec button").length, counts:document.getElementById("gra-counts").textContent, copy:document.getElementById("gra-copy").textContent};`);
  ok(n.f >= 3 && n.d === n.f && n.b === 2 * n.f, `every finding has To fix and Wontfix buttons (${n.f} findings, ${n.d} controls)`);
  ok(n.counts === `0 to fix, 0 wontfix, ${n.f} undecided, 0 comments` && /Claude/.test(n.copy), "the bar counts every finding as undecided at the start: " + n.counts);

  // marks
  const m = await ev(`${HELP} var b=(s,k)=>head(s).querySelector('.gra-dec [data-dec="'+k+'"]'); var folded=head(secs[0]).querySelector(".f-toggle").getAttribute("aria-expanded");
    b(secs[0],"fix").click(); b(secs[1],"wontfix").click(); b(secs[2],"fix").click(); b(secs[2],"fix").click(); b(secs[3]||secs[2],"wontfix").click(); b(secs[3]||secs[2],"fix").click(); await tick();
    return {dec:st().decisions, nums:secs.slice(0,4).map(s=>s.dataset.num), cls:[secs[0].classList.contains("gra-fix"),secs[1].classList.contains("gra-wontfix"),secs[2].className.includes("gra-")&&secs.length>3],
      pressed:b(secs[0],"fix").getAttribute("aria-pressed")+b(secs[0],"wontfix").getAttribute("aria-pressed"), stillFolded:head(secs[0]).querySelector(".f-toggle").getAttribute("aria-expanded")===folded};`);
  ok(m.dec[m.nums[0]] === "fix" && m.dec[m.nums[1]] === "wontfix" && (m.nums.length < 4 || (!(m.nums[2] in m.dec) && m.dec[m.nums[3]] === "fix")),
    "To fix and Wontfix set a mark, a second press clears it, the other button replaces it " + JSON.stringify(m.dec));
  ok(m.cls[0] && m.cls[1] && !m.cls[2] && m.pressed === "truefalse", "a marked finding shows its mark");
  ok(m.stillFolded, "a press on a mark button does not fold or unfold the finding");

  // a comment in a finding, over text that crosses inline elements
  const c1 = await ev(`${HELP} await openSec(secs[0]); var p=para(secs[0]); if(!p) return {r:"no paragraph"};
    var sel=await selectIn(p,3,2); var r=await comment("Is this still true after the rename?");
    var c=st().comments[0]||{}; var marks=[...document.querySelectorAll('mark.gra-mark[data-cid="'+c.id+'"]')];
    return {r, sel, quote:c.quote, num:c.num, want:secs[0].dataset.num, where:c.where, marked:marks.map(x=>x.textContent).join(""), inP:marks.every(x=>p.contains(x)), n:marks.length, ptext:p.textContent};`);
  ok(c1.r === "ok" && c1.quote && c1.quote.replace(/\s+/g, " ") === c1.sel.trim().replace(/\s+/g, " "), "a selection in a finding gives a Comment button, and the comment keeps the selected text: " + JSON.stringify((c1.quote || c1.r).slice(0, 70)));
  ok(c1.num === c1.want && c1.where.startsWith("finding " + c1.want), "the comment belongs to its finding: " + c1.where.slice(0, 70));
  ok(c1.n >= 1 && c1.inP && c1.marked.replace(/\s+/g, "") === (c1.quote || "").replace(/\s+/g, ""), `the highlight covers the selected text (${c1.n} parts)`);
  await shot("shot-annotate-finding.png");

  // a second comment in the same finding, saved with Ctrl+Enter, on a list item or a later paragraph
  const c2 = await ev(`${HELP} var cand=[...secs[0].querySelectorAll("li, td, p")].filter(x=>!x.closest(".gra-ui")&&texts(x).length&&x.textContent.trim().length>12&&!x.querySelector("mark")&&!x.closest("[hidden]"));
    var t=cand[cand.length-1]; if(!t) return {r:"no second place"}; await selectIn(t,0,0); var r=await comment("Second.\\nWith two lines.",true); return {r,n:st().comments.length};`);
  ok(c2.r === "ok" && c2.n === 2, "a second comment in the same finding, saved with Ctrl+Enter " + JSON.stringify(c2));

  // a comment outside the findings, in a document of another tab
  const c3 = await ev(`${HELP} var tab=[...document.querySelectorAll(".tab")].find(t=>t.dataset.view!=="report"); if(!tab) return {r:"no other tab"}; tab.click(); await tick(300);
    var art=[...document.querySelectorAll("#main article[id]")].find(a=>a.id!=="report-doc"&&!a.hidden&&a.offsetParent); if(!art) return {r:"no visible document"};
    var p=para(art); if(!p) return {r:"no paragraph"}; await selectIn(p,0,0); var r=await comment("A comment on the method."); var c=st().comments[st().comments.length-1];
    return {r, num:c.num, where:c.where, scope:c.scope, art:art.id, marks:document.querySelectorAll('mark.gra-mark[data-cid="'+c.id+'"]').length};`);
  ok(c3.r === "ok" && c3.num === null && c3.scope === c3.art && c3.marks >= 1, "a comment in another tab belongs to no finding and names its place: " + (c3.where || c3.r));

  // the text for Claude
  await ev(`document.getElementById("gra-copy").click(); await new Promise(r=>setTimeout(r,150));`);
  const text = await ev(`return window.__copied[window.__copied.length-1]||""`);
  const line = (num, word) => new RegExp("^- " + num.replace(".", "\\.") + " \\[" + word + "\\] \\S", "m").test(text);
  ok(line(m.nums[0], "to fix") && line(m.nums[1], "wontfix") && (m.nums.length < 4 || line(m.nums[2], "undecided")), "the copied text gives each finding its mark, and undecided for a finding with none");
  ok((text.match(/^- \d+(\.\d+)? \[(to fix|wontfix|undecided)\] /gm) || []).length === n.f, "the copied text lists every finding once");
  const i0 = text.indexOf("- " + m.nums[0] + " [to fix]"), i1 = text.indexOf("- " + m.nums[1] + " [wontfix]");
  const block = text.slice(i0, i1);
  ok(i0 >= 0 && i1 > i0 && block.includes('  - Comment on the text "') && block.includes("    > Is this still true after the rename?") && block.includes("    > With two lines."),
    "each comment stands under its finding, with the text that it is anchored to");
  ok(text.includes("## Comments outside the findings") && text.includes("- In " + c3.where + ":") && text.includes("> A comment on the method."), "a comment outside the findings is listed with its place");
  ok(/^Marks: 2 to fix, 1 wontfix, \d+ undecided\. Comments: 3\.$/m.test(text) || n.f < 4, "the copied text counts the marks and the comments");
  fs.writeFileSync(out + "/../copied-notes.txt", text);

  // saving: the database, then a reload, then a browser with no local copy
  await sleep(1300);
  const key = await ev(`return Object.keys(window.__docs())[0]||""`);
  const doc = await ev(`return window.__docs()[${JSON.stringify(key)}]||null`);
  ok(/^reviews\/[0-9a-f]{6,12}$/.test(key) && doc && doc.comments.length === 3 && doc.decisions[m.nums[0]] === "fix", "the notes are saved in the database as one document, " + key);
  ok(await ev(`return document.getElementById("gra-status").textContent`) === "Saved where Claude can read it", "the bar says that the notes are saved where Claude can read them");
  await go("report");
  const r1 = await ev(`${HELP} return {c:st().comments.length, marks:new Set([...document.querySelectorAll("mark.gra-mark")].map(x=>x.dataset.cid)).size, fix:secs[0].classList.contains("gra-fix"), lost:st().comments.filter(c=>c.lost).length};`);
  ok(r1.c === 3 && r1.marks === 3 && r1.fix && r1.lost === 0, "after a reload the marks and the three highlights are back " + JSON.stringify(r1));
  await ev(`Object.keys(localStorage).filter(k=>k!=="stubdb").forEach(k=>localStorage.removeItem(k))`);
  await go("report");
  const r2 = await ev(`${HELP} return {c:st().comments.length, marks:new Set([...document.querySelectorAll("mark.gra-mark")].map(x=>x.dataset.cid)).size, won:secs[1].classList.contains("gra-wontfix")};`);
  ok(r2.c === 3 && r2.marks === 3 && r2.won, "with no copy in the browser, the notes come back from the database " + JSON.stringify(r2));

  // open, edit and delete through the list of comments and the highlight
  const e1 = await ev(`${HELP} document.getElementById("gra-counts").click(); await tick(); var items=[...document.querySelectorAll(".gra-item")]; if(items.length!==3) return {r:"list has "+items.length};
    items[0].click(); await tick(400); var pop=document.querySelector(".gra-pop"); if(!pop) return {r:"no comment shown"};
    var shown=pop.querySelector(".gra-text").textContent, open=!secs[0].querySelector("mark.gra-mark").closest("[hidden]")&&secs[0].querySelector("mark.gra-mark").getClientRects().length>0;
    [...pop.querySelectorAll("button")].find(b=>b.textContent==="Edit").click(); await tick(); var ta=document.querySelector(".gra-pop textarea"); ta.value="Edited."; document.querySelector(".gra-pop .gra-primary").click(); await tick();
    var id=st().comments[0].id; document.querySelector('mark.gra-mark[data-cid="'+id+'"]').click(); await tick();
    var again=document.querySelector(".gra-pop .gra-text").textContent; [...document.querySelectorAll(".gra-pop button")].find(b=>b.textContent==="Delete").click(); await tick();
    return {r:"ok", shown, open, again, left:st().comments.length, marks:document.querySelectorAll('mark.gra-mark[data-cid="'+id+'"]').length, hash:location.hash};`);
  ok(e1.r === "ok" && e1.shown === "Is this still true after the rename?" && e1.open, "a comment in the list opens its finding and shows the comment " + JSON.stringify(e1.r === "ok" ? e1.hash : e1.r));
  ok(e1.again === "Edited." && e1.left === 2 && e1.marks === 0, "a press on a highlight shows the comment; Edit changes it; Delete removes it and its highlight");

  // without a database the notes stay in the browser, and the page says so
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `window.__nodb=true; delete window.claude;` });
  await go("report");
  const nd = await ev(`${HELP} return {s:document.getElementById("gra-status").textContent, c:st().comments.length};`);
  ok(nd.s.startsWith("Saved in this browser only") && nd.c === 2, "without a database the notes are kept in the browser: " + nd.s);

  // the page's own controls still work
  const own = await ev(`${HELP} var h=head(secs[1]), t=h.querySelector(".f-toggle"), was=t.getAttribute("aria-expanded"); t.click(); await tick();
    var toggled=t.getAttribute("aria-expanded")!==was; h.querySelector(".fcopy").click(); await tick(150); document.getElementById("copyall").click(); await tick(150);
    return {toggled, copied:window.__copied.length, last:(window.__copied[window.__copied.length-1]||"").length};`);
  ok(own.toggled && own.copied >= 2 && own.last > 500, "the page's own fold, Copy and Copy as text still work " + JSON.stringify(own));
  await shot("shot-annotate-end.png");
  ok(errs.length === 0, "no uncaught errors in the page" + (errs.length ? ": " + errs.slice(0, 3).join(" | ") : ""));
} catch (e) { console.log("FAIL the test script stopped: " + e.message); fail++; }
finally { chrome.kill(); srv.kill(); }
console.log(fail ? `${fail} FAILED` : "ALL PASSED");
process.exit(fail ? 1 : 0);
