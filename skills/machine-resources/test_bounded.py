"""Tests of bounded: python3 -m unittest test_bounded  (from this folder). The systemd tests skip where it is missing."""
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BOUNDED = os.path.join(HERE, "bounded")
loader = importlib.machinery.SourceFileLoader("bounded", BOUNDED)
spec = importlib.util.spec_from_loader("bounded", loader)
b = importlib.util.module_from_spec(spec); loader.exec_module(b)

HOG = 'python3 -c "import time; x = bytearray(400 << 20); time.sleep(8); print(\'hog finished\')"'


def run(mode, script, mem="200M"):
    log = tempfile.mktemp(prefix="bounded-test-")
    p = subprocess.run([sys.executable, BOUNDED, "--mode", mode, "--mem", mem, "--log", log, "--", "bash", "-c", script],
                       capture_output=True, text=True, timeout=60)
    text = ""
    if os.path.exists(log):
        with open(log) as f: text = f.read()
        os.remove(log)
    return p, text


class Sizes(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(b.parse_size("48G"), 48 << 30)
        self.assertEqual(b.parse_size("512m"), 512 << 20)
        self.assertEqual(b.parse_size("1.5GB"), 3 << 29)
        self.assertEqual(b.parse_size("1000"), 1000)
        self.assertEqual(b.parse_size("25%", ram=1 << 40), 1 << 38)

    def test_default_cap_is_the_ram_less_the_reserve(self):
        self.assertEqual(b.default_cap(ram=16 << 30), 12 << 30)  # a quarter: 4G
        self.assertEqual(b.default_cap(ram=48 << 30), 36 << 30)  # a quarter: exactly 12G
        self.assertEqual(b.default_cap(ram=96 << 30), 84 << 30)  # capped at 12G


class Watch(unittest.TestCase):
    def test_the_largest_process_dies_and_the_command_goes_on(self):
        p, log = run("watch", HOG + '; echo "after $?"')
        self.assertIn("after 137", p.stdout)
        self.assertNotIn("hog finished", p.stdout)
        self.assertEqual(p.returncode, 0)
        self.assertIn("killed", log)

    def test_an_orphan_in_the_group_is_still_counted(self):
        p, log = run("watch", "(" + HOG + " &); sleep 4; echo parent-done")
        self.assertIn("parent-done", p.stdout)
        self.assertIn("killed", log)

    def test_under_the_cap_nothing_dies(self):
        p, log = run("watch", 'python3 -c "x = bytearray(20 << 20)"; echo "rc $?"')
        self.assertIn("rc 0", p.stdout)
        self.assertEqual(log, "")

    def test_the_exit_code_is_the_commands(self):
        self.assertEqual(run("watch", "exit 3")[0].returncode, 3)


@unittest.skipUnless(b.systemd_available(), "no systemd user manager with the memory controller")
class Systemd(unittest.TestCase):
    def test_the_largest_process_dies_and_the_scope_goes_on(self):
        p, _ = run("systemd", HOG + '; sleep 3; echo "after $?"')
        self.assertIn("after 0", p.stdout)   # $? is sleep's; the scope survived the kill
        self.assertNotIn("hog finished", p.stdout)
        self.assertEqual(p.returncode, 0)

    def test_the_exit_code_is_the_commands(self):
        self.assertEqual(run("systemd", "exit 3")[0].returncode, 3)


if __name__ == "__main__":
    unittest.main()
