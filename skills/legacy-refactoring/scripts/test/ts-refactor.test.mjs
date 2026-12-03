// ts-refactor.mjs run on small projects, each in its own folder under .scratch/
// Run from scripts/, after `bun install` in test/: node --test test/*.test.mjs, or bun test test/.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { fileURLToPath } from "node:url";

import { loadTypeScript } from "../ts-forms.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const SCRIPT = join(HERE, "..", "ts-refactor.mjs");
const ts = loadTypeScript(HERE);

// Under .scratch/ (never /tmp), so that the script finds this folder's typescript and @types/node.
mkdirSync(join(HERE, ".scratch"), { recursive: true });
const dirs = [];
after(() => dirs.forEach((d) => rmSync(d, { recursive: true, force: true })));

const TSCONFIG = {
  compilerOptions: {
    target: "ES2022", module: "NodeNext", moduleResolution: "NodeNext", strict: true, noEmit: true,
    types: ["node"], verbatimModuleSyntax: true,
  },
  include: ["src/**/*"],
};

/** A project of FILES; COMPILER-OPTIONS replace TSCONFIG's where given (a value of undefined removes one). */
function project(files, compilerOptions = {}) {
  const dir = mkdtempSync(join(HERE, ".scratch", "ts-refactor-"));
  dirs.push(dir);
  const tsconfig = { ...TSCONFIG, compilerOptions: { ...TSCONFIG.compilerOptions, ...compilerOptions } };
  writeFileSync(join(dir, "tsconfig.json"), JSON.stringify(tsconfig));
  writeFileSync(join(dir, "package.json"), '{"type": "module"}');
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(dir, path)), { recursive: true });
    writeFileSync(join(dir, path), text);
  }
  return {
    run: (...args) => spawnSync("node", [SCRIPT, ...args], { cwd: dir, encoding: "utf8" }),
    read: (path) => readFileSync(join(dir, path), "utf8"),
    errors: () => {
      const config = ts.parseJsonConfigFileContent(tsconfig, ts.sys, dir, undefined, join(dir, "tsconfig.json"));
      const program = ts.createProgram(config.fileNames, config.options);
      return ts.getPreEmitDiagnostics(program).map((d) => ts.flattenDiagnosticMessageText(d.messageText, "\n"));
    },
  };
}

/** The import declarations of a file: module, and each name with whether it is imported as a type. */
function importsOf(text) {
  const sf = ts.createSourceFile("x.ts", text, ts.ScriptTarget.Latest, true);
  return sf.statements.filter(ts.isImportDeclaration).map((d) => ({
    module: d.moduleSpecifier.text,
    names: Object.fromEntries((d.importClause?.namedBindings?.elements ?? []).map((e) =>
      [e.name.text, Boolean(d.importClause.isTypeOnly || e.isTypeOnly)])),
  }));
}

/** "LINE:COL" of the first occurrence of `snippet` in `text`, counting from 1; `end` gives the position after it. */
function at(text, snippet, end = false) {
  const i = text.indexOf(snippet) + (end ? snippet.length : 0);
  assert.ok(text.includes(snippet), `fixture lacks ${snippet}`);
  const before = text.slice(0, i).split("\n");
  return `${before.length}:${before.at(-1).length + 1}`;
}

const AREA = `export function area(w: number, h: number): number {
  return w * h
}
`;

test("a range that ends past the end of its line ends at the line's end", () => {
  const p = project({ "src/a.ts": AREA });
  const clamped = p.run("refactors", "src/a.ts", "2:10-2:99");
  assert.equal(clamped.status, 0, clamped.stderr);
  assert.equal(clamped.stdout, p.run("refactors", "src/a.ts", "2:10-2:15").stdout);
  assert.match(clamped.stdout, /constant_scope_0/);
});

test("a position past the end of its line or of the file is refused with the line's length", () => {
  const p = project({ "src/a.ts": AREA });
  const col = p.run("refactors", "src/a.ts", "2:40");
  assert.equal(col.status, 1);
  assert.match(col.stderr, /line 2 of src\/a\.ts has 14 characters/);
  assert.doesNotMatch(col.stderr, /^\s+at /m);
  const line = p.run("refactors", "src/a.ts", "9:1-9:2");
  assert.equal(line.status, 1);
  assert.match(line.stderr, /src\/a\.ts has 4 lines/);
});

