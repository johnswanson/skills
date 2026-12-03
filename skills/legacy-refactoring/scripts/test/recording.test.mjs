// Record and replay, in processes of their own, as oracle.sh runs them.
// Run from scripts/, after `bun install` in test/: node --test test/*.test.mjs, or bun test test/.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { fileURLToPath } from "node:url";

import { attempt, generateCases } from "../recording.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const RECORDING = join(HERE, "..", "recording.mjs");
mkdirSync(join(HERE, ".scratch"), { recursive: true });
const dir = mkdtempSync(join(HERE, ".scratch", "rec-"));
after(() => rmSync(dir, { recursive: true, force: true }));
const fc = createRequire(join(HERE, "package.json"))("fast-check");

const SPEC = `import fc from "fast-check";
import { clamp } from "./subject.mjs";
export const fixed = [{ x: 5, hi: 5 }];
export const cases = fc.record({ x: fc.integer({ min: -3, max: 12 }), hi: fc.integer({ min: 0, max: 10 }) });
export async function observe({ x, hi }, { attempt }) {
  return { result: await attempt(() => clamp(x, hi)) };
}
`;
const SUBJECT = `export function clamp(x, hi) {
  if (x < 0) throw Object.assign(new RangeError("negative: " + x), { code: "NEG" });
  console.log("clamp", x);
  return x > hi ? hi : x;
}
`;

// Record and replay in the runtime that runs these tests: `node --test` or `bun test`.
const RUNTIME = process.versions.bun ? process.execPath : "node";
const run = (...args) => spawnSync(RUNTIME, [RECORDING, ...args], { cwd: dir, encoding: "utf8" });
writeFileSync(join(dir, "package.json"), "{}");
writeFileSync(join(dir, "spec.mjs"), SPEC);

test("a recording replays green on the same code and diverges on a changed boundary", () => {
  writeFileSync(join(dir, "subject.mjs"), SUBJECT);
  const rec = run("record", "spec.mjs", "rec.jsonl", "60", "42");
  assert.equal(rec.status, 0, rec.stderr);
  const lines = readFileSync(join(dir, "rec.jsonl"), "utf8").trim().split("\n");
  assert.deepEqual(JSON.parse(lines[0]).fixed, 1);
  assert.equal(lines.length, 62);
  assert.deepEqual(JSON.parse(lines[1]).case, { x: 5, hi: 5 });

  const same = run("replay", "spec.mjs", "rec.jsonl");
  assert.equal(same.status, 0, same.stdout + same.stderr);
  assert.match(same.stdout, /ORACLE-PASSED 61 cases/);

  writeFileSync(join(dir, "subject.mjs"), SUBJECT.replace("x > hi", "x > hi + 1"));
  const fixedOnly = run("replay", "spec.mjs", "rec.jsonl", "fixed");
  assert.equal(fixedOnly.status, 0, "-f replays only the fixed case x = hi = 5, where this break returns 5 as before");
  assert.match(fixedOnly.stdout, /ORACLE-PASSED 1 cases/);
  const broken = run("replay", "spec.mjs", "rec.jsonl");
  assert.equal(broken.status, 1, broken.stdout + broken.stderr);
  assert.match(broken.stdout, /ORACLE-DIVERGED at case \d+, first difference at \.result\.value/);
});

test("console output is observable; a message change is not", () => {
  writeFileSync(join(dir, "subject.mjs"), SUBJECT);
  assert.equal(run("record", "spec.mjs", "rec.jsonl", "60", "42").status, 0);
  writeFileSync(join(dir, "subject.mjs"), SUBJECT.replace('"negative: "', '"below zero: "'));
  assert.equal(run("replay", "spec.mjs", "rec.jsonl").status, 0, "the message is not compared");
  writeFileSync(join(dir, "subject.mjs"), SUBJECT.replace('"clamp", x', '"clamp:", x'));
  const r = run("replay", "spec.mjs", "rec.jsonl");
  assert.equal(r.status, 1);
  assert.match(r.stdout, /first difference at \.result\.out/);
  writeFileSync(join(dir, "subject.mjs"), SUBJECT.replace('code: "NEG"', 'code: "NEGATIVE"'));
  assert.match(run("replay", "spec.mjs", "rec.jsonl").stdout, /first difference at \.result\.thrown\.props\.code/);
});

test("a damaged recording cannot pass by checking fewer cases", () => {
  writeFileSync(join(dir, "subject.mjs"), SUBJECT);
  assert.equal(run("record", "spec.mjs", "rec.jsonl", "10", "42").status, 0);
  const lines = readFileSync(join(dir, "rec.jsonl"), "utf8").trim().split("\n");
  writeFileSync(join(dir, "short.jsonl"), lines.slice(0, -1).join("\n") + "\n");
  const short = run("replay", "spec.mjs", "short.jsonl");
  assert.equal(short.status, 2);
  assert.match(short.stderr, /damaged: the header promises 11 cases, it has 10/);
  writeFileSync(join(dir, "bad-row.jsonl"), [...lines.slice(0, 3), "not json", ...lines.slice(4)].join("\n") + "\n");
  assert.match(run("replay", "spec.mjs", "bad-row.jsonl").stderr, /damaged: row 3 is not a recorded case/);
  assert.match(run("replay", "spec.mjs", "rec.jsonl", "12").stderr, /asked for 12 cases; the recording has 11/);
});

test("a case that is not plain data is refused at record time", () => {
  writeFileSync(join(dir, "bad.mjs"), SPEC.replace("export const fixed = [{ x: 5, hi: 5 }];", "export const fixed = [{ x: () => 1 }];"));
  const r = run("record", "bad.mjs", "bad.jsonl", "1", "42");
  assert.equal(r.status, 2);
  assert.match(r.stderr, /case 0: not plain data/);
});

test("generated cases depend on the seed and the index, not on how many are asked for", () => {
  const arb = fc.record({ n: fc.integer(), s: fc.string() });
  assert.deepEqual(generateCases(fc, arb, 5, 7), generateCases(fc, arb, 20, 7).slice(0, 5));
  assert.notDeepEqual(generateCases(fc, arb, 5, 7), generateCases(fc, arb, 5, 8));
});

test("attempt captures output and the exception, and restores the console", async () => {
  const log = console.log;
  const r = await attempt(async () => {
    console.log("a", 1);
    console.error("b");
    process.stdout.write("c");
    throw new TypeError("t");
  });
  assert.equal(r.out, "a 1\nc");
  assert.equal(r.err, "b\n");
  assert.ok(r.thrown instanceof TypeError);
  assert.equal(console.log, log);
  assert.equal((await attempt(() => 3)).value, 3);
});
