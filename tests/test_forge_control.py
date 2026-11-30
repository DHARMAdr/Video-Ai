"""
test_forge_control.py - a MOCK RUN of the whole app: the real server, real ffmpeg, no AI model.

WHY: you asked that Forge can control everything (settings, finding videos, the editor, rendering)
     by text or voice, and that I check it works. This drives the app only through the chat box
     (POST /api/chat), exactly as a person typing or speaking would, then checks the results.
HOW: voice is simulated by replacing the speech model with a stand-in that returns fixed words;
     what matters is that those words go through the same chat route as typed ones.
HOW TO IMPROVE: add a test per new phrase; add a mocked AI provider to cover the tool-calling path.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import ingest, timeline_ops   # noqa: E402
from shortsforge.app import router, server, voice   # noqa: E402


class ForgeControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.videos = cls.tmp / "my recordings"
        cls.videos.mkdir()
        cls.video = cls.videos / "myclip.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=size=320x180:rate=25:duration=20", "-f", "lavfi", "-i", "sine=duration=20",
                        "-shortest", "-pix_fmt", "yuv420p", str(cls.video)], check=True)
        cls.state = server.AppState(cls.tmp / "out")
        cls.httpd = server.make_server(cls.state)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.state.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, path, body=None, raw=None):
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, method="GET" if data is None else "POST")
        req.add_header("X-Token", self.state.token)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())

    def say(self, text):
        """Type a message to Forge. Returns its reply data."""
        return self.call("/api/chat", {"text": text})

    def draft(self):
        return timeline_ops.Draft(self.state.out_dir).load()

    def wait_job(self, job_id, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            job = self.call(f"/api/job?id={job_id}&since=0")
            if job["status"] != "running":
                return job
            time.sleep(0.5)
        self.fail("job did not finish")

    def test_whole_session_by_chat(self):
        # 1. settings: tell Forge where the recordings are, then ask it to find the video
        r = self.say(f"add folder {self.videos}")
        self.assertIn("video_folders", r["reply"])
        self.assertIn(str(self.videos), self.state.settings.public()["video_folders"])
        r = self.say("find my video myclip")
        self.assertIn("myclip.mp4", r["reply"])

        # 2. put it on the timeline
        r = self.say("add myclip.mp4 to the editor")
        self.assertTrue(any(u.get("do") == "editor_reload" for u in r["ui"]), r)
        self.assertEqual(len(self.draft()["segments"]), 1)

        # 3. the user's own example: cut a range
        r = self.say("cut 2 to 6 seconds")
        seg = self.draft()["segments"][0]
        self.assertAlmostEqual(seg["start"], 2, delta=0.05)
        self.assertAlmostEqual(seg["end"], 6, delta=0.05)

        # 4. text, slow motion, shape, size
        self.say('add text "WOW" at 1 second to the video')
        self.assertEqual(self.draft()["texts"][0]["text"], "WOW")
        self.say("make the whole video slow motion")
        self.assertEqual(self.draft()["segments"][0]["speed"], 0.5)
        self.say("make it square")
        self.assertEqual(self.draft()["aspect"], "1:1")

        # 5. undo goes back one step, redo returns
        self.say("undo")
        self.assertEqual(self.draft()["aspect"], "9:16")
        self.say("redo")
        self.assertEqual(self.draft()["aspect"], "1:1")

        # 6. the editor screen reads the same draft
        self.assertEqual(self.call("/api/editor")["draft"]["aspect"], "1:1")

        # 7. what is on the timeline
        self.assertIn("1 piece", self.say("what is on the timeline")["reply"])

        # 8. export at 480p: a real render, started by chat
        r = self.say("export the timeline in 480p")
        self.assertTrue(r["jobs"], r)
        job = self.wait_job(r["jobs"][-1])
        self.assertEqual(job["status"], "done", job.get("error"))
        out = self.state.out_dir / job["result"]["file"]
        info = ingest.probe(out)
        self.assertEqual(info["width"], info["height"])               # square
        self.assertAlmostEqual(info["duration"], 8, delta=0.6)         # 4 s of video at half speed

        # 9. a mistake gets a readable answer, not a crash
        self.assertIn("no piece", self.say("delete piece 9")["reply"].lower())
        self.assertIn("between", self.say("split the timeline at 500").get("reply", "").lower())

    def test_voice_becomes_text_then_runs(self):
        """The microphone sends sound to /api/voice; the words come back as text for the chat box."""
        with mock.patch.object(voice, "transcribe_audio", return_value="clear the timeline"):
            said = self.call("/api/voice", raw=b"RIFF....fake audio")
        self.assertEqual(said["text"], "clear the timeline")
        self.say(f"add {self.video} to the editor") if False else None
        self.call("/api/editor", {"action": "save", "timeline": ops_with(self.video)})
        self.say(said["text"])                                       # the page sends the same text
        self.assertEqual(self.draft()["segments"], [])

    def test_tools_the_ai_can_call(self):
        """The AI route: the same actions through the ToolBox, as a model would call them."""
        from shortsforge.app.assistant import ToolBox
        box = ToolBox(self.state)
        self.state.settings.update({"video_folders": [str(self.videos)]})
        out, _ = box.run("editor_clear", {})
        out, _ = box.run("editor_add_video", {"video": str(self.video), "start_seconds": 1, "end_seconds": 9})
        self.assertNotIn("error", json.loads(out), out)
        out, _ = box.run("editor_split", {"at_seconds": 4})
        self.assertEqual(len(json.loads(out)["timeline"]["pieces"]), 2)
        out, _ = box.run("editor_change", {"piece": 2, "filter": "sepia"})
        self.assertEqual(self.draft()["segments"][1]["filter"], "sepia")
        out, _ = box.run("editor_add_overlay", {"file": "arrow", "start_seconds": 1})
        self.assertEqual(len(self.draft()["overlays"]), 1)
        out, _ = box.run("app_state", {})
        self.assertIn("editor", json.loads(out))
        out, _ = box.run("set_settings", {"web_search": True})
        self.assertTrue(self.state.settings.public()["web"]["enabled"])
        self.state.settings.update({"web": {"enabled": False}})
        out, _ = box.run("editor_add_video", {"video": "/etc/passwd"})      # not allowed
        self.assertIn("error", json.loads(out))

    def test_phone_cannot_change_settings(self):
        from shortsforge.app.assistant import ToolBox
        box = ToolBox(self.state, remote=True)
        out, _ = box.run("set_settings", {"name": "X"})
        self.assertIn("error", json.loads(out))
        out, _ = box.run("editor_add_music", {"path": str(self.video)})
        self.assertIn("error", json.loads(out))


def ops_with(video):
    return timeline_ops.add_video(timeline_ops.empty(), str(video))


if __name__ == "__main__":
    unittest.main()


class ActivityAndShortcuts(unittest.TestCase):
    """v0.15: the error report, the Activity data and keyboard shortcut control."""

    @classmethod
    def setUpClass(cls):
        ForgeControl.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        ForgeControl.tearDownClass.__func__(cls)

    call = ForgeControl.call
    say = ForgeControl.say
    wait_job = ForgeControl.wait_job

    def test_failed_task_shows_in_activity_and_report(self):
        def boom(log):
            log("starting")
            raise RuntimeError("test failure with key sk-abcdefghijklmnop1234")
        job = self.state.jobs.start("unit-test", boom)
        self.wait_job(job.id)
        act = self.call("/api/activity")
        self.assertEqual(act["jobs"][0]["status"], "error")
        self.assertTrue(any("test failure" in e["message"] for e in act["errors"]))
        text = self.call("/api/report")["text"]
        self.assertIn("ShortsForge error report", text)
        self.assertIn("test failure", text)
        self.assertIn("Traceback", text)
        self.assertNotIn("sk-abcdefghijklmnop1234", text)           # secrets are hidden
        self.assertIn("For Claude", text)

    def test_page_errors_are_logged_and_cleared(self):
        self.call("/api/clienterror", {"where": "editor.js:10", "message": "x is not a function", "stack": "at y"})
        self.assertTrue(any(e["where"].startswith("window: editor.js") for e in self.call("/api/activity")["errors"]))
        self.call("/api/clear_errors", {})
        self.assertEqual(self.call("/api/activity")["errors"], [])

    def test_shortcuts_by_chat(self):
        keys = [{"label": "Split at red line", "key": "Ctrl+B"}, {"label": "Undo", "key": "Ctrl+Z"},
                {"label": "Play / pause", "key": "Space"}, {"label": "Zoom timeline in", "key": "Ctrl+="}]
        self.call("/api/shortcuts", {"keys": keys})
        self.assertIn("Split at red line: Ctrl+B", self.say("list shortcuts")["reply"])
        r = self.say("change the shortcut for split to S")
        self.assertTrue(any(u.get("do") == "editor_keys_reload" for u in r["ui"]))
        self.assertEqual(self.call("/api/shortcuts")["overrides"], {"Split at red line": "S"})
        self.assertIn("already used", self.say("change the shortcut for undo to S")["reply"])
        r = self.say("zoom the timeline in")
        self.assertTrue(any(u.get("do") == "editor_run" for u in r["ui"]))
        self.say("reset shortcuts")
        self.assertEqual(self.call("/api/shortcuts")["overrides"], {})

    def test_open_activity_and_copy_report_by_chat(self):
        r = self.say("show errors")
        self.assertTrue(any(u.get("screen") == "activity" for u in r["ui"]))
        r = self.say("copy the error report")
        self.assertTrue(any(u.get("do") == "copy_report" for u in r["ui"]))
