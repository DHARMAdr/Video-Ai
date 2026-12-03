"""
jobs.py - runs long tasks (making shorts takes minutes) in the background.

WHY it exists:
    If the window waited for the work to finish, it would freeze. Instead the window starts a
    "job", then asks every second "how is it going?" and shows percent, time left and log lines.

HOW it works:
    - JobManager.start() creates a Job and runs your function in a new thread. Your function
      receives a `log(text)` function; every call adds one line to job.log.
    - v0.17: up to MAX_PARALLEL (2) jobs run at the same time; more wait in a queue ("queued").
      So you can start shots from a second upload while an export is rendering.
    - Real progress: the work reports percent through progress.py (see there). snapshot() sends
      percent, stage, seconds left, and the flags paused / cancelled. The percent stays at 99 until done.
    - Cancel stops ffmpeg and the job ends as "cancelled". Pause freezes ffmpeg until Resume.
    - Every change is saved in <output>/_jobs.json (the request that started the job, its percent
      and status). If the app or PC stops in the middle, the next start marks the job "interrupted"
      and the window offers "Resume": it sends the same request again (finished files are kept, the
      unfinished video is made again from its start).

HOW TO IMPROVE:
    - Run each job in its own process so a crash in one never touches another.
    - Let a job continue in the middle of one ffmpeg run (needs segment-based rendering).
"""

import json
import threading
import time
import traceback
import uuid
from pathlib import Path

from .. import progress

MAX_PARALLEL = 2          # jobs running at the same time; the rest wait in the queue
KEEP_STATE = 30           # how many finished jobs are remembered in _jobs.json


class Job:
    """One background task and everything the window needs to show about it."""

    def __init__(self, kind: str, label: str = "", request=None):
        self.id = uuid.uuid4().hex[:10]
        self.kind = kind
        self.label = label or kind
        self.request = request           # {"path": "/api/...", "body": {...}} so it can be resumed
        self.status = "queued"           # queued -> running (-> paused) -> done | error | cancelled
        self.log = []                    # list of text lines
        self.result = None               # whatever the task returned
        self.error = None                # friendly error text if it failed
        self.created = time.time()
        self.started = None              # when it really began (after waiting in the queue)
        self.finished = None
        self.control = progress.Control()
        self.lock = threading.Lock()

    def write(self, text) -> None:
        """Add a log line (this is the `log` function the tasks receive)."""
        with self.lock:
            self.log.append(str(text))

    def eta(self):
        """Seconds left, from how fast the percent moved. None until there is enough to estimate."""
        percent = self.control.percent
        if self.status not in ("running", "paused") or not percent or percent < 3 or not self.started:
            return None
        spent = time.time() - self.started
        return max(0.0, spent * (100.0 - percent) / percent)

    def brief(self) -> dict:
        percent = 100.0 if self.status == "done" else self.control.percent
        return {"id": self.id, "kind": self.kind, "label": self.label, "status": self.status,
                "percent": None if percent is None else round(percent, 1), "stage": self.control.stage,
                "eta": None if self.eta() is None else round(self.eta()),
                "error": self.error, "started": self.started, "finished": self.finished,
                "errors": 1 if self.error else 0,
                "resumable": bool(self.request) and self.status in ("error", "cancelled", "interrupted")}


