// Lists functions in different TypeScript and JavaScript files whose names are the same or nearly the same, as
// design.namesakes does for Clojure: a starting point for one job done in different code. Two files that each define
// `fetchJson`, or `retry` and `withRetry`, often hold two versions of one job, written apart and never compared. The
// name is only a hint: reading decides.
//
//   node namesakes.mjs [--top N] [--tests] [--root DIR] PATH...
//
// The functions read are top-level function declarations and functions bound to a top-level name; methods are left
// out (one method name in many classes is usually an interface). A name is split into words at case changes, _, -
// and digits, lower-cased, with a plural s dropped from a word of more than three letters. A word is weighted by its
// rarity, log(N / df) over the distinct names. Names with the same words are one set; a longer name joins the set of
// a shorter name whose words it holds and that carries at least 70% of its weight and a weight of 2. A set needs two
// files and a word of three letters or more, and is ranked by the weight of its words times the log of its files.
//
// A set none of whose functions is called by name in the code read, and whose bodies are unrelated (similarity of
// their small shapes below 0.6), is listed after the others, marked registered (passed as a value) or never referred
// to. Then pairs of functions whose doc comments share rare words are listed, when their names are not in one set.
import { existsSync } from "node:fs";
import { relative } from "node:path";

import { bodies, isMain, loadTypeScript, moduleImports, parse, parseArgs, shapes, sourceFiles } from "./read.mjs";

/** The words of name NM. */
export function words(nm) {
  return new Set(nm.replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
    .split(/[^A-Za-z]+/).filter(Boolean).map((w) => w.toLowerCase())
    .map((w) => (w.length > 3 && w.endsWith("s") && !w.endsWith("ss") ? w.slice(0, -1) : w)));
}

function docOf(ts, n, sf) {
  let st = n;
  while (st.parent && !ts.isSourceFile(st.parent)) st = st.parent;
  const ranges = ts.getLeadingCommentRanges(sf.text, st.pos) ?? [];
  const doc = ranges.map((r) => sf.text.slice(r.pos, r.end)).join("\n").replace(/^\s*(\/\*\*?|\*\/|\*|\/\/)/gm, " ");
  return doc.trim() || null;
}

/** The top-level functions in FILES: {file, line, name, doc, body}. */
export function definitions(ts, files) {
  return bodies(ts, files)
    .filter((b) => !b.nested && !b.name.includes(".") && !b.name.includes("(")
      && (ts.isFunctionDeclaration(b.node) || ts.isVariableDeclaration(b.node.parent)))
    .map((b) => ({ file: b.file, line: b.line, name: b.name, doc: docOf(ts, b.node, b.sf), body: b }));
}

/** Functions that call the functions given to them: a function passed to one of these is used as if called by name. */
const APPLYING = new Set(["map", "flatMap", "filter", "forEach", "reduce", "reduceRight", "some", "every", "find",
  "findIndex", "findLast", "findLastIndex", "sort", "toSorted", "then", "catch", "finally", "from", "replace",
  "replaceAll", "setTimeout", "setInterval", "queueMicrotask", "call", "apply", "bind"]);

/**
 * {called, referred}: sets of "file#name" over FILES. Called: by name in call position, or passed to a function that
 * calls it (APPLYING). Referred to: used as a value in any other way, which is how a handler is registered. An
 * imported name resolves through the file's relative imports, any other name to the file itself.
 */
