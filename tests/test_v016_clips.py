"""
test_v016_clips.py - delete shots, the combined strip, several outputs by chat.

WHY: you could not delete created shots inside the app, there was no combined video below the shots,
     and reframing must come from the ORIGINAL video (no quality loss).
HOW: real server + real ffmpeg; a small fake project made like the app makes them.
HOW TO IMPROVE: add a browser test of the buttons (tests need Playwright).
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

from shortsforge import combine, ingest, timeline_ops   # noqa: E402
from shortsforge.app import router, server   # noqa: E402


def make_video(path, size="640x360", seconds=12):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc=size={size}:rate=25:duration={seconds}", "-f", "lavfi", "-i",
                    f"sine=duration={seconds}", "-shortest", "-pix_fmt", "yuv420p", str(path)], check=True)


class Clips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.source = cls.tmp / "long.mp4"
        make_video(cls.source)
        cls.out = cls.tmp / "out"
        cls.state = server.AppState(cls.out)
        cls.httpd = server.make_server(cls.state)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.state.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method="GET" if data is None else "POST")
        req.add_header("X-Token", self.state.token)
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())

    def job(self, started):
        import time
        for _ in range(300):
            snap = self.call(f"/api/job?id={started['job']}&since=0")
            if snap["status"] != "running":
                return snap
            time.sleep(0.2)
        self.fail("job did not finish")

    def project(self, name="Demo", n=3):
        folder = self.out / name
        (folder / "clips").mkdir(parents=True, exist_ok=True)
        entries = []
        for i in range(n):
            make_video(folder / "clips" / f"short_{i + 1:02d}.mp4", "360x640", 3)
            entries.append({"file": f"short_{i + 1:02d}.mp4", "start": i * 3, "end": i * 3 + 3, "title": f"Clip {i + 1}",
                            "hashtags": [], "score": {"total": 50}})
        (folder / "shorts.json").write_text(json.dumps(entries))
        (folder / "project.json").write_text(json.dumps({"mode": "talk", "video": str(self.source), "duration": 12}))
        return folder

    def say(self, text, context=None):
        body = {"text": text}
        if context:
            body["context"] = context
        return self.call("/api/chat", body)

    # ---- delete ----
    def test_delete_some_restore_and_all(self):
        self.project("DelA")
        r = self.call("/api/clip_delete", {"project": "DelA", "numbers": [1]})
        self.assertEqual(len(r["shorts"]), 2)
        self.assertEqual(r["deleted"], 1)
        r = self.call("/api/clip_restore", {"project": "DelA"})
        self.assertEqual(len(r["shorts"]), 3)
        r = self.call("/api/clip_delete", {"project": "DelA", "all": True})
        self.assertEqual(r["shorts"], [])

    def test_delete_all_by_chat(self):
        self.project("DelB")
        reply = self.say("delete all the shots", {"project": "DelB"})
        self.assertIn("confirm", reply["reply"].lower())          # v0.17: a clear yes is needed first
        self.assertTrue((self.out / "DelB" / "shorts.json").exists())
        reply = self.say("yes, delete all the shots", {"project": "DelB"})
        self.assertIn("Deleted all 3", reply["reply"])

    def test_delete_project_needs_confirmation(self):
        folder = self.project("DelC")
        reply = self.say("delete the project DelC")
        self.assertIn("confirm", reply["reply"].lower())
        self.assertTrue(folder.exists())
        self.say("yes, delete project DelC")
        self.assertFalse(folder.exists())
        self.assertTrue(self.source.exists())          # the original video is never touched

    def test_delete_project_refuses_bad_names(self):
        from shortsforge.app import edits
        for bad in ("../x", "_editor", "nothere", ""):
            with self.assertRaises(ValueError):
                edits.delete_project(self.out, bad)

    # ---- the combined strip ----
    def test_strip_is_cut_from_the_original_in_any_shape(self):
        folder = self.project("Strip")
        done = self.job(self.call("/api/strip_build", {"project": "Strip", "aspect": "16:9", "size": 720}))
        self.assertEqual(done["status"], "done", done)
        info = self.call("/api/project?name=Strip")["strip"]
        self.assertEqual(info["pieces"], 3)
        probe = ingest.probe(folder / "_strip" / "strip.mp4")
        self.assertEqual((probe["width"], probe["height"]), (1280, 720))
        # Same project again as vertical: cut from the original again, so nothing is lost to the 16:9 copy.
        self.job(self.call("/api/strip_build", {"project": "Strip", "aspect": "9:16", "size": 1080}))
        probe = ingest.probe(folder / "_strip" / "strip.mp4")
        self.assertEqual((probe["width"], probe["height"]), (1080, 1920))
        tl = json.loads((folder / "_strip" / "timeline.json").read_text())
        self.assertEqual({s["source"] for s in tl["segments"]}, {str(self.source)})

    def test_strip_original_keeps_the_source_size(self):
        folder = self.project("StripO")
        self.job(self.call("/api/strip_build", {"project": "StripO", "aspect": "original", "size": 0}))
        probe = ingest.probe(folder / "_strip" / "strip.mp4")
        self.assertEqual((probe["width"], probe["height"]), (640, 360))

    def test_strip_to_editor(self):
        self.project("StripE")
        self.job(self.call("/api/strip_build", {"project": "StripE", "aspect": "9:16", "size": 480}))
        self.call("/api/strip_editor", {"project": "StripE"})
        tl = timeline_ops.Draft(self.out).load()
        self.assertEqual(len(tl["segments"]), 3)

    # ---- several outputs by chat ----
    def test_export_desktop_and_mobile_by_chat(self):
        parsed = router.parse("export both desktop and mobile")
        self.assertEqual(parsed["tool"], "editor_set_outputs")
        self.assertEqual(parsed["args"]["shapes"], ["16:9", "9:16"])
        parsed = router.parse("export 16:9 and 9:16 and 1280x720")
        self.assertEqual(parsed["args"]["shapes"], ["16:9", "9:16", "1280x720"])


if __name__ == "__main__":
    unittest.main()
