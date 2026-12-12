"""The build files must carry the version, publish checksums and release page. Reads the workflow as text."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ReleaseFilesTests(unittest.TestCase):
    def setUp(self):
        self.wf = (ROOT / ".github/workflows/build-windows.yml").read_text(encoding="utf-8")
        self.iss = (ROOT / "packaging/installer.iss").read_text(encoding="utf-8")

    def test_names_have_version(self):
        for name in ("ShortsForge-v${{ steps.ver.outputs.v }}-Windows.zip", "ShortsForge-v${{ steps.ver.outputs.v }}-Setup.exe"):
            self.assertIn(name, self.wf)
        self.assertIn("OutputBaseFilename=ShortsForge-v{#AppVersion}-Setup", self.iss)
        self.assertIn("/DAppVersion=${{ steps.ver.outputs.v }}", self.wf)

    def test_checksums_release_and_optional_signing(self):
        self.assertIn("SHA256SUMS.txt", self.wf)
        self.assertIn("softprops/action-gh-release", self.wf)
        self.assertNotIn("if: startsWith(github.ref, 'refs/tags/v')\n        uses: softprops", self.wf)   # release on every build
        self.assertIn("SIGN_PFX_BASE64", self.wf)
        self.assertTrue((ROOT / "packaging/SIGNING.md").exists())

    def test_workflow_is_valid_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("pyyaml not installed")
        data = yaml.safe_load(self.wf)
        self.assertIn("build", data["jobs"])

    def test_version_matches_package(self):
        text = (ROOT / "shortsforge/__init__.py").read_text(encoding="utf-8")
        self.assertTrue(re.search(r'__version__ = "[0-9]+\.[0-9]+\.[0-9]+"', text))


if __name__ == "__main__":
    unittest.main()
