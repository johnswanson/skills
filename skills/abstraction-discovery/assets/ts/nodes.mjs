// Syntax nodes per TypeScript and JavaScript file, counted as antiunify.mjs counts them: to report the size of a
// change in nodes, which lines are too coarse for.
//
//   node nodes.mjs [--base REV] [--root DIR] PATH...
//
// Without --base: each file's nodes, then the totals for source files and for test files. With --base REV: each
// file whose count differs between REV and the working tree, with both counts and the difference, then the totals.
// A file that one side lacks counts 0 there.
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";

import { isMain, isTestFile, loadTypeScript, parse, parseArgs, sourceFiles } from "./read.mjs";

/** The nodes of the syntax tree of TEXT, the source file itself not counted. */
export function countNodes(ts, path, text) {
  let n = 0;
  const visit = (x) => {
    n++;
    ts.forEachChild(x, visit);
  };
  ts.forEachChild(parse(ts, path, text), visit);
  return n;
}

const SOURCE = /\.[cm]?[jt]sx?$/;
const skipped = (p) => !SOURCE.test(p) || /\.d\.[cm]?ts$/.test(p) || p.split("/").some((s) => s === "node_modules" || (s.startsWith(".") && s !== "." && s !== ".."));

function filesAt(rev, paths) {
  const out = execFileSync("git", ["ls-tree", "-r", "--name-only", rev, "--", ...paths], { encoding: "utf8" });
  return out.split("\n").filter((p) => p && !skipped(p));
}

const show = (rev, path) => execFileSync("git", ["show", `${rev}:./${path}`], { encoding: "utf8", maxBuffer: 1 << 28 });

const USAGE = "usage: node nodes.mjs [--base REV] [--root DIR] PATH...";

if (isMain(import.meta.url)) {
  const { paths, values } = parseArgs(process.argv.slice(2), { valued: ["--base", "--root"] }, USAGE);
  const ts = loadTypeScript(values["--root"] ?? process.cwd());
  const base = values["--base"];
  const now = sourceFiles(paths.filter((p) => existsSync(p)), { tests: true });
  const atBase = new Set(base ? filesAt(base, paths) : []);
  const files = [...new Set([...now, ...atBase])].sort();
  const totals = { source: [0, 0], test: [0, 0] };
  const pad = (v, w = 8) => String(v).padStart(w);
  for (const f of files) {
    const after = existsSync(f) ? countNodes(ts, f, undefined) : 0;
    const before = base ? (atBase.has(f) ? countNodes(ts, f, show(base, f)) : 0) : after;
    const t = totals[isTestFile(f) ? "test" : "source"];
    t[0] += before;
    t[1] += after;
    if (!base) console.log(`${pad(after)}  ${f}`);
    else if (before !== after) console.log(`${pad(before)} ${pad(after)} ${pad((after - before > 0 ? "+" : "") + (after - before))}  ${f}`);
  }
  for (const [kind, [before, after]] of Object.entries(totals)) {
    if (!base) console.log(`${pad(after)}  total, ${kind} files`);
    else console.log(`${pad(before)} ${pad(after)} ${pad((after - before > 0 ? "+" : "") + (after - before))}  total, ${kind} files`);
  }
}
