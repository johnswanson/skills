// The TypeScript form counter keys top-level statements by what they declare.
// Run from scripts/, after `bun install` in test/: node --test test/*.test.mjs, or bun test test/.
import assert from "node:assert/strict";
import { dirname } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { loadTypeScript, topLevelForms } from "../ts-forms.mjs";

const ts = loadTypeScript(dirname(fileURLToPath(import.meta.url)));
const forms = (text, path = "src/a.ts") => topLevelForms(ts, path, text);
const changed = (before, after, path) => {
  const a = forms(before, path), b = forms(after, path);
  return [...new Set([...Object.keys(a), ...Object.keys(b)])].filter((k) => a[k] !== b[k]).sort();
};

const FILE = `import { a } from "./a.js";
import type { B } from "./b.js";

/** Adds one. */
export function inc(x: number): number {
  return x + 1;
}

export const LIMIT = 3, { p, q: [r, , s] } = obj;
let counter = 0;
class Box {}
export interface Shape { kind: string }
type Id = string;
export enum Color { Red }
namespace Util { export const x = 1; }
export default function () {}
export * from "./c.js";
export { inc as increment };
start();
`;

test("each kind of declaration is keyed by its name; any other statement by a hash of its text", () => {
  const keys = Object.keys(forms(FILE));
  assert.deepEqual(keys.slice(0, 12), [
    'import "./a.js"',
    'import "./b.js"',
    "function inc",
    "const LIMIT, p, r, s",
    "let counter",
    "class Box",
    "interface Shape",
    "type Id",
    "enum Color",
    "namespace Util",
    "export default",
    'export from "./c.js"',
  ]);
  assert.equal(keys.length, 14);
  for (const k of keys.slice(12)) assert.match(k, /^statement [0-9a-f]{10}$/);
});

test("the text holds the comments before a statement, JSDoc included", () => {
  assert.equal(forms(FILE)["function inc"], "/** Adds one. */\nexport function inc(x: number): number {\n  return x + 1;\n}");
});

test("a body change is one changed form; nothing else moves", () => {
  assert.deepEqual(changed(FILE, FILE.replace("x + 1", "x + 2")), ["function inc"]);
});

test("a docstring change, or adding export, changes the form it belongs to", () => {
  assert.deepEqual(changed(FILE, FILE.replace("Adds one.", "Adds 1.")), ["function inc"]);
  assert.deepEqual(changed(FILE, FILE.replace("class Box", "export class Box")), ["class Box"]);
});

test("extracting a function with a new import changes three forms", () => {
  const after = FILE.replace('import { a } from "./a.js";', 'import { a, b } from "./a.js";')
    .replace("return x + 1;", "return one(x);")
    .replace("let counter", "function one(x: number) { return x + 1; }\nlet counter");
  assert.deepEqual(changed(FILE, after), ["function inc", "function one", 'import "./a.js"']);
});

test("moving a statement within the file changes no form", () => {
  const after = FILE.replace("let counter = 0;\n", "").replace("start();\n", "start();\nlet counter = 0;\n");
  assert.deepEqual(changed(FILE, after), []);
});

test("blank lines and comments between statements belong to no form unless they precede one", () => {
  assert.deepEqual(changed(FILE, FILE.replace("let counter", "\n\nlet counter")), []);
});

test("a statement with no name is keyed by its text: a change is one removed and one added", () => {
  assert.equal(changed(FILE, FILE.replace("start();", "start(1);")).length, 2);
});

test("overloads get numbered keys", () => {
  const f = "function f(x: string): string;\nfunction f(x: number): number;\nfunction f(x: any) { return x; }\n";
  assert.deepEqual(Object.keys(forms(f)), ["function f", "function f #2", "function f #3"]);
});

test("JavaScript and TSX files parse with their own grammar", () => {
  assert.deepEqual(Object.keys(forms("export const App = () => <div>{1}</div>;\n", "src/a.tsx")), ["const App"]);
  assert.deepEqual(Object.keys(forms("module.exports = { f };\nfunction f() {}\n", "src/a.js")).slice(1), ["function f"]);
});
