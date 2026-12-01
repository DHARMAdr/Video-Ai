"""
test_v016_context.py - Forge must know WHICH video you are looking at.

WHY: "crop from 2 to 6 minutes of the video" used to fail ("could not locate the video") because the
     chat sent only the typed words. Now the window sends its context (screen, open video, marked
     range) and Forge uses it. A video outside the usual folders must still be usable when it is
     the one on screen.
HOW: real server + real ffmpeg; the video lives in a folder that is NOT searched by the library.
HOW TO IMPROVE: add a test per new screen that sends context.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import timeline_ops   # noqa: E402
from shortsforge.app import server   # noqa: E402


class Context(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.video = cls.tmp / "elsewhere" / "stream part one.mp4"
        cls.video.parent.mkdir()
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=size=320x180:rate=25:duration=30", "-f", "lavfi", "-i", "sine=duration=30",
                        "-shortest", "-pix_fmt", "yuv420p", str(cls.video)], check=True)
        cls.state = server.AppState(cls.tmp / "out")
        cls.httpd = server.make_server(cls.state)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.state.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def say(self, text, context=None):
        body = {"text": text}
        if context is not None:
            body["context"] = context
        req = urllib.request.Request(self.base + "/api/chat", data=json.dumps(body).encode(), method="POST")
        req.add_header("X-Token", self.state.token)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())

    def pieces(self):
        return timeline_ops.describe(timeline_ops.Draft(self.state.out_dir).load())["pieces"]

    def setUp(self):
        self.say("clear the editor")

    def test_crop_range_of_the_video_uses_the_open_video(self):
        reply = self.say("crop from 5 seconds to 12 seconds of the video",
                         {"view": "teach", "video": str(self.video)})
        pieces = self.pieces()
        self.assertEqual(len(pieces), 1, reply["reply"])
        self.assertAlmostEqual(pieces[0]["to_source"] - pieces[0]["from_source"], 7, delta=0.5)

    def test_selected_range_from_teach_goes_to_the_editor(self):
        reply = self.say("send the selected part to the editor",
                         {"view": "teach", "video": str(self.video), "start": 10, "end": 20})
        pieces = self.pieces()
        self.assertEqual(len(pieces), 1, reply["reply"])
        self.assertAlmostEqual(pieces[0]["from_source"], 10, delta=0.5)
        self.assertAlmostEqual(pieces[0]["to_source"], 20, delta=0.5)

    def test_without_a_marked_range_it_says_so(self):
        reply = self.say("crop the selected part", {"view": "teach", "video": str(self.video)})
        self.assertIn("No time range", reply["reply"])

    def test_context_is_cleaned(self):
        ctx = server.clean_context({"view": "teach" * 20, "video": "x.txt", "start": 9, "end": 3})
        self.assertNotIn("video", ctx)
        self.assertNotIn("start", ctx)


if __name__ == "__main__":
    unittest.main()