class JobManager:
    """Keeps all jobs of this session."""

    def __init__(self, state_file=None):
        self.jobs = {}
        self.order = []                  # ids, oldest first
        self._lock = threading.Lock()
        self._slots = threading.Semaphore(MAX_PARALLEL)
        self.on_error = None             # optional function(kind, friendly_text, traceback): the error log listens here
        self.state_file = Path(state_file) if state_file else None
        self.request = threading.local() # the HTTP request being handled right now (set by the server)
        self.old = self._load_old()      # jobs of an earlier run that did not finish

    # ---- starting ---------------------------------------------------------------------------------------
    def start(self, kind: str, func, label: str = "") -> Job:
        """Run func(log) in a thread. If MAX_PARALLEL jobs are running, the new one waits in the queue."""
        asked = getattr(self.request, "value", None)
        job = Job(kind, label, asked)
        with self._lock:
            running = sum(1 for j in self.jobs.values() if j.status in ("running", "paused"))
            # a free place means it is "running" right away (older code and tests wait for "running" to end)
            job.status = "running" if running < MAX_PARALLEL else "queued"
            self.jobs[job.id] = job
            self.order.append(job.id)
        self._save()

        def runner():
            self._slots.acquire()                            # waits here while the queue is full
            try:
                if job.control.cancelled:                    # cancelled while it was waiting
                    job.status = "cancelled"
                    return
                job.status = "paused" if job.control.paused else "running"
                job.started = time.time()          # the clock (and the time-left estimate) starts here, not in the queue
                self._save()
                progress.bind(job.control)
                log = job.write
                try:
                    job.result = func(log)
                    job.status = "done"
                except progress.Cancelled:
                    job.status = "cancelled"
                    job.error = "Cancelled by you."
                    job.write("Cancelled.")
                except Exception as exc:                     # show every failure in the window
                    job.error = _friendly(exc)
                    trace = traceback.format_exc()
                    job.write(trace)                         # full details stay in the log
                    job.status = "error"
                    if self.on_error:
                        self.on_error(f"task: {kind}", job.error, trace)
            finally:
                progress.unbind()
                job.finished = time.time()
                self._slots.release()
                self._save()

        threading.Thread(target=runner, daemon=True).start()
        return job

    def busy(self) -> bool:
        """True when every slot is taken (new work would have to wait)."""
        return sum(1 for j in self.jobs.values() if j.status in ("running", "paused")) >= MAX_PARALLEL

    def any_running(self) -> bool:
        return any(j.status in ("running", "paused", "queued") for j in self.jobs.values())

    # ---- control ----------------------------------------------------------------------------------------
    def cancel(self, job_id: str) -> dict:
        job = self._get(job_id)
        if job.status in ("queued", "running", "paused"):
            job.control.cancel()
            if job.status == "queued":
                job.status = "cancelled"
                job.error = "Cancelled by you."
                job.finished = time.time()
            self._save()
        return job.brief()

    def pause(self, job_id: str, on: bool = True) -> dict:
        job = self._get(job_id)
        if job.status in ("running", "paused"):
            job.control.pause(on)
            job.status = "paused" if on else "running"
            self._save()
        return job.brief()

    def _get(self, job_id: str) -> Job:
        job = self.jobs.get(job_id)
        if job is None:
            raise KeyError("Unknown task.")
        return job

    # ---- reading ----------------------------------------------------------------------------------------
    def snapshot(self, job_id: str, since: int = 0) -> dict:
        """State of a job + only the log lines after index `since`."""
        job = self._get(job_id)
        with job.lock:
            lines = job.log[since:]
            out = job.brief()
            out.update({"log": lines, "next": since + len(lines), "result": job.result})
            return out

    def listing(self) -> dict:
        """All jobs of this session (newest first) plus the ones an earlier run left unfinished."""
        rows = []
        for i in reversed(self.order):
            row = self.jobs[i].brief()
            if row["resumable"]:
                row["request"] = self.jobs[i].request          # the window re-sends this to resume
            rows.append(row)
        return {"jobs": rows, "interrupted": self.old}

    def forget_old(self, job_id: str) -> None:
        self.old = [o for o in self.old if o.get("id") != job_id]
        self._save()

    # ---- remembering across restarts ---------------------------------------------------------------------
    def _load_old(self) -> list:
        if not self.state_file:
            return []
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        old = []
        for row in data.get("jobs", []):
            if row.get("status") in ("queued", "running", "paused", "interrupted") and row.get("request"):
                row["status"] = "interrupted"
                old.append(row)
        return old[-10:]

    def _save(self) -> None:
        if not self.state_file:
            return
        rows = []
        for job_id in self.order[-KEEP_STATE:]:
            job = self.jobs[job_id]
            row = job.brief()
            row["request"] = job.request
            rows.append(row)
        rows = self.old + rows
        try:
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"jobs": rows}, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.state_file)                     # replace = a crash never leaves a half file
        except OSError:
            pass                                             # remembering is a bonus, never a reason to fail


def _friendly(exc: Exception) -> str:
    """Turn technical errors into one understandable sentence."""
    text = str(exc) or exc.__class__.__name__
    if exc.__class__.__name__ == "CalledProcessError":
        return "ffmpeg could not process this video. The file may be damaged or an unusual format."
    if isinstance(exc, ModuleNotFoundError) and "faster_whisper" in text:
        return "The speech recognition part is missing from this build."
    return text
