"""v0.20 routes: /api/voiceover (a sound-only recording must be accepted) and /api/prefs (settings survive).
Why: a first version of the voiceover route used a probe that needs a picture, so every recording failed."""
import json
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from shortsforge.app import server


class V020Routes(unittest.TestCase):
    def test_voiceover_and_prefs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw = tmp / "mic.webm"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5",
                            "-c:a", "libopus", str(raw)], check=True)
            state = server.AppState(tmp / "app")
            httpd = server.make_server(state)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{state.port}"

            def call(path, data=None):
                req = urllib.request.Request(base + path, data=data, headers={"X-Token": state.token})
                return json.loads(urllib.request.urlopen(req, timeout=60).read())
            try:
                got = call("/api/voiceover", raw.read_bytes())
                self.assertTrue(Path(got["path"]).is_file())
                self.assertAlmostEqual(got["duration"], 1.5, delta=0.3)
                call("/api/prefs", json.dumps({"set": {"sf-look": "glass", "other": "ignored"}}).encode())
                saved = call("/api/prefs")["prefs"]
                self.assertEqual(saved.get("sf-look"), "glass")
                self.assertNotIn("other", saved)           # only "sf*" keys are kept
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