export function uses(ts, files) {
  const known = new Set(files.map((f) => relative(process.cwd(), f)));
  const called = new Set(), referred = new Set();
  for (const path of files) {
    const sf = parse(ts, path), file = relative(process.cwd(), path), { names, spaces } = moduleImports(ts, sf, file, known);
    const res = (e) => {
      if (ts.isIdentifier(e)) return names.get(e.text) ?? `${file}#${e.text}`;
      if (ts.isPropertyAccessExpression(e) && ts.isIdentifier(e.expression) && spaces.has(e.expression.text)) {
        return `${spaces.get(e.expression.text)}#${e.name.text}`;
      }
      return null;
    };
    const visit = (n) => {
      if (ts.isCallExpression(n) || ts.isNewExpression(n)) {
        const k = res(n.expression);
        if (k) called.add(k);
        const f = n.expression, applies = (ts.isPropertyAccessExpression(f) && APPLYING.has(f.name.text))
          || (ts.isIdentifier(f) && APPLYING.has(f.text));
        for (const a of n.arguments ?? []) {
          const r = res(a);
          if (r) (applies ? called : referred).add(r);
        }
      } else if (ts.isPropertyAssignment(n) || ts.isShorthandPropertyAssignment(n) || ts.isArrayLiteralExpression(n)
        || ts.isExportSpecifier(n) || ts.isJsxExpression(n)) {
        const xs = ts.isArrayLiteralExpression(n) ? n.elements : [n.initializer ?? n.name ?? n.expression];
        for (const x of xs) {
          const r = x && res(x);
          if (r) referred.add(r);
        }
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
  }
  return { called, referred };
}

/** {word: weight} over the distinct names of DEFS. */
function weights(defs) {
  const names = [...new Set(defs.map((d) => d.name))], df = new Map();
  for (const nm of names) for (const w of words(nm)) df.set(w, (df.get(w) ?? 0) + 1);
  return new Map([...df].map(([w, d]) => [w, Math.log(Math.max(names.length, 2) / d)]));
}

/** Sets of DEFS in different files with the same or similar names, most telling first. */
export function namesakes(defs, { minShare = 0.7, minWeight = 2.0 } = {}) {
  const w = weights(defs), weight = (ws) => [...ws].reduce((s, x) => s + (w.get(x) ?? 0), 0);
  const byWords = new Map();
  for (const d of defs) {
    const k = [...words(d.name)].sort().join(" ");
    if (!byWords.has(k)) byWords.set(k, []);
    byWords.get(k).push(d);
  }
  const keys = [...byWords.keys()].map((k) => new Set(k.split(" ").filter(Boolean)));
  const keyOf = (s) => [...s].sort().join(" ");
  const telling = (ws) => [...ws].filter((x) => x.length > 2);
  const index = new Map();
  for (const k of keys) for (const x of k) (index.get(x) ?? index.set(x, []).get(x)).push(k);
  const parent = new Map();
  for (const k of keys) {
    const wk = weight(k);
    const cands = [...new Set([...k].flatMap((x) => index.get(x)))].filter((s) => s.size < k.size
      && [...s].every((x) => k.has(x)) && telling(s).length && weight(s) >= minWeight && weight(s) >= minShare * wk)
      .sort((a, b) => weight(b) - weight(a) || keyOf(a).localeCompare(keyOf(b)));
    if (cands.length) parent.set(keyOf(k), keyOf(cands[0]));
  }
  const root = (k) => {
    while (parent.has(k)) k = parent.get(k);
    return k;
  };
  const sets = new Map();
  for (const k of keys) {
    const r = root(keyOf(k));
    if (!sets.has(r)) sets.set(r, []);
    sets.get(r).push(...byWords.get(keyOf(k)));
  }
  const filesOf = (ms) => new Set(ms.map((m) => m.file)).size;
  return [...sets].map(([r, ms]) => {
    const members = ms.sort((a, b) => a.file.localeCompare(b.file) || a.line - b.line);
    const names = new Map();
    for (const m of members) names.set(m.name, (names.get(m.name) ?? 0) + 1);
    const ws = new Set(r.split(" ").filter(Boolean));
    return { names, members, words: ws, weight: weight(ws) };
  }).filter((s) => filesOf(s.members) > 1 && telling(s.words).length)
    .sort((a, b) => b.weight * Math.log(filesOf(b.members)) - a.weight * Math.log(filesOf(a.members)));
}

/**
 * How alike the bodies of MEMBERS are: for each member, the best Jaccard similarity of its small shapes with a member
 * in another file, averaged over the members.
 */
export function similarity(ts, members) {
  const ss = members.map((m) => shapes(ts, m.body.tree));
  const jac = (a, b) => {
    let n = 0;
    for (const x of a) if (b.has(x)) n++;
    return a.size && b.size ? n / (a.size + b.size - n) : 0;
  };
  const best = members.map((m, i) => Math.max(0, ...members.map((o, j) => (o.file !== m.file ? jac(ss[i], ss[j]) : 0))));
  return best.reduce((s, x) => s + x, 0) / Math.max(1, members.length);
}

const docWords = (doc) => new Set((doc?.toLowerCase().match(/[a-z][a-z0-9-]+/g) ?? []).filter((x) => x.length >= 4));

/** Pairs of DEFS in different files whose doc comments share at least MIN_SHARED rare words, by weighted Jaccard. */
export function docPairs(defs, { minScore = 0.35, minShared = 3 } = {}) {
  const ds = defs.filter((d) => docWords(d.doc).size), dw = ds.map((d) => docWords(d.doc));
  const df = new Map();
  for (const s of dw) for (const x of s) df.set(x, (df.get(x) ?? 0) + 1);
  const w = (x) => Math.log(Math.max(ds.length, 2) / df.get(x)), total = (s) => [...s].reduce((a, x) => a + w(x), 0);
  const index = new Map();
  dw.forEach((s, i) => s.forEach((x) => (index.get(x) ?? index.set(x, []).get(x)).push(i)));
  const out = [];
  ds.forEach((d, i) => {
    const ws = [...dw[i]].sort((a, b) => w(b) - w(a) || a.localeCompare(b)), wi = total(ws);
    const prefix = [];
    let rest = wi;
    for (const x of ws) {
      if (rest < minScore * wi) break;
      prefix.push(x);
      rest -= w(x);
    }
    for (const j of new Set(prefix.flatMap((x) => index.get(x)))) {
      if (j <= i || ds[j].file === d.file) continue;
      const shared = [...dw[i]].filter((x) => dw[j].has(x)), sw = total(shared);
      const score = sw / (wi + total(dw[j]) - sw);
      if (shared.length >= minShared && score >= minScore) out.push({ a: d, b: ds[j], score, shared: shared.sort((x, y) => w(y) - w(x)) });
    }
  });
  return out.sort((x, y) => y.score - x.score);
}

const where = (d) => `${d.file}:${d.line} ${d.name}`;
const USAGE = "usage: node namesakes.mjs [--top N] [--tests] [--root DIR] PATH...";

if (isMain(import.meta.url)) {
  const { paths, flags, values } = parseArgs(process.argv.slice(2), { flags: ["--tests"], valued: ["--top", "--root"] }, USAGE);
  const ts = loadTypeScript(values["--root"] ?? process.cwd());
  const top = Number(values["--top"] ?? 40);
  const files = sourceFiles(paths.filter((p) => existsSync(p)), { tests: flags.has("--tests") });
  const defs = definitions(ts, files), all = namesakes(defs), { called, referred } = uses(ts, files);
  const key = (m) => `${m.file}#${m.name}`;
  const sets = [], uncalled = [];
  for (const s of all) (s.members.some((m) => called.has(key(m))) || similarity(ts, s.members) >= 0.6 ? sets : uncalled).push(s);
  const printSet = ({ names, members }) => {
    console.log(`== ${[...names].map(([nm, c]) => (c > 1 ? `${nm} x${c}` : nm)).join(", ")}   (${members.length} definitions in ${new Set(members.map((m) => m.file)).size} files)`);
    for (const d of members) {
      // a wrapper and what it wraps share a name without doing one job twice
      const calls = [...names.keys()].filter((nm) => nm !== d.name && d.body.node.getText(d.body.sf).match(new RegExp(`\\b${nm.replace(/[$]/g, "\\$&")}\\s*\\(`)));
      console.log(`   ${where(d)}${calls.length ? `  [calls ${calls.join(", ")}]` : ""}`);
    }
    console.log();
  };
  console.error(`read ${defs.length} function definitions`);
  console.log("SAME OR SIMILAR NAMES in different files, most specific and widest first:\n");
  sets.slice(0, top).forEach(printSet);
  console.log(`${sets.length} sets; ${Math.min(top, sets.length)} shown\n`);
  console.log("NEVER CALLED BY NAME in the code read, with unrelated bodies: handlers and entry points that a convention");
  console.log("names alike, or code called only from outside these paths. Read a set here when its members could share a job:\n");
  for (const s of uncalled.slice(0, top)) {
    console.log(s.members.some((m) => referred.has(key(m))) ? "[registered: referred to as a value, not called]"
      : "[never referred to in the code read: dead code, or called from outside it]");
    printSet(s);
  }
  console.log(`${uncalled.length} sets; ${Math.min(top, uncalled.length)} shown\n`);
  const setOf = new Map();
  all.forEach((s, i) => s.members.forEach((m) => setOf.set(m.name, i)));
  const docs = docPairs(defs).filter(({ a, b }) => !(setOf.has(a.name) && setOf.get(a.name) === setOf.get(b.name)));
  // the same comment pasted onto many functions is one entry, not one per pair
  const same = new Map();
  const identical = (d) => docWords(d.a.doc).size === docWords(d.b.doc).size && d.shared.length === docWords(d.a.doc).size;
  for (const p of docs.filter(identical)) {
    const k = [...docWords(p.a.doc)].sort().join(" ");
    if (!same.has(k)) same.set(k, new Set());
    same.get(k).add(p.a).add(p.b);
  }
  const copyOf = new Map();
  for (const [k, ms] of same) for (const m of ms) copyOf.set(m, k);
  const seen = new Set(), pairs = [];
  for (const d of docs.filter((x) => !identical(x))) {
    const k = [d.a, d.b].map((m) => copyOf.get(m) ?? where(m)).sort().join("\u0000");
    if (!seen.has(k)) (seen.add(k), pairs.push(d));
  }
  const entries = [...[...same].map(([k, ms]) => ({ score: 1, members: [...ms], shared: k.split(" ") })),
    ...pairs.map((d) => ({ score: d.score, members: [d.a, d.b], shared: d.shared }))];
  const show = (m) => where(m) + (copyOf.has(m) ? ` (and ${same.get(copyOf.get(m)).size - 1} more with this comment)` : "");
  console.log("DOC COMMENTS that share rare words, under names in different sets:\n");
  for (const { score, members, shared } of entries.slice(0, top)) {
    if (members.length === 2 && score < 1) console.log(`${score.toFixed(2)}  ${show(members[0])}  ~  ${show(members[1])}`);
    else {
      console.log(`1.00  the same words in ${members.length} doc comments:`);
      members.forEach((m) => console.log(`        ${where(m)}`));
    }
    console.log(`    ${shared.slice(0, 10).join(" ")}\n`);
  }
  console.log(`${entries.length} entries; ${Math.min(top, entries.length)} shown`);
}
