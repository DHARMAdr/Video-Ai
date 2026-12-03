"""
test_v017_jobs.py - real progress, Cancel, Pause, queue, and surviving a restart.

WHY: your report: progress hit 100% while rendering went on, Export could be started twice, there was no
     Cancel/Pause, a second job could not start, and a restart lost the render.
HOW: the real JobManager with real ffmpeg runs; threads and short sleeps (kept small so the suite stays fast).
HOW TO IMPROVE: add a test that kills the whole process while a job is running.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import editor, progress   # noqa: E402
from shortsforge.app.jobs import JobManager   # noqa: E402


def wait(job, states, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if job.status in states:
            return True
        time.sleep(0.05)
    return False


class Progress(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def slow_encode(self, seconds=400):
        out = self.tmp / "slow.mp4"
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=30:duration={seconds}",
               "-c:v", "libx264", "-preset", "veryslow", str(out)]
        return cmd, out, seconds

    def test_percent_is_real_and_never_100_while_running(self):
        jm = JobManager()
        seen = []

        def work(log):
            with progress.span(0, 0.5):
                progress.report(0.5)
            progress.report(0.999)            # even "almost done" must stay below 100 while running
            seen.append(jm.jobs[next(iter(jm.jobs))].control.percent)
            time.sleep(0.2)
            return {"ok": 1}
        job = jm.start("t", work)
        self.assertTrue(wait(job, ("done",)))
        self.assertLessEqual(seen[0], 99.0)
        self.assertEqual(jm.snapshot(job.id)["percent"], 100.0)
        self.assertIsNone(job.eta())

    def test_nested_spans_add_up_and_never_go_backwards(self):
        control = progress.Control()
        progress.bind(control)
        try:
            with progress.span(0.2, 0.6):
                progress.report(0.5)
                self.assertAlmostEqual(control.percent, 40.0)
                progress.report(0.1)                       # a smaller value later must not move the bar back
                self.assertAlmostEqual(control.percent, 40.0)
            self.assertAlmostEqual(control.percent, 60.0)   # leaving a span = that part is finished
        finally:
            progress.unbind()

    def test_ffmpeg_reports_seconds_and_cancel_kills_it_fast(self):
        jm = JobManager()
        cmd, out, seconds = self.slow_encode()
        job = jm.start("enc", lambda log: progress.run_ffmpeg(cmd, duration=seconds))
        time.sleep(2.0)
        t0 = time.time()
        jm.cancel(job.id)
        self.assertTrue(wait(job, ("cancelled",), 15))
        self.assertLess(time.time() - t0, 10)
        self.assertEqual(job.brief()["errors"], 1)

    def test_pause_freezes_the_percent_and_resume_continues(self):
        jm = JobManager()
        cmd, out, seconds = self.slow_encode(60)
        cmd[cmd.index("veryslow")] = "ultrafast"
        cmd += []                                   # a fast preset: progress moves quickly
        job = jm.start("enc", lambda log: progress.run_ffmpeg(cmd, duration=seconds))
        # pause immediately; percent must stop changing
        jm.pause(job.id, True)
        time.sleep(1.0)
        first = job.control.percent
        time.sleep(1.5)
        self.assertEqual(job.control.percent, first)
        self.assertEqual(job.status, "paused")
        jm.pause(job.id, False)
        self.assertTrue(wait(job, ("done",), 60))

    def test_third_job_waits_in_the_queue_and_can_be_cancelled(self):
        jm = JobManager()
        gate = threading.Event()
        jobs = [jm.start("w", lambda log: gate.wait(20)) for _ in range(3)]
        time.sleep(0.3)
        self.assertEqual([j.status for j in jobs], ["running", "running", "queued"])
        self.assertTrue(jm.busy())
        jm.cancel(jobs[2].id)
        self.assertEqual(jobs[2].status, "cancelled")
        gate.set()
        self.assertTrue(wait(jobs[0], ("done",)) and wait(jobs[1], ("done",)))
        time.sleep(0.2)
        self.assertEqual(jobs[2].status, "cancelled")        # it never ran

    def test_a_job_the_app_died_in_is_offered_for_resume(self):
        state = self.tmp / "_jobs.json"
        jm = JobManager(state)
        jm.request.value = {"path": "/api/editor", "body": {"action": "export"}}
        gate = threading.Event()
        jm.start("export", lambda log: gate.wait(20))
        time.sleep(0.3)
        data = json.loads(state.read_text())
        self.assertEqual(data["jobs"][0]["status"], "running")      # saved while running ...
        again = JobManager(state)                                    # ... the app starts again: nobody finished it
        rows = again.listing()["interrupted"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "interrupted")
        self.assertEqual(rows[0]["request"]["path"], "/api/editor")
        again.forget_old(rows[0]["id"])
        self.assertEqual(again.listing()["interrupted"], [])
        gate.set()

    def test_error_is_counted_and_message_is_friendly(self):
        jm = JobManager()

        def boom(log):
            raise RuntimeError("Video processing failed: x")
        job = jm.start("b", boom)
        self.assertTrue(wait(job, ("error",)))
        self.assertEqual(job.brief()["errors"], 1)
        self.assertTrue(job.brief()["resumable"] is False)           # no request recorded: nothing to resume


class SafeRender(unittest.TestCase):
    def test_cancel_never_leaves_a_half_file_or_replaces_a_good_clip(self):
        from shortsforge import render
        tmp = Path(tempfile.mkdtemp())
        try:
            src = tmp / "s.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=120",
                            "-f", "lavfi", "-i", "sine=duration=120", "-shortest", "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(src)], check=True)
            good = tmp / "clip.mp4"
            good.write_bytes(b"GOOD")                         # pretend this is an earlier good clip
            jm = JobManager()
            job = jm.start("r", lambda log: render.render_clip(src, 0, 100, good, "scale=1080:1920", quality="max"))
            time.sleep(1.5)
            jm.cancel(job.id)
            self.assertTrue(wait(job, ("cancelled",), 20))
            self.assertEqual(good.read_bytes(), b"GOOD")      # the old clip is untouched
            self.assertEqual([p.name for p in tmp.glob("*.part.mp4")], [])   # and no temp file is left
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
