// Finds "the same algorithm, subject to details" in TypeScript and JavaScript by anti-unification, as design.antiunify
// does for Clojure.
//
//   node antiunify.mjs [--subtrees] [--tests | --only-tests] [--min N] [--max-holes N] [--root DIR] PATH...
//
// The least general generalization of two syntax trees keeps what matches and puts a hole where they differ; the same
// tuple of differing parts is always the same hole. Local names match one to one wherever they first meet, so copies
// that differ only in local names are equal. A pair of bodies whose pattern is large and has few holes is a candidate for
// one higher-order function; a hole in call position is a function it would take.
//
// The report lists the sets of exact copies first, whatever their size, then groups and pairs ranked by the nodes an
// extraction would remove. Pairs that share a member and fit one pattern are a group with one pattern for all
// members. Thresholds: a pair shares at least --min nodes (default 15) and 60% of the larger side, with at most
// --max-holes holes (default 6). Only pairs sharing half the smaller side's small shapes are anti-unified; an index
// from shape to bodies finds them.
//
// With --subtrees, every subtree of --min nodes or more inside a body is a unit, a unit is never paired with a unit
// inside it, and a pair is left out when another reported pair holds both its sides. Test files are skipped unless
// --tests; --only-tests reads only them (run it with a higher --min: tests repeat setup on purpose).
import { bodies, isMain, isOperator, loadTypeScript, parseArgs, shapes, sourceFiles, text, toTree } from "./read.mjs";

export const DEFAULTS = { minShared: 15, minSimilarity: 0.6, maxHoles: 6, minOverlap: 0.5, keep: 0.8 };

// ---------------------------------------------------------------------------
// Anti-unification

/** The pattern of tree X alone: each node keeps the tree nodes it stands for, one per member, in AT. */
export const toPattern = (x) => ({ k: x.k, t: x.t, c: x.c.map(toPattern), at: [x] });

/**
 * A matcher of local names, one to one: the first time a local name of the first side meets one of the second, they
 * are paired, and each is then equal only to its partner.
 */
function renaming() {
  const fwd = new Map(), back = new Map();
  return (a, b) => {
    const fa = fwd.get(a), bb = back.get(b);
    if (fa === undefined && bb === undefined) {
      fwd.set(a, b);
      back.set(b, a);
      return true;
    }
    return fa === b && bb === a;
  };
}

/**
 * True when X (a tree node of the first side, or a pattern node whose first member is the tree node FIRST) and the
 * tree node Y head the same code: two local names only when RENAMES pairs them.
 */
const same = (x, first, y, renames) => x.k === y.k && x.t === y.t && x.c.length === y.c.length
  && (!first.local || renames(first.name, y.name));

/** The least general generalization of pattern P and tree Y: a hole wherever they differ. */
export function lgg(p, y, renames = renaming()) {
  if (!p.hole && same(p, p.at[0], y, renames)) {
    return { k: p.k, t: p.t, c: p.c.map((x, i) => lgg(x, y.c[i], renames)), at: [...p.at, y] };
  }
  return { hole: true, at: [...p.at, y] };
}

/** The shared nodes of trees A and B, without building their pattern. */
function overlapSize(a, b, renames = renaming()) {
  if (!same(a, a, b, renames)) return 0;
  let shared = 1;
  for (let i = 0; i < a.c.length; i++) shared += overlapSize(a.c[i], b.c[i], renames);
  return shared;
}

export const sharedSize = (p) => (p.hole ? 0 : p.c.reduce((s, x) => s + sharedSize(x), 1));

/**
 * The holes of pattern P, numbered in order of first appearance, one per distinct tuple of parts:
 * [{id, parts: [text per member], at: [tree per member], op}], op true when the hole is in call position.
 * Each hole place of P gets the hole's id as P.id.
 */
export function holesOf(ts, p) {
  const byKey = new Map();
  const walk = (x) => {
    if (!x.hole) return x.c.forEach(walk);
    const parts = x.at.map(text), key = parts.join("\u0000");
    if (!byKey.has(key)) byKey.set(key, { id: byKey.size + 1, parts, at: x.at, op: false });
    const h = byKey.get(key);
    h.op = h.op || x.at.some((y) => isOperator(ts, y));
    x.id = h.id;
  };
  walk(p);
  return [...byKey.values()];
}