const UNITS = `import { fileURLToPath } from "url";
import { readFileSync } from "fs";

export type UnitKey = { name: string; group: string | null };

export function loadNames(url: string): string[] {
  return readFileSync(fileURLToPath(url), "utf8").split("\\n");
}
`;

const CHECK = `import { readFileSync } from "fs";
import { join } from "path";

import { type UnitKey, loadNames } from "./units.js";

const SUFFIX = "_x";

/** Upper-cases a name. */
export function upper(s: string | null): string | null {
  return s === null ? null : s.toUpperCase() + SUFFIX;
}

export function sameUnit(a: UnitKey, b: UnitKey): boolean {
  return upper(a.name) === upper(b.name);
}

export function readUnit(dir: string): UnitKey {
  return { name: readFileSync(join(dir, "t"), "utf8"), group: null };
}

export function check(dir: string, keys: UnitKey[]): boolean {
  return keys.some((k) => sameUnit(k, readUnit(dir))) && loadNames(dir).length > 0;
}
`;

test("Move to file into an existing file writes the imports the project would write", () => {
  const p = project({ "src/units.ts": UNITS, "src/check.ts": CHECK });
  const range = `${at(CHECK, "const SUFFIX")}-${at(CHECK, 'group: null };\n}', true)}`;
  const r = p.run("apply", "src/check.ts", range, "Move to file", "--to", "src/units.ts");
  assert.equal(r.status, 0, r.stderr);
  const units = p.read("src/units.ts"), check = p.read("src/check.ts");
  assert.deepEqual(p.errors(), []);
  assert.deepEqual(importsOf(units), [
    { module: "fs", names: { readFileSync: false } },
    { module: "path", names: { join: false } },
    { module: "url", names: { fileURLToPath: false } },
  ], "no self-import, the specifier as the project writes it, in order");
  assert.deepEqual(importsOf(check), [
    { module: "./units.js", names: { UnitKey: true, loadNames: false, readUnit: false, sameUnit: false } },
  ]);
  assert.ok(check.startsWith("import "), "no blank line before the imports");
  assert.match(units, /\n}\n\nconst SUFFIX = "_x";\n\n\/\*\* Upper-cases a name\. \*\/\nexport function upper\(/);
  assert.match(units, /\n}\n\nexport function sameUnit\(/);
  assert.match(units, /\n}\n\nexport function readUnit\(/);
  assert.match(units, /\n  return s === null/, "the moved code indented as the file is");
});

const REFS = `export type Refs = { units: string[] };

export class Task {
  constructor(public name: string, public refs: Refs) {}
}
`;

const READER = `import type { Refs, Task } from "./refs.js";

const MODEL = "plain";

function plainRefs(text: string): Refs {
  return { units: text.split(" ") };
}

function listedRefs(names: string[]): Refs {
  return { units: names };
}

export function readerOf(model: string): (s: string) => Refs {
  return model === MODEL ? plainRefs : (s) => listedRefs([s]);
}

export function taskOf(name: string, text: string): Task {
  return { name, refs: readerOf(MODEL)(text) };
}
`;

test("Move to file that adds values to a type-only import marks only the types", () => {
  const p = project({ "src/refs.ts": REFS, "src/reader.ts": READER });
  const range = `${at(READER, "const MODEL")}-${at(READER, 'split(" ") };\n}', true)}`;
  const r = p.run("apply", "src/reader.ts", range, "Move to file", "--to", "src/refs.ts");
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(p.errors(), []);
  assert.deepEqual(importsOf(p.read("src/reader.ts")).flatMap((d) => Object.entries(d.names)).sort(),
    [["MODEL", false], ["Refs", true], ["Task", true], ["plainRefs", false]]);
  assert.deepEqual(importsOf(p.read("src/refs.ts")), []);
});

test("Move to file that both adds and removes names in one import of the target", () => {
  const p = project({ "src/refs.ts": REFS, "src/reader.ts": READER });
  const range = `${at(READER, "const MODEL")}-${at(READER, "listedRefs([s]);\n}", true)}`;
  const r = p.run("apply", "src/reader.ts", range, "Move to file", "--to", "src/refs.ts");
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(p.errors(), []);
  const reader = p.read("src/reader.ts");
  assert.deepEqual(importsOf(reader).flatMap((d) => Object.entries(d.names)).sort(),
    [["MODEL", false], ["Task", true], ["readerOf", false]]);
  assert.match(reader, /^(import [^;]*;\n)+\nexport function taskOf/);
});

