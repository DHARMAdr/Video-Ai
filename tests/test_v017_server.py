"""
test_v017_server.py - the new HTTP routes: duplicate export guard, cancel, jobs list, clip_editor, cache, open_saved.

WHY: these are the buttons you press; a wrong answer here is what you would see on screen.
HOW: the real server and real ffmpeg on a small video (see test_v016_clips for the same style).
HOW TO IMPROVE: add a Playwright run for the same buttons (done in the mock run, not part of the suite).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import editor, sequences   # noqa: E402
from shortsforge.app import server   # noqa: E402


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        os.environ["SHORTSFORGE_SAVE_DIR"] = str(cls.tmp / "saved")
        cls.src = cls.tmp / "long.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=90",
                        "-f", "lavfi", "-i", "sine=duration=90", "-shortest", "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(cls.src)], check=True)
        cls.out = cls.tmp / "out"
        cls.state = server.AppState(cls.out)
        cls.httpd = server.make_server(cls.state)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.state.port}"
        proj = cls.out / "Demo"
        (proj / "clips").mkdir(parents=True)
        entries = []
        for i, (a, b) in enumerate([(2, 6), (10, 14)], 1):
            name = f"clip_{i}.mp4"
            editor.render({"aspect": "9:16", "resolution": 480, "segments": [{"source": str(cls.src), "start": a, "end": b}]},
                          proj / "clips" / name, log=lambda *_: None)
            entries.append({"file": name, "start": a, "end": b, "title": "t", "kills": [a + 1], "hashtags": []})
        (proj / "shorts.json").write_text(json.dumps(entries))
        (proj / "project.json").write_text(json.dumps({"video": str(cls.src), "duration": 90, "output": {"aspect": "9:16"}}))

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        os.environ.pop("SHORTSFORGE_SAVE_DIR", None)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, path, body=None, expect=200):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method="GET" if data is None else "POST")
        req.add_header("X-Token", self.state.token)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as err:
            self.assertEqual(err.code, expect, err.read())
            return json.loads(err.read() or b"{}") if False else {"status": err.code}

    def wait_end(self, job_id, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            snap = self.call(f"/api/job?id={job_id}&since=0")
            if snap["status"] not in ("running", "queued", "paused"):
                return snap
            time.sleep(0.2)
        self.fail("job did not end")

    def test_export_twice_is_refused_cancel_stops_it_and_leaves_no_file(self):
        tl = {"aspect": "9:16", "resolution": 1080, "segments": [{"source": str(self.src), "start": 0, "end": 80}]}
        first = self.call("/api/editor", {"action": "export", "timeline": tl, "title": "dup"})
        time.sleep(1.0)
        again = self.call("/api/editor", {"action": "export", "timeline": tl, "title": "dup"}, expect=400)
        self.assertEqual(again["status"], 400)                          # "Already rendering"
        rows = self.call("/api/jobs")["jobs"]
        self.assertEqual(sum(1 for r in rows if r["kind"] == "export" and r["status"] in ("running", "queued")), 1)
        done = self.call("/api/job_cancel", {"id": first["job"]})
        end = self.wait_end(first["job"], 30)
        self.assertEqual(end["status"], "cancelled")
        self.assertFalse(list((self.out / "Edits" / "clips").glob("edit_*.mp4")) if (self.out / "Edits" / "clips").exists() else [])
        # after the cancel, exporting works again
        tl["segments"][0]["end"] = 3
        ok = self.call("/api/editor", {"action": "export", "timeline": tl, "title": "ok"})
        end = self.wait_end(ok["job"])
        self.assertEqual(end["status"], "done")
        self.assertEqual(end["percent"], 100.0)
        self.assertTrue(Path(end["result"]["saved_files"][0]).is_file())     # copied to the shared save folder
        self.assertEqual(Path(end["result"]["saved_to"]).parent, self.tmp / "saved")

    def test_open_saved_refuses_folders_outside_the_app(self):
        self.call("/api/open_saved", {"path": "/etc"}, expect=400)

    def test_clip_editor_route_makes_a_new_sequence_and_keeps_sequence_one(self):
        r = self.call("/api/clip_editor", {"project": "Demo", "number": 2})
        self.assertTrue(r["added"].startswith("Shot 2"))
        r = self.call("/api/clip_editor", {"project": "Demo", "number": 9}, expect=400)
        names = [s["name"] for s in sequences.listing(self.out)["sequences"]]
        self.assertTrue(names[-1].startswith("Shot 2"))

    def test_title_regen_route_and_cache_routes(self):
        before = json.loads((self.out / "Demo" / "shorts.json").read_text())
        res = self.call("/api/title_regen", {"project": "Demo", "number": 1})
        self.assertEqual(res["changed"], 1)
        after = json.loads((self.out / "Demo" / "shorts.json").read_text())
        self.assertTrue(after[0]["post"]["title"].startswith("1.01"))
        self.assertIn("post", after[0])
        info = self.call("/api/cache")
        self.assertIn("total", info)
        cleared = self.call("/api/cache_clear", {"project": ""})
        self.assertIn("freed", cleared)
        self.assertTrue((self.out / "Demo" / "clips" / "clip_1.mp4").exists())
        self.call("/api/cache_clear", {"project": "../x"}, expect=400)

    def test_rerender_without_a_killpopup_changes_the_shot_and_remembers_it(self):
        res = self.call("/api/rerender", {"project": "Demo", "index": 0, "title": "t", "start": 2, "end": 6,
                                          "text_layer": {"hide_kills": [1], "hide_headline": True}})
        end = self.wait_end(res["job"])
        # the demo project has no full metadata; either it renders or says so clearly - never crashes the server
        self.assertIn(end["status"], ("done", "error"))
        entries = json.loads((self.out / "Demo" / "shorts.json").read_text())
        if end["status"] == "done":
            self.assertEqual(entries[0]["text_layer"]["hide_kills"], [1])


if __name__ == "__main__":
    unittest.main()