/** The source of pattern P as member I wrote it, with each hole as ?n. Run holesOf on P first. */
export function render(p, i = 0) {
  const root = p.at[i], src = root.sf.text, start = root.node.getStart(root.sf);
  const spans = [];
  const walk = (x) => {
    if (x.hole) spans.push([x.at[i].node.getStart(x.at[i].sf), x.at[i].node.end, `?${x.id}`]);
    else x.c.forEach(walk);
  };
  walk(p);
  let out = "", at = start;
  for (const [s, e, h] of spans.sort((a, b) => a[0] - b[0])) {
    out += src.slice(at, s) + h;
    at = e;
  }
  return out + src.slice(at, root.node.end);
}

/** True when some local name of pattern P's first member has another name in a later member. */
const renamed = (p) => !p.hole
  && (p.c.length ? p.c.some(renamed) : p.at[0].local && p.at.some((y) => y.name !== p.at[0].name));

/**
 * The pair of units A and B anti-unified: {a, b, pattern, holes, shared, similarity, exact, renamed, renamesOnly}.
 * Exact when the pattern has no hole: lgg matches local names one to one, so A and B are one copy up to a one-to-one
 * renaming of locals, and renamed says whether any name differs. A hole that pairs two local names is a difference
 * (the two names are not partners), so renamesOnly is true only when every hole pairs two names and none pairs locals.
 */
export function candidate(ts, a, b) {
  const pattern = lgg(toPattern(a.tree), b.tree), holes = holesOf(ts, pattern), shared = sharedSize(pattern);
  const names = (h) => h.at.every((y) => !y.c.length && y.k === ts.SyntaxKind.Identifier);
  return { a, b, pattern, holes, shared, similarity: shared / Math.max(a.tree.size, b.tree.size), exact: !holes.length,
    renamed: !holes.length && renamed(pattern),
    renamesOnly: holes.every((h) => names(h) && !h.at.every((y) => y.local)) };
}

const inWindow = (o, sa, sb) => Math.max(sa, sb) <= Math.min(sa, sb) / o.minSimilarity;

/** The candidate for A and B when it passes the thresholds (OPTS over DEFAULTS), or null; no index needed. */
export function reported(ts, a, b, opts = {}, shapesOf = (u) => shapes(ts, u.tree)) {
  const o = { ...DEFAULTS, ...opts };
  if (Math.min(a.tree.size, b.tree.size) < o.minShared || !inWindow(o, a.tree.size, b.tree.size)) return null;
  const xa = shapesOf(a), xb = shapesOf(b);
  let common = 0;
  for (const s of xa) if (xb.has(s)) common++;
  if (common < o.minOverlap * Math.min(xa.size, xb.size)) return null;
  return passing(ts, a, b, o);
}

/** The candidate for A and B, or null when it fails a threshold. The sizes are checked before the pattern is built. */
function passing(ts, a, b, o) {
  const shared = overlapSize(a.tree, b.tree);
  if (shared < o.minShared || shared / Math.max(a.tree.size, b.tree.size) < o.minSimilarity) return null;
  const c = candidate(ts, a, b);
  return c.holes.length <= o.maxHoles ? c : null;
}

/**
 * Ranked pairs of UNITS that pass the thresholds (OPTS over DEFAULTS). Only pairs sharing at least minOverlap of the
 * smaller unit's shapes are anti-unified. They are found through an index from each shape to the units that have it:
 * such a pair must share one of the smaller unit's rarest |A| - ceil(minOverlap |A|) + 1 shapes, so only those are
 * looked up. SKIP is true of pairs not to compare.
 */
