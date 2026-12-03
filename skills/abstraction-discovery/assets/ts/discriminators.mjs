// Finds one value tested in many places in TypeScript and JavaScript, as design.discriminators does for Clojure: the
// shotgun-surgery smell, and a source of variation axes that anti-unification cannot see.
//
//   node discriminators.mjs [--tests] [--root DIR] PATH...
//
// A discrimination is a test of a subject against a constant: `x.status === "open"` (or ==, !==, !=), a `case` of
// `switch (order.status)`, `["a", "b"].includes(x.kind)`. A constant is a string, number or boolean literal, or a
// member of a capitalized object (`Kind.Card`, an enum). The subject is normalized so that one thing reached two ways
// groups together: `order.status`, `line["status"]` and `this.status` are `.status`; `kindOf(x)` is `kindOf()`;
// `x.getKind()` is `.getKind()`; a bare name is itself. `typeof x === "string"` is a type test and is left out.
//
// Subjects are ranked by how many definitions test them; a definition is the outermost named function around the
// test, or the file's top-level code. A subject tested across unrelated parts of the code is split into families:
// values tested together in one definition belong to one family. A family whose definitions span several files is
// marked "across files", unless they are in one folder or a parent and child folder.
import { relative } from "node:path";

import { bodies, isMain, loadTypeScript, parse, parseArgs, sourceFiles } from "./read.mjs";

function strip(ts, e) {
  while (ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e) || ts.isAsExpression(e)
    || ts.isTypeAssertionExpression(e) || ts.isSatisfiesExpression?.(e)) e = e.expression;
  return e;
}

/** The constant E stands for, as text, or null. */
function constant(ts, e, sf) {
  e = strip(ts, e);
  if (ts.isStringLiteral(e) || ts.isNoSubstitutionTemplateLiteral(e)) return JSON.stringify(e.text);
  if (ts.isNumericLiteral(e)) return e.text;
  if (ts.isPrefixUnaryExpression(e) && e.operator === ts.SyntaxKind.MinusToken && ts.isNumericLiteral(e.operand)) {
    return `-${e.operand.text}`;
  }
  if (e.kind === ts.SyntaxKind.TrueKeyword || e.kind === ts.SyntaxKind.FalseKeyword) return e.getText(sf);
  if (ts.isPropertyAccessExpression(e) && ts.isIdentifier(e.expression) && /^[A-Z]/.test(e.expression.text)) {
    return e.getText(sf);
  }
  return null;
}

/** [subject key, local?] of the tested expression E. */
function subjectKey(ts, e, sf) {
  e = strip(ts, e);
  if (ts.isPropertyAccessExpression(e)) return [`.${e.name.text}`, false];
  if (ts.isElementAccessExpression(e) && ts.isStringLiteralLike(e.argumentExpression)) return [`.${e.argumentExpression.text}`, false];
  if (ts.isCallExpression(e)) {
    const f = strip(ts, e.expression);
    if (ts.isIdentifier(f) && e.arguments.length <= 1) return [`${f.text}()`, false];
    if (ts.isPropertyAccessExpression(f) && e.arguments.length === 0) return [`.${f.name.text}()`, false];
  }
  if (ts.isIdentifier(e)) return [e.text, true];
  return [e.getText(sf).replace(/\s+/g, " ").slice(0, 60), false];
}

const EQUALITY = new Set(["===", "==", "!==", "!="]);

/** Every discrimination in source file SF: [{node, subject, value, local}]. */
function testsIn(ts, sf) {
  const out = [];
  const add = (node, subj, value) => {
    const [subject, local] = subjectKey(ts, subj, sf);
    out.push({ node, subject, value, local });
  };
  const visit = (n) => {
    if (ts.isBinaryExpression(n) && EQUALITY.has(ts.tokenToString(n.operatorToken.kind))) {
      const l = strip(ts, n.left), r = strip(ts, n.right), cl = constant(ts, l, sf), cr = constant(ts, r, sf);
      if (!ts.isTypeOfExpression(l) && !ts.isTypeOfExpression(r)) {
        if (cr !== null && cl === null) add(n, l, cr);
        else if (cl !== null && cr === null) add(n, r, cl);
      }
    } else if (ts.isSwitchStatement(n) && !ts.isTypeOfExpression(strip(ts, n.expression))) {
      for (const clause of n.caseBlock.clauses) {
        const c = ts.isCaseClause(clause) ? constant(ts, clause.expression, sf) : null;
        if (c !== null) add(clause, n.expression, c);
      }
    } else if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && n.expression.name.text === "includes"
      && n.arguments.length === 1 && ts.isArrayLiteralExpression(strip(ts, n.expression.expression))) {
      for (const el of strip(ts, n.expression.expression).elements) {
        const c = constant(ts, el, sf);
        if (c !== null) add(n, n.arguments[0], c);
      }
    }
    ts.forEachChild(n, visit);
  };
  visit(sf);
  return out;
}