const KIND = `export function kind(doc: { body: Record<string, any> }): string {
  const t = doc.body.source?.type;
  return String(t);
}
`;

test("an extracted function whose inferred return type contains any is reported", () => {
  const p = project({ "src/kind.ts": KIND });
  const anyRange = `${at(KIND, "doc.body.source")}-${at(KIND, "source?.type", true)}`;
  const r = p.run("apply", "src/kind.ts", anyRange, "function_scope_1", "--name", "sourceTypeOf");
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stderr, /sourceTypeOf's inferred return type is any/);
  assert.match(p.read("src/kind.ts"), /\nfunction sourceTypeOf\(doc: \{ body: Record<string, any>; \}\) \{/,
    "no return type of any is declared");

  const control = project({ "src/kind.ts": KIND });
  const strRange = `${at(KIND, "String(t)")}-${at(KIND, "String(t)", true)}`;
  const c = control.run("apply", "src/kind.ts", strRange, "function_scope_1", "--name", "label");
  assert.equal(c.status, 0, c.stderr);
  assert.equal(c.stderr, "");
  assert.match(control.read("src/kind.ts"), /\nfunction label\(t: any\): string \{/);
});

const UNREADABLE = `export type UnreadableFile = { path: string; reason: string };

export function read(path: string): string | UnreadableFile {
  return path.length > 3 ? path : { path, reason: "short" };
}
`;

const READ_ALL = `import { read } from "./unreadable.js";

export function readAll(paths: string[]) {
  return paths.map(read);
}
`;

const DESCRIBE = `import { readAll } from "./read-all.js";

export const LIMIT = 3;

export function describeAll(paths: string[]): string[] {
  const out: string[] = [];
  for (const r of readAll(paths)) {
    if (typeof r === "string") {
      out.push(r.toUpperCase());
    } else {
      out.push(\`\${r.path}: \${r.reason}\`);
    }
  }
  return out;
}

export const NONE = describeAll([]);

export class Report {
  lines: string[] = [];
}
`;

test("an extracted function sits after its caller, declares its return type, and imports types as types", () => {
  // Without verbatimModuleSyntax, the language service imports a type with a plain import.
  const p = project({ "src/unreadable.ts": UNREADABLE, "src/read-all.ts": READ_ALL, "src/describe.ts": DESCRIBE },
    { verbatimModuleSyntax: undefined });
  const range = `${at(DESCRIBE, "if (typeof r")}-${at(DESCRIBE, "r.reason}`);\n    }", true)}`;
  const r = p.run("apply", "src/describe.ts", range, "function_scope_1", "--name", "describeOne");
  assert.equal(r.status, 0, r.stderr);
  assert.equal(r.stderr, "");
  assert.deepEqual(p.errors(), []);
  const text = p.read("src/describe.ts");
  assert.deepEqual(Object.fromEntries(importsOf(text).flatMap((d) => Object.entries(d.names))),
    { readAll: false, UnreadableFile: true });
  assert.match(text, /\n  return out;\n}\n\nfunction describeOne\(r: string \| UnreadableFile, out: string\[\]\): void \{\n/,
    "directly after the function that calls it, with its return type");
  assert.match(text, /\n}\n\nexport const NONE = describeAll\(\[\]\);\n\nexport class Report \{\n  lines: string\[\] = \[\];\n}\n$/,
    "the statements after the caller are as they were");
});

const COUNT = `import { readAll } from "./read-all.js";

export function count(paths: string[]): number {
  const all = readAll(paths);
  return all.length;
}
`;

test("a return type that names a type the file does not import is reported, not declared", () => {
  const p = project({ "src/unreadable.ts": UNREADABLE, "src/read-all.ts": READ_ALL, "src/count.ts": COUNT });
  const range = `${at(COUNT, "readAll(paths)")}-${at(COUNT, "readAll(paths)", true)}`;
  const r = p.run("apply", "src/count.ts", range, "function_scope_1", "--name", "loadAll");
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stderr, /loadAll's inferred return type names UnreadableFile, which this file does not import; declare loadAll's return type by hand: \(string \| UnreadableFile\)\[\], and import it with import type\./);
  assert.match(p.read("src/count.ts"), /\nfunction loadAll\(paths: string\[\]\) \{/);
  assert.deepEqual(p.errors(), []);
});
