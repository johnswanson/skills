// Finds TypeScript and JavaScript functions that probably do one job in different code, as design.footprint does for
// Clojure: they use the same property names and call the same project functions, though their syntax shares nothing
// that anti-unification could see.
//
//   node footprint.mjs [--top N] [--tests] [--root DIR] PATH...
//
// The footprint of a body is a set of keys: the property names it reads or writes (`x.price`, `x["price"]`, `{ price:
// ... }`, `const { price } = x`), as .price; the short strings it uses as values ("backordered"); and the project
// functions and values it refers to, through the file's relative imports or the file's own top-level names, as
// file#name. Packages, globals and locals are left out, and so is the body's own name. A key is weighted by its rarity,
// log(N / df) over the bodies. Two bodies score the weighted Jaccard of their footprints; the search through an index
// of each body's rarest keys finds every pair that scores at least 0.3 and shares at least 3 keys.
//
// Pairs that antiunify.mjs reports (the same syntax) are left out. Pairs are ranked by the weight they share, and
// joined into families: functions connected through the top pairs are one entry. A pair where one refers to the other
// is marked: a caller and its callee share keys without doing one job.
import { existsSync } from "node:fs";
import { relative } from "node:path";

import { reported } from "./antiunify.mjs";
import { bodies, isMain, isReference, loadTypeScript, moduleImports, parseArgs, shapes, sourceFiles } from "./read.mjs";

/** The names declared at the top level of source file SF. */
function topLevelNames(ts, sf) {
  const out = new Set();
  for (const st of sf.statements) {
    if ((ts.isFunctionDeclaration(st) || ts.isClassDeclaration(st) || ts.isEnumDeclaration(st)) && st.name) out.add(st.name.text);
    if (ts.isVariableStatement(st)) {
      for (const d of st.declarationList.declarations) if (ts.isIdentifier(d.name)) out.add(d.name.text);
    }
  }
  return out;
}

/** The footprint of body B: a Set of keys. RESOLVE maps an identifier node to "file#name", or null. */
export function footprint(ts, b, resolve) {
  const out = new Set();
  const visit = (n) => {
    if (ts.isPropertyAccessExpression(n)) out.add(`.${n.name.text}`);
    else if (ts.isElementAccessExpression(n) && ts.isStringLiteralLike(n.argumentExpression)) out.add(`.${n.argumentExpression.text}`);
    else if ((ts.isPropertyAssignment(n) || ts.isShorthandPropertyAssignment(n) || ts.isMethodDeclaration(n))
      && (ts.isIdentifier(n.name) || ts.isStringLiteral(n.name))) out.add(`.${n.name.text}`);
    else if (ts.isBindingElement(n) && ts.isObjectBindingPattern(n.parent)) {
      const k = n.propertyName ?? n.name;
      if (ts.isIdentifier(k) || ts.isStringLiteral(k)) out.add(`.${k.text}`);
    } else if ((ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) && /^[A-Za-z][\w-]{1,30}$/.test(n.text)
      && !ts.isImportDeclaration(n.parent) && !ts.isElementAccessExpression(n.parent)) out.add(JSON.stringify(n.text));
    else if (ts.isIdentifier(n) && isReference(ts, n)) {
      const r = resolve(n);
      if (r) out.add(r);
    }
    ts.forEachChild(n, visit);
  };
  for (const p of b.node.parameters) visit(p);
  visit(b.node.body);
  return out;
}

/** The outermost bodies under FILES, each with keys (its footprint) and own (the "file#name" it defines, or null). */
export function footprints(ts, files) {
  const known = new Set(files.map((f) => relative(process.cwd(), f)));
  const bs = bodies(ts, files).filter((b) => !b.nested), byFile = new Map();
  for (const b of bs) (byFile.get(b.file) ?? byFile.set(b.file, []).get(b.file)).push(b);
  const out = [];
  for (const [file, fbs] of byFile) {
    const sf = fbs[0].sf, { names, spaces } = moduleImports(ts, sf, file, known), own = topLevelNames(ts, sf);
    const resolve = (id) => {
      const p = id.parent;
      if (ts.isPropertyAccessExpression(p) && p.expression === id && spaces.has(id.text)) return `${spaces.get(id.text)}#${p.name.text}`;
      if (names.has(id.text)) return names.get(id.text);
      return own.has(id.text) ? `${file}#${id.text}` : null;
    };
    for (const b of fbs) {
      const self = own.has(b.name) ? `${file}#${b.name}` : null, keys = footprint(ts, b, resolve);
      // a local that shadows a top-level name resolves to the top-level name: a small error
      keys.delete(self);
      out.push({ ...b, keys, own: self });
    }
  }
  return out;
}

const defOf = (b) => `${b.file}#${b.name}`;

