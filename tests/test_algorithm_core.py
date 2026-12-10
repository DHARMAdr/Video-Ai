"""The copy in algorithm_core/ must keep working on its own and must not drift from the app's kill code."""
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def body(path):
    """File lines without imports (only the import lines may differ between the app and the copy)."""
    return [line for line in path.read_text().splitlines() if "import" not in line]


class AlgorithmCore(unittest.TestCase):
    def test_selftest_runs_alone(self):
        with tempfile.TemporaryDirectory() as cwd:
            r = subprocess.run([sys.executable, "-I", str(ROOT / "algorithm_core" / "selftest.py")], cwd=cwd,
                               capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("OK", r.stdout)

    def test_kill_code_same_as_app(self):
        for name in ("killfeed", "namefeed", "picture"):
            self.assertEqual(body(ROOT / "algorithm_core" / (name + ".py")),
                             body(ROOT / "shortsforge" / (name + ".py")), name)


if __name__ == "__main__":
    unittest.main()
