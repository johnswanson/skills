"""The gate's git hooks across linked worktrees, which share one hooks folder.

Run from this folder: python3 -m unittest test_hooks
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
    """A fresh folder under .scratch/ (never /tmp), the current directory while a test runs."""

    def setUp(self):
        os.makedirs(os.path.join(HERE, ".scratch"), exist_ok=True)
        self.dir = tempfile.mkdtemp(dir=os.path.join(HERE, ".scratch"))
        self.cwd = os.getcwd()
        os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self.cwd)
        shutil.rmtree(self.dir)


class HooksAcrossWorktrees(Scratch):
    """Linked worktrees share one hooks folder; the gate's hooks refuse commits only in the worktree of the run."""

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)

    def commit(self, cwd, name):
        write(os.path.join(cwd, name), name)
        self.git("add", name, cwd=cwd)
        return self.git("commit", "-q", "-m", name, cwd=cwd)

    def setUp(self):
        super().setUp()
        self.main = os.path.join(self.dir, "main")
        self.other = os.path.join(self.dir, "other")
        os.makedirs(self.main)
        self.git("init", "-q", cwd=self.main)
        for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
            self.git("config", k, v, cwd=self.main)
        self.commit(self.main, "base")
        self.git("worktree", "add", "-q", "-b", "other", self.other, cwd=self.main)
        # A Clojure run; a stand-in clj-kondo on the PATH reports no warnings.
        bin_dir = os.path.join(self.dir, "bin")
        write(os.path.join(bin_dir, "clj-kondo"), "#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(bin_dir, "clj-kondo"), 0o755)
        self.env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"])
        r = subprocess.run(["python3", os.path.join(HERE, "..", "refactor"), "init"], cwd=self.main,
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_run_refuses_a_plain_commit_and_another_worktree_does_not(self):
        refused = self.commit(self.main, "in-run")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Commit through the gate", refused.stderr)
        self.assertEqual(self.commit(self.other, "elsewhere").returncode, 0)

    def test_a_finished_run_refuses_nothing(self):
        state = self.git("rev-parse", "--git-path", "refactor/state.json", cwd=self.main).stdout.strip()
        path = os.path.join(self.main, state)
        st = json.load(open(path)); st["finished"] = True
        with open(path, "w") as f:
            json.dump(st, f)
        self.assertEqual(self.commit(self.main, "after").returncode, 0)

    def test_a_new_run_after_a_finished_one_asks_for_its_own_check(self):
        state = os.path.join(self.main, self.git("rev-parse", "--git-path", "refactor/state.json", cwd=self.main).stdout.strip())
        check = os.path.join(self.main, self.git("rev-parse", "--git-path", "gate-check", cwd=self.main).stdout.strip())
        write(check, "/old/skill/path/oracle.sh replay -n 50\n")
        st = json.load(open(state)); st["finished"] = True
        with open(state, "w") as f:
            json.dump(st, f)
        r = subprocess.run(["python3", os.path.join(HERE, "..", "refactor"), "init"], cwd=self.main,
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(check))
        self.assertEqual(open(check + ".previous").read(), "/old/skill/path/oracle.sh replay -n 50\n")

    def test_finish_keeps_the_hooks_while_another_worktree_has_a_run(self):
        os.chdir(self.other)
        self.assertEqual([os.path.realpath(w) for w in refactor.other_runs()], [os.path.realpath(self.main)])
        os.chdir(self.main)
        self.assertEqual(refactor.other_runs(), [])


if __name__ == "__main__":
    unittest.main()
