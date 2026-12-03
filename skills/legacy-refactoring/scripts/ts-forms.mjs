// Top-level statements of TypeScript and JavaScript files, keyed for the gate's one-move-per-commit count.
//
//   node ts-forms.mjs --root DIR < [{"path": "src/a.ts", "text": "..."}, ...]
//   -> [{"<key>": "<statement text>", ...}, ...], one object per input, in order
//
// The key is the declared name where a statement declares one: `function f`, `class C`, `interface I`, `type T`,
// `enum E`, `namespace N`, `const a, b` (every name a variable statement binds, destructuring included),
// `export default`, `import "./mod.js"` and `export from "./mod.js"` (one key per module). `export` and `declare`
// are part of the text, not the key. Any other statement is keyed by a hash of its text. A repeated key, such as an
// overload signature, gets ` #2`, ` #3`. The text is the statement with the comments before it (a JSDoc block
// included) and without the blank lines around it.
//
// TypeScript is loaded from DIR's node_modules (the project's own compiler), else from the global npm root.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

function loadTypeScript(root) {
  const places = [join(resolve(root), "package.json")];
  try {
    places.push(join(execFileSync("npm", ["root", "-g"], { encoding: "utf8" }).trim(), "noop.js"));
  } catch {
    // No npm: the project's own typescript is the only place.
  }
  for (const p of places) {
    try {
      const ts = createRequire(p)("typescript");
      if (typeof ts.createSourceFile === "function") return ts;
    } catch {
      // Try the next place.
    }
  }
  throw new Error(`no typescript compiler API found from ${root} or the global npm root: install the project's dependencies`);
}

function scriptKind(ts, path) {
  const ext = extname(path);
  if (ext === ".tsx") return ts.ScriptKind.TSX;
  if (ext === ".jsx") return ts.ScriptKind.JSX;
  if ([".js", ".mjs", ".cjs"].includes(ext)) return ts.ScriptKind.JS;
  return ts.ScriptKind.TS;
}

function bindingNames(ts, name) {
  if (ts.isIdentifier(name)) return [name.text];
  return name.elements.flatMap((el) => (ts.isOmittedExpression(el) ? [] : bindingNames(ts, el.name)));
}

function hash(text) {
  return createHash("sha1").update(text).digest("hex").slice(0, 10);
}

function keyOf(ts, st, text) {
  const isDefault = ts.canHaveModifiers(st) && (ts.getModifiers(st) ?? []).some((m) => m.kind === ts.SyntaxKind.DefaultKeyword);
  if (ts.isFunctionDeclaration(st)) return st.name ? `function ${st.name.text}` : "export default";
  if (ts.isClassDeclaration(st)) return st.name ? `class ${st.name.text}` : "export default";
  if (isDefault) return "export default";
  if (ts.isInterfaceDeclaration(st)) return `interface ${st.name.text}`;
  if (ts.isTypeAliasDeclaration(st)) return `type ${st.name.text}`;
  if (ts.isEnumDeclaration(st)) return `enum ${st.name.text}`;
  if (ts.isModuleDeclaration(st)) return `namespace ${st.name.text}`;
  if (ts.isVariableStatement(st)) {
    const kind = st.declarationList.flags & ts.NodeFlags.Const ? "const" : st.declarationList.flags & ts.NodeFlags.Let ? "let" : "var";
    return `${kind} ${st.declarationList.declarations.flatMap((d) => bindingNames(ts, d.name)).join(", ")}`;
  }
  if (ts.isImportDeclaration(st) && ts.isStringLiteral(st.moduleSpecifier)) return `import "${st.moduleSpecifier.text}"`;
  if (ts.isImportEqualsDeclaration(st)) return `import ${st.name.text}`;
  if (ts.isExportDeclaration(st) && st.moduleSpecifier && ts.isStringLiteral(st.moduleSpecifier)) {
    return `export from "${st.moduleSpecifier.text}"`;
  }
  if (ts.isExportAssignment(st)) return st.isExportEquals ? "export =" : "export default";
  return `statement ${hash(text)}`;
}

/** {key: text} for each top-level statement of one file. */
export function topLevelForms(ts, path, source) {
  const sf = ts.createSourceFile(path, source, ts.ScriptTarget.Latest, false, scriptKind(ts, path));
  const forms = {};
  for (const st of sf.statements) {
    const comments = (ts.getLeadingCommentRanges(source, st.pos) ?? []).map((r) => source.slice(r.pos, r.end));
    const text = [...comments, st.getText(sf)].join("\n");
    const base = keyOf(ts, st, text);
    let key = base;
    for (let i = 2; Object.hasOwn(forms, key); i++) key = `${base} #${i}`;
    forms[key] = text;
  }
  return forms;
}

if (process.argv[1] && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  const args = process.argv.slice(2);
  const root = args[0] === "--root" ? args[1] : process.cwd();
  const ts = loadTypeScript(root);
  const files = JSON.parse(readFileSync(0, "utf8"));
  process.stdout.write(JSON.stringify(files.map((f) => topLevelForms(ts, f.path, f.text))));
}

export { keyOf, loadTypeScript, scriptKind };
