"""
test_v018_winfix.py - the portable-zip fix must be safe everywhere.

WHY: winfix removes Windows' "downloaded from the internet" tag. On Linux/Mac (and in these tests) it must do nothing and never crash.
HOW: call it and check nothing breaks; the real Windows check runs in the GitHub build ("Portable folder" step).
HOW TO IMPROVE: add a fake-Windows test by faking sys.platform and a tmp folder with ":Zone.Identifier" files.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge.app import winfix  # noqa: E402


class Winfix(unittest.TestCase):
    def test_safe_off_windows(self):
        if sys.platform == "win32":
            self.skipTest("Windows is checked in the build")
        self.assertEqual(winfix.unblock_app_files(), 0)

    def test_batch_launcher_and_readme_exist(self):
        root = Path(__file__).resolve().parent.parent / "packaging"
        self.assertIn("Unblock-File", (root / "Start-ShortsForge.bat").read_text())
        self.assertIn("Unblock", (root / "PORTABLE-README.txt").read_text())


if __name__ == "__main__":
    unittest.main()