export function candidates(ts, units, opts = {}) {
  const o = { ...DEFAULTS, skip: () => false, ...opts };
  const sized = units.filter((u) => u.tree.size >= o.minShared);
  const sets = sized.map((u) => shapes(ts, u.tree));
  const df = new Map();
  for (const s of sets) for (const x of s) df.set(x, (df.get(x) ?? 0) + 1);
  const rank = new Map([...df].sort((x, y) => x[1] - y[1]).map(([k], i) => [k, i]));
  const arrays = sets.map((s) => Int32Array.from([...s].map((x) => rank.get(x))).sort());
  const index = new Map();
  arrays.forEach((xs, i) => xs.forEach((r) => {
    if (!index.has(r)) index.set(r, []);
    index.get(r).push(i);
  }));
  const larger = (i, j) => arrays[j].length > arrays[i].length || (arrays[j].length === arrays[i].length && j > i);
  const common = (x, y) => {
    let i = 0, j = 0, n = 0;
    while (i < x.length && j < y.length) {
      if (x[i] === y[j]) (i++, j++, n++);
      else if (x[i] < y[j]) i++;
      else j++;
    }
    return n;
  };
  const out = [];
  for (let i = 0; i < sized.length; i++) {
    const xa = arrays[i], na = xa.length, prefix = Math.min(na, na - Math.ceil(o.minOverlap * na) + 1);
    const seen = new Set();
    for (let r = 0; r < prefix; r++) {
      for (const j of index.get(xa[r])) {
        if (seen.has(j) || !larger(i, j)) continue;
        seen.add(j);
        const a = sized[i], b = sized[j];
        if (!inWindow(o, a.tree.size, b.tree.size) || o.skip(a, b) || common(xa, arrays[j]) < o.minOverlap * na) continue;
        const c = passing(ts, a, b, o);
        if (c) out.push(c);
      }
    }
  }
  return out.sort((x, y) => y.shared - x.shared || x.holes.length - y.holes.length);
}

// ---------------------------------------------------------------------------
// Subtrees

const contains = (a, b) => a.file === b.file && a.node.pos <= b.node.pos && b.node.end <= a.node.end;
export const nested = (a, b) => contains(a, b) || contains(b, a);

/**
 * Every subtree of at least MIN nodes inside BODIES, as a unit of its own: {file, line, name, kind, node, sf, tree,
 * body, parent}, its locals numbered from the subtree's own first use, parent the nearest unit around it. A body
 * inside another body is read as part of the outer one. Expression statements and parentheses are not units: the
 * expression inside is.
 */
export function subtrees(ts, bs, min) {
  const out = [];
  for (const b of bs.filter((x) => !x.nested)) {
    const walk = (x, parent) => {
      if (x.size < min || !x.c.length) return;
      let here = parent;
      if (x.k !== ts.SyntaxKind.ExpressionStatement && x.k !== ts.SyntaxKind.ParenthesizedExpression) {
        const tree = x === b.tree ? b.tree : toTree(ts, x.node, b.sf, b.declared, b.self);
        here = { file: b.file, line: b.sf.getLineAndCharacterOfPosition(x.node.getStart(b.sf)).line + 1,
          name: b.name, kind: ts.SyntaxKind[x.k], node: x.node, sf: b.sf, tree, body: b, parent };
        out.push(here);
      }
      x.c.forEach((y) => walk(y, here));
    };
    walk(b.tree, null);
  }
  out.forEach((u, i) => (u.id = i));
  return out;
}

/** CS without the pairs that another pair in CS holds: each side inside, or equal to, a side of the other pair. */
export function maximal(cs) {
  const key = (x, y) => (x.id < y.id ? `${x.id} ${y.id}` : `${y.id} ${x.id}`);
  const keys = new Set(cs.map((c) => key(c.a, c.b)));
  const ups = (u) => {
    const out = [];
    for (let x = u; x; x = x.parent) out.push(x);
    return out;
  };
  return cs.filter((c) => {
    const self = key(c.a, c.b);
    for (const x of ups(c.a)) for (const y of ups(c.b)) {
      const k = key(x, y);
      if (k !== self && keys.has(k)) return false;
    }
    return true;
  });
}

// ---------------------------------------------------------------------------
// Copies and groups

function unionFind() {
  const parent = new Map();
  const root = (x) => {
    while (parent.has(x) && parent.get(x) !== x) x = parent.get(x);
    return x;
  };
  return { root, join: (x, y) => { const a = root(x), b = root(y); if (a !== b) parent.set(a, b); } };
}

const byPlace = (x, y) => (x.file < y.file ? -1 : x.file > y.file ? 1 : x.line - y.line);