/** Pairs of FPS scoring at least MIN_SCORE and sharing at least MIN_SHARED keys, ranked by the weight they share. */
export function pairs(fps, { minScore = 0.3, minShared = 3, skip = () => false } = {}) {
  fps = fps.filter((f) => f.keys.size >= minShared);
  const df = new Map();
  for (const f of fps) for (const k of f.keys) df.set(k, (df.get(k) ?? 0) + 1);
  const w = (k) => Math.log(fps.length / df.get(k));
  const sorted = fps.map((f) => [...f.keys].sort((a, b) => w(b) - w(a) || a.localeCompare(b)));
  const total = sorted.map((ks) => ks.reduce((s, k) => s + w(k), 0));
  const index = new Map();
  sorted.forEach((ks, i) => ks.forEach((k) => (index.get(k) ?? index.set(k, []).get(k)).push(i)));
  const best = new Map();
  fps.forEach((a, i) => {
    const ks = sorted[i], need = (1 - minScore) * total[i];
    let acc = 0, prefix = 0;
    while (prefix < ks.length && acc <= need) acc += w(ks[prefix++]);
    for (const j of new Set(ks.slice(0, prefix).flatMap((k) => index.get(k)))) {
      if (j <= i) continue;
      const b = fps[j];
      if (defOf(a) === defOf(b)) continue;
      const shared = ks.filter((k) => b.keys.has(k)), sw = shared.reduce((s, k) => s + w(k), 0);
      const score = sw / (total[i] + total[j] - sw);
      if (score < minScore || shared.length < minShared || skip(a, b)) continue;
      const key = [defOf(a), defOf(b)].sort().join("\u0000");
      if (!best.has(key) || best.get(key).weight < sw) best.set(key, { a, b, score, weight: sw, shared });
    }
  });
  return [...best.values()].sort((x, y) => y.weight - x.weight);
}

/** The first N entries of the ranked pairs PS, pairs joined into families of connected functions. */
export function families(ps, n) {
  const parent = new Map(), order = [];
  const root = (x) => {
    while (parent.get(x) !== x) x = parent.get(x);
    return x;
  };
  for (const p of ps) {
    const a = defOf(p.a), b = defOf(p.b);
    const nFams = new Set([...parent.keys()].map(root)).size;
    if (!parent.has(a) && !parent.has(b) && nFams >= n) break;
    if (!parent.has(a)) parent.set(a, a);
    if (!parent.has(b)) parent.set(b, b);
    const ra = root(a), rb = root(b);
    if (ra !== rb) parent.set(ra, rb);
    order.push(p);
  }
  const fams = new Map();
  for (const p of order) {
    const r = root(defOf(p.a));
    if (!fams.has(r)) fams.set(r, []);
    fams.get(r).push(p);
  }
  return [...fams.values()].map((pairs) => ({ pairs, members: [...new Map(pairs.flatMap((p) => [p.a, p.b]).map((m) => [defOf(m), m])).values()]
    .sort((x, y) => x.file.localeCompare(y.file) || x.line - y.line) }));
}

const where = (b) => `${b.file}:${b.line} ${b.name}`;
const USAGE = "usage: node footprint.mjs [--top N] [--tests] [--root DIR] PATH...";

if (isMain(import.meta.url)) {
  const { paths, flags, values } = parseArgs(process.argv.slice(2), { flags: ["--tests"], valued: ["--top", "--root"] }, USAGE);
  const ts = loadTypeScript(values["--root"] ?? process.cwd());
  const top = Number(values["--top"] ?? 30);
  const fps = footprints(ts, sourceFiles(paths.filter((p) => existsSync(p)), { tests: flags.has("--tests") }));
  console.error(`comparing ${fps.length} bodies`);
  const shapeSets = new Map(), shapesOf = (u) => shapeSets.get(u) ?? shapeSets.set(u, shapes(ts, u.tree)).get(u);
  let leftOut = 0;
  const ps = pairs(fps, { skip: (a, b) => (reported(ts, a, b, {}, shapesOf) ? (leftOut++, true) : false) });
  const calls = (a, b) => (b.own && a.keys.has(b.own)) || (a.own && b.keys.has(a.own));
  const fams = families(ps, top);
  for (const { members, pairs: fp } of fams) {
    if (fp.length === 1) {
      const { a, b, score, weight, shared } = fp[0];
      console.log(`${score.toFixed(2)}  ${where(a)}  ~  ${where(b)}   shared weight ${weight.toFixed(1)}${calls(a, b) ? "  [one calls the other]" : ""}`);
      console.log(`    ${shared.slice(0, 12).join(" ")}${shared.length > 12 ? ` ... (${shared.length})` : ""}`);
    } else {
      const files = new Set(members.map((m) => m.file)), freq = new Map();
      for (const p of fp) for (const k of p.shared) freq.set(k, (freq.get(k) ?? 0) + 1);
      console.log(`== family of ${members.length} definitions, ${fp.length} pairs, in ${files.size} file${files.size === 1 ? "" : "s"}; best ${fp[0].score.toFixed(2)}`);
      members.forEach((m) => console.log(`   ${where(m)}`));
      console.log(`    shared most: ${[...freq].sort((x, y) => y[1] - x[1]).slice(0, 12).map(([k]) => k).join(" ")}`);
      const cs = fp.filter((p) => calls(p.a, p.b)).length;
      if (cs) console.log(`    ${cs} of its pairs are a caller and its callee`);
    }
    console.log();
  }
  console.log(`${ps.length} pairs; ${fams.reduce((s, f) => s + f.pairs.length, 0)} shown in ${fams.length} entries; ${leftOut} left out as step-1 pairs`);
}
