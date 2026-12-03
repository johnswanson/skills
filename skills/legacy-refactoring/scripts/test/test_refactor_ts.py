"""The TypeScript paths of `refactor`: language choice, source paths, and the form count over a git working tree.

Run from this folder, after `bun install` (or `npm install`) here: python3 -m unittest test_refactor_ts
"""
import importlib.machinery, importlib.util, json, os, shutil, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("refactor", os.path.join(HERE, "..", "refactor"))
spec = importlib.util.spec_from_loader("refactor", loader)
refactor = importlib.util.module_from_spec(spec)
loader.exec_module(refactor)


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class Scratch(unittest.TestCase):
    """A fresh folder under .scratch/ (never /tmp), the current directory while a test runs. Inside this folder, so
    the form counter finds this folder's typescript."""

    def setUp(self):
        os.makedirs(os.path.join(HERE, ".scratch"), exist_ok=True)
        self.dir = tempfile.mkdtemp(dir=os.path.join(HERE, ".scratch"))
        self.cwd = os.getcwd()
        os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self.cwd)
        shutil.rmtree(self.dir)


class LanguageAndPaths(Scratch):
    def test_clojure_markers_win_over_package_json(self):
        write("package.json", "{}"); write("tsconfig.json", "{}")
        self.assertEqual(refactor.detect_lang(self.dir), "typescript")
        write("deps.edn", "{}")
        self.assertEqual(refactor.detect_lang(self.dir), "clojure")

    def test_no_marker_means_clojure(self):
        self.assertEqual(refactor.detect_lang(self.dir), "clojure")

    def test_source_paths_are_the_top_level_folders_of_include(self):
        os.makedirs("src"); os.makedirs("bin"); os.makedirs("scripts")
        write("tsconfig.json", '{\n  // comment\n  "include": ["src/**/*", "./bin/**/*.ts", "**/*.d.ts", "gone/**/*",'
                               ' "scripts/x.ts",],\n}')
        self.assertEqual(refactor.ts_default_src(self.dir), ["src", "bin", "scripts"])

    def test_source_paths_default_to_src(self):
        write("tsconfig.json", '{"include": ["**/*.ts"]}')
        self.assertEqual(refactor.ts_default_src(self.dir), ["src"])
        os.remove("tsconfig.json")
        self.assertEqual(refactor.ts_default_src(self.dir), ["src"])

    def test_a_clojure_state_without_settings_has_the_default_paths(self):
        st = {"setup_base": "x", "breaks": [], "gated": []}
        self.assertEqual((refactor.lang(st), refactor.src_paths(st), refactor.stage_paths(st)),
                         ("clojure", ["src"], ["src", "test"]))

    def test_a_script_counts_only_when_it_is_one_call_of_the_tool(self):
        write("package.json", json.dumps({"scripts": {"check": "tsc --noEmit && eslint .", "tc": "tsc --noEmit -p x",
                                                      "lint": "eslint --max-warnings 0 src"}}))
        self.assertEqual(refactor.single_command_script(self.dir, "tsc", "--noEmit"), ("tc", "tsc --noEmit -p x"))
        self.assertEqual(refactor.single_command_script(self.dir, "eslint"), ("lint", "eslint --max-warnings 0 src"))
        self.assertIsNone(refactor.single_command_script(self.dir, "oxlint"))

    def test_the_proposed_check_runs_the_projects_test_script(self):
        # bun's own `bun test` is its runner, not the script; `bun run test` runs what the project runs
        write("bun.lock", "")
        write("package.json", json.dumps({"scripts": {"lint-format": "oxfmt --check bin src", "test": "bun test"}}))
        self.assertEqual(refactor.ts_check_hint(self.dir), "bun run lint-format && bun run test")
        os.remove("bun.lock")
        self.assertEqual(refactor.ts_check_hint(self.dir), "npm run lint-format && npm run test")