/** The exact pairs of CS joined into sets of copies: [{members, pairs}], the largest first. */
export function copies(cs) {
  const exact = cs.filter((c) => c.exact), uf = unionFind();
  exact.forEach((c) => uf.join(c.a, c.b));
  const sets = new Map();
  for (const c of exact) {
    const r = uf.root(c.a);
    if (!sets.has(r)) sets.set(r, { pairs: [], members: new Set() });
    sets.get(r).pairs.push(c);
    sets.get(r).members.add(c.a).add(c.b);
  }
  return [...sets.values()].map((s) => ({ pairs: s.pairs, members: [...s.members].sort(byPlace) }))
    .sort((x, y) => Math.max(...y.pairs.map((p) => p.shared)) - Math.max(...x.pairs.map((p) => p.shared))
      || y.members.length - x.members.length);
}

/**
 * The pairs CS joined into groups with one pattern each, as design.antiunify's group does. Exact pairs first join
 * their units into sets of copies; a set is one member. The best pair of free members seeds a group when its pattern
 * passes minShared and maxHoles. The group then takes, of the free members paired with one of its own, the one whose
 * addition keeps the most shared nodes, while the pattern keeps at least KEEP of its shared nodes. A member is in at
 * most one group. Returns {groups: [{id, members: [[unit...]...], pattern, holes, shared}], pairs}: pairs are the
 * best pair between each two members not in one group, with aGroup, bGroup, aCopies and bCopies where they apply.
 */
export function group(ts, cs, opts = {}) {
  const o = { ...DEFAULTS, ...opts }, uf = unionFind();
  cs.filter((c) => c.exact).forEach((c) => uf.join(c.a, c.b));
  const units = new Set(cs.flatMap((c) => [c.a, c.b]));
  const copiesOf = new Map();
  for (const u of units) {
    const r = uf.root(u);
    if (!copiesOf.has(r)) copiesOf.set(r, []);
    copiesOf.get(r).push(u);
  }
  const member = (u) => uf.root(u);
  const best = new Map();
  for (const c of cs) {
    const a = member(c.a), b = member(c.b);
    if (a === b) continue;
    const k = [a, b].map((m) => `${m.file}:${m.node.pos}`).sort().join(" ");
    const was = best.get(k);
    if (!was || c.shared > was.shared || (c.shared === was.shared && c.holes.length < was.holes.length)) best.set(k, c);
  }
  const between = [...best.values()].sort((x, y) => y.shared - x.shared || x.holes.length - y.holes.length);
  const nbrs = new Map();
  for (const c of between) {
    const a = member(c.a), b = member(c.b);
    if (!nbrs.has(a)) nbrs.set(a, new Set());
    if (!nbrs.has(b)) nbrs.set(b, new Set());
    nbrs.get(a).add(b);
    nbrs.get(b).add(a);
  }
  const fits = (p) => sharedSize(p) >= o.minShared && holesOf(ts, p).length <= o.maxHoles;
  const taken = new Map(), groups = [];
  for (const c of between) {
    const a = member(c.a), b = member(c.b);
    if (taken.has(a) || taken.has(b)) continue;
    let p = lgg(toPattern(a.tree), b.tree);
    if (!fits(p)) continue;
    const n = groups.length, ms = [a, b];
    taken.set(a, n).set(b, n);
    for (;;) {
      const base = sharedSize(p);
      let pick = null;
      const free = [...new Set(ms.flatMap((m) => [...(nbrs.get(m) ?? [])]))].filter((m) => !taken.has(m)).sort(byPlace);
      for (const m of free) {
        const q = lgg(p, m.tree);
        if (fits(q) && sharedSize(q) >= o.keep * base && (!pick || sharedSize(q) > sharedSize(pick[1]))) pick = [m, q];
      }
      if (!pick) break;
      taken.set(pick[0], n);
      ms.push(pick[0]);
      p = pick[1];
    }
    groups.push({ id: n, members: ms.map((m) => copiesOf.get(m).sort(byPlace)), pattern: p, holes: holesOf(ts, p),
      shared: sharedSize(p) });
  }
  const others = (m, u) => copiesOf.get(m).filter((x) => x !== u).sort(byPlace);
  const pairs = between.filter((c) => {
    const a = member(c.a), b = member(c.b);
    return !(taken.has(a) && taken.get(a) === taken.get(b));
  }).map((c) => {
    const a = member(c.a), b = member(c.b);
    return { ...c, aMember: a, bMember: b, aGroup: taken.get(a), bGroup: taken.get(b),
      aCopies: others(a, c.a), bCopies: others(b, c.b) };
  });
  return { groups, pairs };
}

