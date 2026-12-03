// Legacy oracle by record and replay, for TypeScript and JavaScript: the counterpart of recording.clj.
//
// The original code runs once, in a process of its own, on generated cases, and what it does is saved as data. Each
// check then runs the current code alone, in a fresh process, on the same cases and compares.
//
// An oracle spec is a module (oracle/spec.ts) with these exports:
//
//   cases    a fast-check arbitrary of one case: plain data (see canon.mjs, decode)
//   fixed    optional: an array of hand-chosen cases, recorded before the generated ones
//   observe  (case, { attempt }) => observation, or a promise of one: runs the code on the case and returns
//            everything a caller can observe. `attempt` captures a call's value, console output and exception.
//
// Cases run in order in one process, so state the code keeps between calls evolves the same way when recording and
// when replaying. Observations compare by their canonical encoding (canon.mjs).
//
// Run by a TypeScript-capable runtime, from the project's root (oracle.sh does this):
//
//   bun recording.mjs record oracle/spec.ts oracle/recording.jsonl N SEED
//   bun recording.mjs replay oracle/spec.ts oracle/recording.jsonl [N | fixed]
import { execFileSync } from "node:child_process";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { format } from "node:util";

import { canonical, decode, encode, firstDifference } from "./canon.mjs";

const CONSOLE_OUT = ["log", "info", "debug", "trace", "dir", "table"];
const CONSOLE_ERR = ["error", "warn"];

/**
 * Calls f, awaiting a promise it returns, with console output and writes to process.stdout and process.stderr
 * captured. Returns {value, out, err}, or {thrown, out, err} where thrown is the exception itself: canon.mjs encodes an
 * Error by its class and own enumerable properties, never its message or stack, because V8's messages quote the
 * source expression ("task.refs is not iterable"), and a rename changes them. With {messages: true}, a thrown
 * Error's message is kept as `message`.
 */
export async function attempt(f, { messages = false } = {}) {
  const out = [], err = [];
  const saved = new Map();
  const replace = (obj, key, fn) => {
    saved.set([obj, key], obj[key]);
    obj[key] = fn;
  };
  for (const m of CONSOLE_OUT) replace(console, m, (...a) => void out.push(format(...a) + "\n"));
  for (const m of CONSOLE_ERR) replace(console, m, (...a) => void err.push(format(...a) + "\n"));
  replace(process.stdout, "write", (chunk) => (out.push(String(chunk)), true));
  replace(process.stderr, "write", (chunk) => (err.push(String(chunk)), true));
  let r;
  try {
    r = { value: await f() };
  } catch (e) {
    r = { thrown: e };
    if (messages && e instanceof Error) r.message = e.message;
  } finally {
    for (const [[obj, key], v] of saved) obj[key] = v;
  }
  return { ...r, out: out.join(""), err: err.join("") };
}

/**
 * N cases from the arbitrary, the same N for the same SEED: case i is the value fast-check's i-th run of
 * fc.assert(..., {seed: SEED}) generates, so early cases are biased small, as fast-check biases its runs. Case i does
 * not depend on N.
 */
export function generateCases(fc, arbitrary, n, seed) {
  const out = [];
  if (n > 0) fc.check(fc.property(arbitrary, (c) => void out.push(c)), { seed, numRuns: n });
  return out;
}

async function loadSpec(path) {
  const spec = await import(pathToFileURL(resolve(path)).href);
  for (const name of ["cases", "observe"]) {
    if (!(name in spec)) throw new Error(`${path} exports no ${name}`);
  }
  return spec;
}

async function loadFastCheck() {
  const require = createRequire(resolve("package.json"));
  const fc = await import(pathToFileURL(require.resolve("fast-check")).href);
  return fc.default?.check ? fc.default : fc;
}

function gitHead() {
  try {
    return execFileSync("git", ["rev-parse", "HEAD"], { encoding: "utf8" }).trim();
  } catch {
    return null;
  }
}

/** The encoding of a case, after checking that it decodes back to a value with the same encoding. */
function encodeCase(c, i) {
  const e = encode(c);
  let back;
  try {
    back = canonical(decode(e));
  } catch (err) {
    throw new Error(`case ${i}: ${err.message}`);
  }
  if (back !== JSON.stringify(e)) throw new Error(`case ${i} is not plain data: it does not survive a round trip`);
  return e;
}