/** Every discrimination under FILES, one per site: {file, def, subject, value, local}. */
export function discriminations(ts, files) {
  const sites = [];
  for (const path of files) {
    const outer = bodies(ts, [path]).filter((b) => !b.nested);
    const sf = outer[0]?.sf ?? parse(ts, path), file = relative(process.cwd(), path);
    for (const t of testsIn(ts, sf)) {
      const b = outer.find((x) => x.node.pos <= t.node.pos && t.node.end <= x.node.end);
      sites.push({ file, def: b ? b.name : "(top level)", subject: t.subject, value: t.value, local: t.local });
    }
  }
  return sites;
}

const qualified = (s) => `${s.file}#${s.def}`;
const intersect = (a, b) => new Set([...a].filter((x) => b.has(x)));
const folders = (f) => f.split("/").slice(0, -1);

/** True when files A and B are in one folder, or in a folder and its parent. */
function near(a, b) {
  const [upper, lower] = [folders(a), folders(b)].sort((x, y) => x.length - y.length);
  return lower.length - upper.length <= 1 && upper.every((s, i) => s === lower[i]);
}

/** The families of FAMS that definition G joins: those holding most of its values, as design.discriminators decides. */
function joined(g, fams) {
  const cands = fams.filter((f) => 2 * intersect(g.values, f.values).size > g.values.size);
  if (cands.length < 2) return cands;
  const own = (f) => {
    const others = new Set(cands.filter((x) => x !== f).flatMap((x) => [...x.values]));
    return [...intersect(g.values, f.values)].filter((v) => !others.has(v));
  };
  const distinct = cands.filter((f) => own(f).length);
  if (distinct.length) return distinct;
  return cands.filter((f) => [...f.files].some((x) => near([...g.files][0], x)));
}

/** The sites SS of one subject split into families: [{values, definitions, files, tested: Map(def -> values)}]. */
export function families(ss) {
  const byDef = new Map();
  for (const s of ss) {
    if (!byDef.has(qualified(s))) byDef.set(qualified(s), []);
    byDef.get(qualified(s)).push(s);
  }
  const seeds = [...byDef].sort((x, y) => y[1].length - x[1].length).map(([d, s]) => {
    const vs = new Set(s.map((x) => x.value));
    return { values: vs, definitions: new Set([d]), files: new Set([s[0].file]), tested: new Map([[d, vs]]) };
  });
  let fams = [];
  for (const g of seeds) {
    const into = new Set(joined(g, fams));
    const merged = [g, ...into].reduce((a, b) => ({
      values: new Set([...a.values, ...b.values]), definitions: new Set([...a.definitions, ...b.definitions]),
      files: new Set([...a.files, ...b.files]), tested: new Map([...a.tested, ...b.tested]) }));
    fams = [...fams.filter((f) => !into.has(f)), merged];
  }
  return fams.sort((x, y) => y.definitions.size - x.definitions.size);
}

const numbers = (vs) => [...vs].every((v) => /^-?[0-9]/.test(v));
const sorted = (vs) => [...vs].sort();

function acrossFiles(f) {
  const fs = [...f.files];
  return fs.length > 1 && !fs.every((a) => fs.every((b) => near(a, b)));
}

const USAGE = "usage: node discriminators.mjs [--tests] [--root DIR] PATH...";

if (isMain(import.meta.url)) {
  const { paths, flags, values } = parseArgs(process.argv.slice(2), { flags: ["--tests"], valued: ["--root"] }, USAGE);
  const ts = loadTypeScript(values["--root"] ?? process.cwd());
  const sites = discriminations(ts, sourceFiles(paths, { tests: flags.has("--tests") }));
  const bySubject = new Map();
  for (const s of sites) {
    if (!bySubject.has(s.subject)) bySubject.set(s.subject, []);
    bySubject.get(s.subject).push(s);
  }
  const rows = [...bySubject].map(([subject, ss]) => ({ subject, ss, definitions: sorted(new Set(ss.map(qualified))),
    values: sorted(new Set(ss.map((s) => s.value))) }))
    .sort((x, y) => y.definitions.length - x.definitions.length || y.ss.length - x.ss.length);
  for (const { subject, ss, definitions, values: vs } of rows) {
    if (definitions.length < 2 && ss.length < 3) continue;
    console.log(`${subject.padEnd(24)} tested in ${definitions.length} definition(s), ${ss.length} site(s), values ${vs.join(" ")}`);
    const fams = families(ss);
    if (fams.length === 1) {
      if (acrossFiles(fams[0]) && !numbers(fams[0].values)) console.log(`  [across files: ${sorted(fams[0].files).join(", ")}]`);
      definitions.forEach((d) => console.log(`     ${d}`));
    } else {
      console.log(`  ${fams.length} families of values (one idiom repeated):`);
      for (const f of fams) {
        const note = numbers(f.values) ? "   [numbers: bounds or counts, rarely kinds]"
          : acrossFiles(f) ? `   [across files: ${sorted(f.files).join(", ")}]` : "";
        console.log(`    family ${sorted(f.values).join(" ")}${note}`);
        for (const d of sorted(f.definitions)) {
          const tv = f.tested.get(d);
          console.log(`       ${d}${tv.size === f.values.size ? "" : `  ${sorted(tv).join(" ")}`}`);
        }
      }
    }
  }
}