// ---------------------------------------------------------------------------
// Report

const where = (u) => `${u.file}:${u.line} ${u.name}${u.kind ? ` > ${u.kind}` : ""}`;
const clip = (s, n = 120) => {
  const t = s.replace(/\s+/g, " ").trim();
  return t.length > n ? `${t.slice(0, n - 1)}…` : t;
};
const indent = (s) => s.split("\n").map((l) => `    ${l}`).join("\n");

function printHoles(holes) {
  for (const h of holes) console.log(`    ?${h.id} = ${h.parts.map((x) => clip(x)).join(" | ")}${h.op ? "   <- pass as a function" : ""}`);
}

function printPair(c, prefix, notes) {
  console.log(`${prefix}${where(c.a)}  ~  ${where(c.b)}   shared=${c.shared} similarity=${c.similarity.toFixed(2)}`
    + `${c.renamesOnly ? "  [renames only: likely exact duplicate]" : ""}`);
  console.log("  pattern:");
  console.log(indent(render(c.pattern)));
  printHoles(c.holes);
  notes.forEach((n) => console.log(`   ${n}`));
  console.log();
}

/** Each set of exact copies once; three or more sets between the same files are one entry. Returns the entries. */
export function reportCopies(sets) {
  const files = (s) => [...new Set(s.members.map((m) => m.file))].sort().join("\n");
  const byFiles = new Map();
  for (const s of sets) {
    if (!byFiles.has(files(s))) byFiles.set(files(s), []);
    byFiles.get(files(s)).push(s);
  }
  const most = (ss) => Math.max(...ss.flatMap((s) => s.pairs.map((p) => p.shared)));
  const entries = [...byFiles].flatMap(([fs, ss]) => (ss.length >= 3 ? [[fs.split("\n"), ss]] : ss.map((s) => [null, [s]])))
    .sort((x, y) => most(y[1]) - most(x[1]));
  for (const [fs, ss] of entries) {
    if (fs) {
      console.log(`== ${ss.length} sets of exact copies between the same ${fs.length} files:`);
      fs.forEach((f) => console.log(`   ${f}`));
      for (const s of ss) {
        console.log(`     ${[...new Set(s.members.map((m) => m.name))].join(", ")}  lines ${s.members.map((m) => m.line).join(", ")}, `
          + `${most([s])} nodes`);
      }
    } else {
      const s = ss[0], best = s.pairs.reduce((x, y) => (y.shared > x.shared ? y : x));
      console.log(`== ${s.members.length} copies, ${best.shared} nodes${s.pairs.some((p) => p.renamed) ? ", up to the names of locals" : ""}`);
      s.members.forEach((m) => console.log(`   ${where(m)}`));
      console.log("  pattern:");
      console.log(indent(render(best.pattern)));
    }
    console.log();
  }
  return entries.length;
}

