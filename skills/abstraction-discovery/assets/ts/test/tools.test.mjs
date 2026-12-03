// The TypeScript tools on small folders. Run from this folder, after `bun install`: node --test.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { fileURLToPath } from "node:url";

import { candidate } from "../antiunify.mjs";
import { bodies, loadTypeScript } from "../read.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const TOOL = (name) => join(HERE, "..", `${name}.mjs`);

// Under .scratch/ (never /tmp), so that the tools find this folder's typescript.
mkdirSync(join(HERE, ".scratch"), { recursive: true });
const dirs = [];
after(() => dirs.forEach((d) => rmSync(d, { recursive: true, force: true })));

function folder(files) {
  const dir = mkdtempSync(join(HERE, ".scratch", "t-"));
  dirs.push(dir);
  write(dir, files);
  return dir;
}

function write(dir, files) {
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(dir, path)), { recursive: true });
    writeFileSync(join(dir, path), text);
  }
}

function run(tool, dir, ...args) {
  const r = spawnSync("node", [TOOL(tool), ...args], { cwd: dir, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout;
}

const section = (out, title) => out.split(/\n(?=[A-Z][A-Z ]+[(:,])/).find((s) => s.startsWith(title)) ?? "";

const TOTAL = (name, items, sum, item, call) => `export function ${name}(${items}: number[]): number {
  let ${sum} = 0;
  for (const ${item} of ${items}) {
    ${sum} += ${call}(${item}) * 2;
  }
  return ${sum} + ${call}(0);
}
`;

test("antiunify: functions that differ only in local names are one set of exact copies", () => {
  const dir = folder({ "src/a.ts": TOTAL("totalA", "items", "s", "x", "price"),
    "src/b.ts": TOTAL("totalB", "xs", "t", "y", "price"), "src/c.ts": TOTAL("totalC", "vs", "u", "z", "price") });
  const exact = section(run("antiunify", dir, "src"), "EXACT COPIES");
  assert.match(exact, /== 3 copies, \d+ nodes/);
  assert.match(exact, /src\/a\.ts:1 totalA\n {3}src\/b\.ts:1 totalB\n {3}src\/c\.ts:1 totalC/);
  assert.match(run("antiunify", dir, "src"), /1 sets of exact copies in 1 entries, 0 groups, 0 pairs/);
});

test("antiunify: a set of exact copies says whether the names of locals differ", () => {
  const renamed = folder({ "src/a.ts": TOTAL("totalA", "items", "s", "x", "price"),
    "src/b.ts": TOTAL("totalB", "xs", "t", "y", "price") });
  assert.match(section(run("antiunify", renamed, "src"), "EXACT COPIES"), /== 2 copies, \d+ nodes, up to the names of locals\n/);
  const verbatim = folder({ "src/a.ts": TOTAL("totalA", "items", "s", "x", "price"),
    "src/b.ts": TOTAL("totalB", "items", "s", "x", "price") });
  assert.match(section(run("antiunify", verbatim, "src"), "EXACT COPIES"), /== 2 copies, \d+ nodes\n/);
});

const SUM = (name, params, terms) => `export function ${name}(n: number, ${params}): number {
  const m = n * 2;
  if (m > 0) return n + m + ${terms};
  return 0;
}
`;

test("antiunify: one local where the other copy has two is not an exact copy", () => {
  const one = SUM("sumOne", "a: number[]", "first(a) + first(a)"), two = SUM("sumTwo", "x: number[], y: number[]", "first(x) + first(y)");
  // local names are paired from the earlier function, so each order tests one direction of the renaming
  for (const [text, hole] of [[one + two, "?1 = a | y"], [two + one, "?1 = y | a"]]) {
    const out = run("antiunify", folder({ "src/a.ts": text }), "src");
    assert.match(out, /0 sets of exact copies in 0 entries/);
    assert.doesNotMatch(section(out, "EXACT COPIES"), /sum(One|Two)/);
    assert.ok(out.includes(`    ${hole}\n`), out);
    assert.doesNotMatch(out, /likely exact duplicate/);
  }
});

test("antiunify: a local kept in one place and renamed in another is not an exact copy", () => {
  const params = "a: number[], b: number[]";
  const out = run("antiunify", folder({ "src/a.ts": SUM("sumOne", params, "first(a) + first(a)")
    + SUM("sumTwo", params, "first(a) + first(b)") }), "src");
  assert.match(out, /0 sets of exact copies in 0 entries/);
  assert.ok(out.includes("    ?1 = a | b\n"), out);
});

test("antiunify: locals not renamed one to one are a difference, not a rename", () => {
  const dir = folder({ "src/a.ts": SUM("sumOne", "a: number[]", "first(a) + first(a)")
    + SUM("sumTwo", "x: number[], y: number[]", "first(x) + first(y)") + SUM("sumThree", "z: number[]", "first(z) + first(z)") });
  const ts = loadTypeScript(HERE), [one, two, three] = bodies(ts, [join(dir, "src/a.ts")]);
  const renamed = candidate(ts, one, three), differs = candidate(ts, one, two);
  assert.deepEqual([renamed.exact, renamed.renamesOnly, renamed.holes.length], [true, true, 0]);
  assert.deepEqual([differs.exact, differs.renamesOnly, differs.holes.length], [false, false, 1]);
});

test("antiunify: a near copy has one hole for a repeated difference, marked when it is a function", () => {
  const dir = folder({ "src/a.ts": TOTAL("totalA", "items", "s", "x", "price") + TOTAL("totalB", "xs", "t", "y", "cost") });
  const out = run("antiunify", dir, "src");
  assert.match(out, /== #1 group of 2, shared=\d+ holes=1\n {3}src\/a\.ts:1 totalA\n {3}src\/a\.ts:8 totalB\n/);
  assert.match(out, /\?1 = price \| cost {3}<- pass as a function\n/);
  assert.match(out, / s \+= \?1\(x\) \* 2;\n[\s\S]* return s \+ \?1\(0\);/, "the pattern shows the hole in place");
});

test("antiunify: a property name is not a local name, so two copies reading different properties differ", () => {
  // each copy has a local named like the property it reads: numbering the property as the local would make them equal
  const f = (name, key) => `export function ${name}(order: { lines: { qty: number; ${key}: number }[] }) {
  let ${key} = 0;
  for (const line of order.lines) ${key} += line.qty * line.${key} + 1;
  return ${key} > 100 ? ${key} - 10 : ${key};
}
`;
  const out = run("antiunify", folder({ "src/a.ts": f("a", "price") + f("b", "cost") }), "src");
  assert.match(out, /0 sets of exact copies/);
  assert.match(out, /\?1 = price \| cost\n/);
});

test("antiunify: local names match one to one, however many locals a hole holds before them", () => {
  const f = (name, params, args) => `export async function ${name}(repo: string, ${params}, signal: AbortSignal) {
  const result = await run(repo, [${args}], signal);
  if (result.code !== 0) throw new Error(\`failed in \${repo}: \${result.err.trim()}\`);
  return result.out.trim();
}
`;
  const out = run("antiunify", folder({ "src/a.ts": f("mergeBase", "base: string, head: string", "base, head")
    + f("resolve", "ref: string", "ref") }), "src");
  assert.match(out, /\?1 = (\[base, head\] \| \[ref\]|\[ref\] \| \[base, head\])\n/);
  assert.doesNotMatch(out, /\?2 =/, "signal and result are the same locals in both");
});

test("antiunify: three near copies are one group with one pattern", () => {
  const dir = folder({ "src/a.ts": TOTAL("totalA", "items", "s", "x", "price") + TOTAL("totalB", "xs", "t", "y", "cost")
    + TOTAL("totalC", "vs", "u", "z", "weight") });
  const out = run("antiunify", dir, "src");
  assert.match(out, /== #1 group of 3, shared=\d+ holes=1/);
  assert.match(out, /\?1 = price \| cost \| weight {3}<- pass as a function/);
  assert.match(out, /0 sets of exact copies in 0 entries, 1 groups, 0 pairs/);
});

test("antiunify: functions with little in common are not candidates", () => {
  const out = run("antiunify", folder({ "src/a.ts": TOTAL("totalA", "items", "s", "x", "price")
    + "export function greet(name: string): string {\n  return `hello ${name.trim()}, welcome back to the shop`;\n}\n" }), "src");
  assert.match(out, /0 sets of exact copies in 0 entries, 0 groups, 0 pairs/);
});

const BLOCK = (fn, extra) => `export function ${fn}(rows: string[], limit: number): void {
  ${extra}
  if (rows.length > limit) {
    console.warn("too many rows", rows.length - limit, rows.slice(0, limit).join(", "));
  }
}
`;

test("antiunify --subtrees: a statement copied into different functions is found once", () => {
  const dir = folder({ "src/a.ts": BLOCK("first", "const seen = new Set(rows);\n  if (seen.size === 0) return;")
    + BLOCK("second", "for (const r of rows) {\n    console.log(r.toUpperCase(), r.length, rows.indexOf(r));\n  }") });
  assert.match(run("antiunify", dir, "src"), /0 sets of exact copies/, "the functions as a whole are not copies");
  const out = run("antiunify", dir, "--subtrees", "src");
  assert.match(out, /== 2 copies, \d+ nodes\n {3}src\/a\.ts:4 first > IfStatement\n {3}src\/a\.ts:12 second > IfStatement\n/);
  assert.match(out, /1 sets of exact copies in 1 entries, 0 groups, 0 pairs/, "not each expression inside the if");
});

test("antiunify: test files are read with --tests, and alone with --only-tests", () => {
  const dir = folder({ "src/a.ts": TOTAL("totalA", "items", "s", "x", "price"),
    "src/a.test.ts": TOTAL("totalB", "xs", "t", "y", "price"), "src/b.test.ts": TOTAL("totalC", "vs", "u", "z", "price") });
  assert.match(run("antiunify", dir, "src"), /0 sets of exact copies/);
  assert.match(run("antiunify", dir, "--tests", "src"), /== 3 copies/);
  const only = run("antiunify", dir, "--only-tests", "src");
  assert.match(only, /== 2 copies/);
  assert.doesNotMatch(only, /src\/a\.ts:/);
});

test("antiunify: an anonymous callback is a body, named by its call", () => {
  const t = (title) => `test("${title}", () => {
  const rows = load("fixture.yaml");
  expect(rows.length).toBe(3);
  expect(rows[0].name).toBe("first");
});
`;
  const out = run("antiunify", folder({ "src/a.test.ts": t("loads") + t("loads again") }), "--tests", "src");
  assert.match(out, /src\/a\.test\.ts:1 test\("loads"\)\n {3}src\/a\.test\.ts:6 test\("loads again"\)/);
});

test("nodes: counts per file, and the change against a git revision", () => {
  const dir = folder({ "src/a.ts": "export const a = 1;\n", "src/b.ts": "export const b = [1, 2];\n" });
  const out = run("nodes", dir, "src");
  assert.match(out, /^ +\d+ {2}src\/a\.ts$/m);
  assert.match(out, /total, source files/);
  const git = (...args) => execFileSync("git", args, { cwd: dir, stdio: "pipe" });
  git("init", "-q");
  git("add", ".");
  git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base");
  write(dir, { "src/b.ts": "export const b = [1, 2, 3];\n", "src/c.ts": "export const c = 1;\n" });
  const diff = run("nodes", dir, "--base", "HEAD", "src");
  assert.match(diff, /^ +\d+ +\d+ +\+1 {2}src\/b\.ts$/m, "one more number literal");
  assert.match(diff, /^ +0 +\d+ +\+\d+ {2}src\/c\.ts$/m);
  assert.doesNotMatch(diff, /src\/a\.ts/, "an unchanged file is not listed");
});

test("discriminators: one property tested against constants in several files", () => {
  const dir = folder({
    "src/orders/view.ts": `export function label(o: { status: string }) { return o.status === "backordered" ? "late" : "ok"; }
export function icon(o: { status: string }) {
  switch (o.status) { case "open": return 1; case "backordered": return 2; default: return 0; }
}
export function isText(x: unknown) { return typeof x === "string"; }
`,
    "src/reports/late.ts": `export function late(os: { status: string }[]) { return os.filter((o) => ["backordered", "open"].includes(o.status)); }
`,
  });
  const out = run("discriminators", dir, "src");
  assert.match(out, /^\.status +tested in 3 definition\(s\), 5 site\(s\), values "backordered" "open"$/m);
  assert.match(out, /\[across files: src\/orders\/view\.ts, src\/reports\/late\.ts\]/);
  assert.doesNotMatch(out, /typeof|"string"/, "a typeof test is a type test");
});

test("discriminators: a family is across files unless its files are in one folder, or in a folder and its parent", () => {
  const f = (name) => `export function ${name}(o: { status: string }) { return o.status === "backordered" ? "late" : "ok"; }\n`;
  const marked = (files) => /across files/.test(run("discriminators", folder(Object.fromEntries(files.map((p, i) => [p, f(`f${i}`)]))), "src"));
  assert.equal(marked(["src/a/y.ts", "src/a/z.ts"]), false, "one folder");
  assert.equal(marked(["src/a/y.ts", "src/a/b/x.ts"]), false, "a folder and its parent");
  assert.equal(marked(["src/a/b.ts", "src/a/b/x.ts"]), false, "a folder and its parent, the upper file named as the folder");
  assert.equal(marked(["src/a/y.ts", "src/a/b/c/x.ts"]), true, "two folders apart");
  assert.equal(marked(["src/a/b/y.ts", "src/a/c/x.ts"]), true, "two folders of one parent");
  assert.equal(marked(["src/a/y.ts", "src/a/b/x.ts", "src/a/c/z.ts"]), true, "a folder and two folders in it");
});

test("namesakes: one name in two files, and a longer name that holds it", () => {
  const dir = folder({
    "src/a/http.ts": "export async function fetchJson(url: string) { const r = await fetch(url); return r.json(); }\n",
    "src/b/client.ts": `import { fetchJson as get } from "../a/http.js";
export async function fetchJson(u: string) { return (await fetch(u)).json(); }
export function retryRequest(n: number) { return n; }
export const x = () => get("y");
`,
    "src/c/jobs.ts": "export function retryRequests(n: number) { return n + 1; }\n",
  });
  const out = run("namesakes", dir, "src");
  assert.match(out, /== fetchJson x2 {3}\(2 definitions in 2 files\)\n {3}src\/a\/http\.ts:1 fetchJson\n {3}src\/b\/client\.ts:2 fetchJson/);
  assert.match(out, /NEVER CALLED[\s\S]*\[never referred to in the code read[^\n]*\n== retryRequest, retryRequests/);
});

test("every tool skips and names a path that is not a file, such as a symbolic link to nothing", () => {
  const dir = folder({ "src/a.ts": TOTAL("totalA", "items", "s", "x", "price"), "src/b.ts": TOTAL("totalB", "xs", "t", "y", "price") });
  // what Emacs leaves beside a file that is being edited
  symlinkSync("nobody@host.123:456", join(dir, "src/.#a.ts"));
  for (const tool of ["antiunify", "discriminators", "namesakes", "footprint", "nodes"]) {
    const r = spawnSync("node", [TOOL(tool), "src"], { cwd: dir, encoding: "utf8" });
    assert.equal(r.status, 0, `${tool}\n${r.stderr}`);
    assert.equal(r.stderr.split("skipped src/.#a.ts:").length - 1, 1, `${tool} names the path once\n${r.stderr}`);
    if (tool === "antiunify") assert.match(r.stdout, /1 sets of exact copies in 1 entries/);
  }
  const missing = spawnSync("node", [TOOL("antiunify"), "nowhere"], { cwd: dir, encoding: "utf8" });
  assert.notEqual(missing.status, 0, "a path given on the command line that does not exist is still an error");
  assert.match(missing.stderr, /ENOENT[^\n]*nowhere/);
});

// Unrelated functions, so that the keys the tested functions share are rare.
const OTHERS = { "src/other.ts": ["alpha", "beta", "gamma", "delta"].map((k) =>
  `export function ${k}(x: { ${k}: number; ${k}Max: number }) { return Math.min(x.${k}, x.${k}Max); }\n`).join("") };

test("footprint: two functions on the same properties in different code, a step-1 pair left out", () => {
  const dir = folder({ ...OTHERS,
    "src/a.ts": `export function shortLines(order: { lines: { sku: string; qty: number; onHand: number; reservedQty: number }[] }) {
  const out = [];
  for (const line of order.lines) if (line.qty > line.onHand - line.reservedQty) out.push(line.sku);
  return out;
}
`,
    "src/b.ts": `export const missing = (o: { lines: { sku: string; qty: number; onHand: number; reservedQty: number }[] }) =>
  o.lines.filter(({ qty, onHand, reservedQty }) => onHand - reservedQty < qty).map((l) => l.sku);
`,
  });
  const out = run("footprint", dir, "src");
  assert.match(out, /^0\.\d\d {2}src\/a\.ts:1 shortLines {2}~ {2}src\/b\.ts:1 missing {3}shared weight/m);
  assert.match(out, /\.reservedQty/);
  const short = (name) => `export function ${name}(order: { lines: { sku: string; qty: number; onHand: number }[] }) {
  const out = [];
  for (const line of order.lines) if (line.qty > line.onHand) out.push(line.sku);
  return out;
}
`;
  const same = folder({ ...OTHERS, "src/a.ts": short("shortLines"), "src/b.ts": short("missingLines") });
  assert.match(run("footprint", same, "src"), /0 pairs; 0 shown in 0 entries; 1 left out as step-1 pairs/);
});
