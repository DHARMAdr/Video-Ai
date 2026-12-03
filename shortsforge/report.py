"""
report.py - the error log and the "copy this and send it for fixing" report.

WHY it exists:
    When something fails you need two things: to SEE what the app is doing, and a text you can copy
    and paste to Claude (or anyone) so the bug can be fixed without guessing. This file keeps the
    recent errors and builds that text.

HOW it works:
    - ErrorLog keeps the last 60 errors in memory (and in _errors.log inside the output folder).
      Failed tasks, server errors and errors in the page (JavaScript) all arrive here.
    - activity(state) lists tasks with their newest log lines: this feeds the Activity screen.
    - build(state) returns ONE plain text: version, computer, settings (no secrets), recent errors with
      full details, last tasks with log tails, and the editor timeline. It ends with a ready sentence
      to paste to Claude.

HOW TO IMPROVE:
    - Add the last screenshot of the window; attach the failing video's ffprobe output;
      add a "send to GitHub issue" button.
"""

import json
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

SECRET = re.compile(r"(?i)(api[_-]?key|token|secret|authorization|password)([\"'\s:=]+)([^\s\"',}]{6,})")


def scrub(text) -> str:
    """Hide keys and tokens so a report is safe to paste."""
    text = SECRET.sub(lambda m: m.group(1) + m.group(2) + "***hidden***", str(text))
    text = re.sub(r"\b(sk-[A-Za-z0-9_-]{8,}|tvly-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{10,})", "***hidden***", text)
    return text


class ErrorLog:
    """The recent errors of this run."""

    def __init__(self, file=None):
        self.items = deque(maxlen=60)
        self.file = Path(file) if file else None
        self._lock = threading.Lock()

    def add(self, where: str, message: str, trace: str = "") -> None:
        item = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "where": str(where)[:120],
                "message": scrub(message)[:600], "trace": scrub(trace)[:6000]}
        with self._lock:
            if self.items and self.items[-1]["where"] == item["where"] and self.items[-1]["message"] == item["message"]:
                self.items[-1]["count"] = self.items[-1].get("count", 1) + 1       # the same error again
                return
            self.items.append(item)
        if self.file:
            try:
                with self.file.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(item) + "\n")
            except OSError:
                pass                                          # the log is a help, never a reason to fail

    def clear(self) -> None:
        with self._lock:
            self.items.clear()

    def list(self) -> list:
        with self._lock:
            return list(self.items)


def activity(state, lines: int = 40) -> dict:
    """Tasks (newest first) with percent, log tails and "stuck" hints, and the errors, for the Activity screen.

    A running task that has not moved its progress for 3 minutes is flagged "stuck": a long silent video
    step is normal for big files, but 3 minutes of nothing is worth a look (and a Cancel / try again).
    Tasks an earlier run left unfinished (app closed, PC off) are listed as "interrupted" with their request,
    so the window can offer Resume.
    """
    jobs = []
    for job in sorted(state.jobs.jobs.values(), key=lambda j: -j.created)[:12]:
        with job.lock:
            tail = [scrub(x) for x in job.log[-lines:]]
        brief = job.brief()
        quiet = time.time() - job.control.updated
        jobs.append({"id": job.id, "kind": job.kind, "label": job.label, "status": job.status,
                     "percent": brief["percent"], "stage": brief["stage"], "eta": brief["eta"],
                     "seconds": round(time.time() - job.started) if job.started and job.status in ("running", "paused") else 0,
                     "stuck": job.status == "running" and bool(job.started) and quiet > 180,
                     "error": scrub(job.error or ""), "log": tail,
                     "started": time.strftime("%H:%M:%S", time.localtime(job.started or job.created))})
    running = next((j for j in jobs if j["status"] == "running"), None)
    old = [{"id": o.get("id"), "kind": o.get("kind"), "percent": o.get("percent"), "request": o.get("request")}
           for o in state.jobs.old]
    return {"jobs": jobs, "interrupted": old, "errors": state.errors.list()[::-1],
            "working": bool(running), "working_on": running["kind"] if running else ""}


def _ffmpeg_line() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        return "ffmpeg: NOT FOUND"
    try:
        out = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=10).stdout
        return "ffmpeg: " + out.splitlines()[0]
    except Exception as exc:                                  # a report must still be produced
        return f"ffmpeg: found but did not answer ({exc})"


def build(state) -> str:
    """The full copyable report."""
    from . import __version__, timeline_ops
    parts = [f"ShortsForge error report - version {__version__}  (written so an AI can read it: what happened, where, and the steps)",
             f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"Computer: {platform.platform()} | Python {sys.version.split()[0]} | "
             f"{'packaged app' if getattr(sys, 'frozen', False) else 'from source'}",
             _ffmpeg_line()]
    s = state.settings.public()
    parts.append("Settings: " + json.dumps({"assistant": s.get("name"), "provider": s.get("provider"),
                                              "web_search": bool(s.get("web", {}).get("enabled")),
                                              "video_folders": s.get("video_folders", [])}))
    rows = activity(state, 0)
    parts.append(f"\n=== Tasks (newest first; interrupted = the app or PC stopped) ===")
    for j in rows["jobs"][:12]:
        parts.append(f"- {j['label'] or j['kind']}: {j['status']}"
                     + (f" {j['percent']}%" if j["percent"] is not None else "") + (f" [{j['stage']}]" if j["stage"] else "")
                     + (" STUCK?" if j["stuck"] else "") + (f" ERROR: {j['error']}" if j["error"] else ""))
    for o in rows["interrupted"]:
        parts.append(f"- {o['kind']}: interrupted at {o['percent']}% (earlier run)")
    errors = state.errors.list()
    parts.append(f"\n=== Recent errors ({len(errors)}) ===")
    for e in errors[-12:]:
        n = f" (x{e['count']})" if e.get("count", 1) > 1 else ""
        parts.append(f"[{e['time']}] {e['where']}{n}: {e['message']}")
        if e["trace"]:
            parts.append(e["trace"])
    ctx = getattr(state, "context", None) or {}
    parts.append("Screen / open video: " + json.dumps({k: ctx[k] for k in ("view", "video", "start", "end") if k in ctx}))
    try:                                                     # commands Forge did not understand (see _log_gap)
        gaps = (Path(state.out_dir) / "_gaps.jsonl").read_text(encoding="utf-8").splitlines()[-15:]
    except OSError:
        gaps = []
    if gaps:
        parts.append(f"\n=== Commands Forge did not understand ({len(gaps)} latest) ===")
        parts.extend(gaps)
    parts.append("\n=== Recent tasks ===")
    for j in activity(state, 60)["jobs"][:6]:
        parts.append(f"- {j['kind']} [{j['status']}] started {j['started']}" + (f" - {j['error']}" if j["error"] else ""))
        keep = j["log"] if j["status"] == "error" else j["log"][-12:]
        parts.extend("    " + x for x in keep)
    try:
        parts.append("\n=== Editor timeline ===\n" + json.dumps(timeline_ops.describe(
            timeline_ops.Draft(state.out_dir).load()))[:2500])
    except Exception as exc:
        parts.append(f"\n(editor summary unavailable: {exc})")
    parts.append("\n=== For Claude ===\nThis is an error report from my ShortsForge app (repo DHARMAdr/Video-Ai). "
                 "Please find the cause of the errors above, fix the code, add a test that would have caught it, "
                 "update PROJECT.md, push to main and run the Windows build.")
    return scrub("\n".join(parts))