/** The groups and pairs, ranked by shared nodes times one less than the members, with related entries and families. */
export function reportGrouped({ groups, pairs }) {
  const score = ([kind, x]) => x.shared * (kind === "group" ? x.members.length - 1 : 1);
  const entries = [...groups.map((g) => ["group", g]), ...pairs.map((p) => ["pair", p])]
    .sort((x, y) => score(y) - score(x) || x[1].holes.length - y[1].holes.length)
    .map((e, i) => [...e, i + 1]);
  const number = new Map(entries.filter(([k]) => k === "group").map(([, g, n]) => [g.id, n]));
  const related = new Map();
  const relate = (g, n) => {
    if (!related.has(g)) related.set(g, new Set());
    related.get(g).add(n);
  };
  const uf = unionFind(), firstPair = new Map();
  for (const [kind, x, n] of entries) {
    if (kind !== "pair") continue;
    const ga = x.aGroup, gb = x.bGroup;
    if (ga !== undefined) [n, gb !== undefined ? number.get(gb) : null].filter((v) => v !== null).forEach((v) => relate(ga, v));
    if (gb !== undefined) [n, ga !== undefined ? number.get(ga) : null].filter((v) => v !== null).forEach((v) => relate(gb, v));
    for (const g of [ga, gb]) if (g !== undefined) uf.join(n, number.get(g));
    for (const m of [x.aMember, x.bMember]) {
      if (firstPair.has(m)) uf.join(n, firstPair.get(m));
      else firstPair.set(m, n);
    }
  }
  const family = new Map();
  for (const [, , n] of entries) {
    const r = uf.root(n);
    if (!family.has(r)) family.set(r, []);
    family.get(r).push(n);
  }
  const familyLine = (n, direct) => {
    const f = family.get(uf.root(n)).sort((x, y) => x - y);
    return f.length > direct + 1 ? `family (${f.length} entries): ${f.map((x) => `#${x}`).join(", ")}` : null;
  };
  for (const [kind, x, n] of entries) {
    if (kind === "pair") {
      const notes = [];
      if (x.aGroup !== undefined) notes.push(`left side is in group #${number.get(x.aGroup)}`);
      if (x.bGroup !== undefined) notes.push(`right side is in group #${number.get(x.bGroup)}`);
      if (x.aCopies.length) notes.push(`left has exact copies: ${x.aCopies.map(where).join(", ")}`);
      if (x.bCopies.length) notes.push(`right has exact copies: ${x.bCopies.map(where).join(", ")}`);
      const f = familyLine(n, new Set([x.aGroup, x.bGroup].filter((g) => g !== undefined)).size);
      if (f) notes.push(f);
      printPair(x, `#${n}  `, notes);
    } else {
      console.log(`== #${n} group of ${x.members.length}, shared=${x.shared} holes=${x.holes.length}`);
      x.members.forEach((m) => console.log(`   ${m.map(where).join("  =  ")}`));
      console.log("  pattern:");
      console.log(indent(render(x.pattern)));
      printHoles(x.holes);
      const r = [...(related.get(x.id) ?? [])].sort((a, b) => a - b);
      if (r.length) console.log(`   related: ${r.map((v) => `#${v}`).join(", ")}`);
      const f = familyLine(n, r.length);
      if (f) console.log(`   ${f}`);
      console.log();
    }
  }
  return [groups.length, pairs.length];
}

const USAGE = "usage: node antiunify.mjs [--subtrees] [--tests | --only-tests] [--min N] [--max-holes N] [--root DIR] PATH...";

if (isMain(import.meta.url)) {
  const { paths, flags, values } = parseArgs(process.argv.slice(2),
    { flags: ["--subtrees", "--tests", "--only-tests"], valued: ["--min", "--max-holes", "--root"] }, USAGE);
  const ts = loadTypeScript(values["--root"] ?? process.cwd());
  const opts = { minShared: Number(values["--min"] ?? DEFAULTS.minShared), maxHoles: Number(values["--max-holes"] ?? DEFAULTS.maxHoles) };
  if (!(opts.minShared > 0) || !(opts.maxHoles >= 0)) {
    console.error(USAGE);
    process.exit(2);
  }
  const files = sourceFiles(paths, { tests: flags.has("--tests"), onlyTests: flags.has("--only-tests") });
  const bs = bodies(ts, files);
  let cs;
  if (flags.has("--subtrees")) {
    const us = subtrees(ts, bs, opts.minShared);
    console.error(`comparing ${us.length} subtrees of ${bs.length} bodies in ${files.length} files`);
    cs = maximal(candidates(ts, us, { ...opts, skip: nested }));
  } else {
    console.error(`comparing ${bs.length} bodies in ${files.length} files`);
    cs = candidates(ts, bs, { ...opts, skip: nested });
  }
  console.log("EXACT COPIES (the same code up to the names of locals), largest first:\n");
  const sets = copies(cs), n = reportCopies(sets);
  console.log("GROUPS AND PAIRS, ranked by shared nodes times one less than the members:\n");
  const [ng, np] = reportGrouped(group(ts, cs, opts));
  console.log(`${sets.length} sets of exact copies in ${n} entries, ${ng} groups, ${np} pairs`);
}