export async function record(specPath, path, n, seed) {
  const spec = await loadSpec(specPath);
  const fixed = spec.fixed ?? [];
  const cases = [...fixed, ...generateCases(await loadFastCheck(), spec.cases, n, seed)];
  const lines = [JSON.stringify({ spec: specPath, seed, n, fixed: fixed.length, baseCommit: gitHead() })];
  for (const [i, c] of cases.entries()) {
    const e = encodeCase(c, i);
    // The observation runs on the decoded case, as replay does, so both see the same value.
    lines.push(JSON.stringify({ case: e, obs: encode(await spec.observe(decode(e), { attempt })) }));
  }
  writeFileSync(path, lines.join("\n") + "\n");
  return { recorded: cases.length, fixed: fixed.length, path };
}

/**
 * The recording at PATH as {header, rows}. Throws when a row is not a recorded case or the number of rows is not the
 * number the header promises: a recording damaged that way would let a replay pass without checking every case.
 */
export function readRecording(path) {
  const [header, ...lines] = readFileSync(path, "utf8").split("\n").filter((l) => l.length > 0);
  const rows = lines.map((line, i) => {
    let r;
    try {
      r = JSON.parse(line);
    } catch {
      r = null;
    }
    if (r === null || typeof r !== "object" || !("case" in r) || !("obs" in r)) {
      throw new Error(`${path} is damaged: row ${i + 1} is not a recorded case: ${line.slice(0, 200)}`);
    }
    return r;
  });
  const h = JSON.parse(header);
  const expected = h.n + (h.fixed ?? 0);
  if (rows.length !== expected) {
    throw new Error(`${path} is damaged: the header promises ${expected} cases, it has ${rows.length}`);
  }
  return { header: h, rows };
}

/**
 * Runs observe on the first N recorded cases (all without N; the fixed ones when N is "fixed"), in recorded order,
 * and compares each observation with the recording. Returns {pass: true, cases} or the first divergence.
 */
export async function replay(specPath, path, n) {
  const spec = await loadSpec(specPath);
  const { header, rows } = readRecording(path);
  const limit = n === "fixed" ? header.fixed : n;
  if (limit != null && limit > rows.length) throw new Error(`asked for ${limit} cases; the recording has ${rows.length}`);
  const todo = limit == null ? rows : rows.slice(0, limit);
  for (const [i, row] of todo.entries()) {
    const actual = encode(await spec.observe(decode(row.case), { attempt }));
    if (JSON.stringify(actual) !== JSON.stringify(row.obs)) {
      return { pass: false, cases: i + 1, index: i, case: row.case, expected: row.obs, actual,
               at: firstDifference(row.obs, actual) };
    }
  }
  return { pass: true, cases: todo.length };
}

const abbreviate = (x) => {
  const s = JSON.stringify(x);
  return s.length > 2000 ? s.slice(0, 2000) + " ..." : s;
};

async function main([cmd, specPath, path, n, seed]) {
  if (cmd === "record") {
    console.log(JSON.stringify(await record(specPath, path, Number(n), Number(seed))));
    return 0;
  }
  if (cmd === "replay") {
    const r = await replay(specPath, path, n === "fixed" ? "fixed" : n ? Number(n) : undefined);
    if (r.pass) {
      console.log(`ORACLE-PASSED ${r.cases} cases`);
      return 0;
    }
    console.log(`ORACLE-DIVERGED at case ${r.index}, first difference at ${r.at}`);
    console.log(`case:     ${abbreviate(r.case)}`);
    console.log(`expected: ${abbreviate(r.expected)}`);
    console.log(`actual:   ${abbreviate(r.actual)}`);
    return 1;
  }
  console.error("usage: recording.mjs record SPEC PATH N SEED | replay SPEC PATH [N | fixed]");
  return 2;
}

if (process.argv[1] && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  // Exit explicitly: code under test may leave timers or handles open.
  main(process.argv.slice(2)).then((code) => process.exit(code), (e) => {
    console.error(e?.stack ?? e);
    process.exit(2);
  });
}