class ChangedForms(Scratch):
    def git(self, *args):
        subprocess.run(["git", *args], check=True, capture_output=True)

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com"); self.git("config", "user.name", "t")
        write("src/a.ts", 'import { x } from "./x.js";\n\nexport function f() {\n  return x;\n}\n\nconst k = 1;\n')
        write("src/b.clj", "(ns b)\n\n(defn g [] 1)\n")
        write("bin/cli.ts", "main();\n")
        self.git("add", "-A"); self.git("commit", "-q", "-m", "base")

    def test_typescript_and_clojure_changes_are_counted_by_form(self):
        write("src/a.ts", 'import { x, y } from "./x.js";\n\nexport function f() {\n  return h(x);\n}\n\n'
                          "function h(v: number) {\n  return v + y;\n}\n\nconst k = 1;\n")
        write("src/b.clj", "(ns b)\n\n(defn g [] 2)\n")
        self.assertEqual(refactor.changed_forms(["src"]),
                         ["src/b.clj: defn g", 'src/a.ts: function f', "src/a.ts: function h",
                          'src/a.ts: import "./x.js"'])

    def test_only_the_given_paths_count(self):
        write("bin/cli.ts", "main(1);\n")
        self.assertEqual(refactor.changed_forms(["src"]), [])
        self.assertEqual(len(refactor.changed_forms(["src", "bin"])), 2)

    def test_test_files_beside_the_source_do_not_count(self):
        for f in ("src/a.test.ts", "src/a.spec.tsx", "src/b.test.mjs", "src/c.spec.js", "src/d_test.ts",
                  "src/__tests__/e.ts", "src/f_test.clj"):
            write(f, "export const a = 1;\nexport const b = 2;\nexport const c = 3;\n" if not f.endswith(".clj")
                  else "(ns f-test)\n\n(def a 1)\n\n(def b 2)\n")
        write("src/a.ts", 'import { x } from "./x.js";\n\nexport function f() {\n  return x + 1;\n}\n\nconst k = 1;\n')
        self.assertEqual(refactor.changed_forms(["src"]), ["src/a.ts: function f"])
        self.assertTrue(refactor.is_test_file("bin/cli.test.ts"))
        self.assertFalse(refactor.is_test_file("src/attest.ts"))
        self.assertFalse(refactor.is_test_file("src/latest_spec_reader.ts"))

    def test_the_gate_says_how_to_ignore_untracked_files_outside_its_paths(self):
        gate = os.path.join(HERE, "..", "gated-commit.sh")
        write("bin/cli.ts", "main(2);\n")
        write("NOTES.md", "notes\n"); write("notes/a b.md", "notes\n")
        r = subprocess.run([gate, "true", "Category 1: x (by hand)"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("Changed files:\n  bin/cli.ts\nCommit, move or discard them first", r.stderr)
        self.assertIn('Untracked files:\n  NOTES.md\n  "notes/a b.md"\n', r.stderr)
        ignore = r.stderr.strip().splitlines()[-1].strip()
        self.assertTrue(ignore.endswith('refactor ignore NOTES.md "notes/a b.md"'), ignore)
        subprocess.run(["python3", os.path.join(HERE, "..", "refactor"), "ignore", "NOTES.md", "notes/a b.md"],
                       check=True, capture_output=True)
        self.git("checkout", "--", "bin/cli.ts")
        r = subprocess.run([gate, "true", "Category 1: x (by hand)"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 4, r.stderr)   # past the check of what lies outside: nothing changed in src

    def test_a_new_run_records_from_head_not_from_an_earlier_runs_recording(self):
        old = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        write("oracle/spec.ts", "export const cases = 1;\n")
        write("oracle/recording.jsonl", json.dumps({"spec": "oracle/spec.ts", "seed": 42, "n": 0, "fixed": 0,
                                                    "baseCommit": old}, separators=(",", ":")) + "\n")
        self.git("add", "-A"); self.git("commit", "-q", "-m", "oracle")
        head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

        def base(setup_base=None, finished=False):
            if setup_base:
                write(".git/refactor/state.json", json.dumps({"setup_base": setup_base, "finished": finished}))
            r = subprocess.run([os.path.join(HERE, "..", "oracle.sh"), "base"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.strip(), r.stderr

        self.assertTrue(old.startswith(base()[0]), "no run: the recording's own base")
        self.assertTrue(old.startswith(base(old)[0]), "a recording this run made: its own base")
        self.assertTrue(old.startswith(base(head, finished=True)[0]), "a finished run: the recording's own base")
        out, err = base(head)
        self.assertTrue(head.startswith(out), "a recording from before the run began: HEAD")
        self.assertIn("before this run began", err)

    def test_new_and_deleted_files_count_every_form(self):
        os.remove("src/a.ts")
        write("src/c.mjs", "export const a = 1;\nexport const b = 2;\n")
        self.assertEqual(refactor.changed_forms(["src"]),
                         ["src/a.ts: const k", "src/a.ts: function f", 'src/a.ts: import "./x.js"',
                          "src/c.mjs: const a", "src/c.mjs: const b"])


if __name__ == "__main__":
    unittest.main()
