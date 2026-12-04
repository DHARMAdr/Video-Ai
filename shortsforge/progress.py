"""
progress.py - one shared way to report REAL progress, pause and cancel from deep inside the work.

WHY it exists:
    The old window only showed text lines, and the bar could hit "100%" while ffmpeg was still working,
    because it counted steps, not seconds. You also had no Cancel or Pause. The long work (ffmpeg,
    frame scanning) lives many calls below the job, so a shared helper is simpler than passing a
    "progress" argument through every function.

HOW it works (plain words):
    - Each background job has a Control object (percent, stage text, cancel flag, pause flag).
      The job thread "binds" it, so any code on that thread can call progress.report(...).
    - span(lo, hi): "the next block of work is the part from lo to hi of the whole". Spans nest, so
      "shot 3 of 10" can contain "ffmpeg is 40% done" and the result is 20% + 4% = 24% overall.
    - run_ffmpeg() starts ffmpeg with "-progress pipe:1", reads how many seconds are finished, and turns it
      into a fraction. It also kills ffmpeg when you press Cancel and freezes it when you press Pause.
    - checkpoint(): code that loops calls this now and then. It raises Cancelled after Cancel and waits
      while paused.
    - The percent never goes down and stays at 99 until the job itself says "done".

HOW TO IMPROVE:
    - Report more stages of analysis (speech recognition, face finding).
    - Pause on Windows uses NtSuspendProcess (not tested on a real Windows PC by the author).
"""

import os
import signal
import subprocess
import threading
import time
from contextlib import contextmanager

_local = threading.local()


class Cancelled(Exception):
    """Raised inside the work when you pressed Cancel."""


class Control:
    """Everything the window needs to know about one running job, plus the Cancel / Pause flags."""

    def __init__(self):
        self.percent = None            # None = not known yet (the window shows a moving bar)
        self.stage = ""
        self.cancelled = False
        self.paused = False
        self.proc = None               # the ffmpeg process running right now (so Cancel can stop it)
        self.updated = time.time()
        self.lock = threading.Lock()

    def set(self, percent: float, stage=None) -> None:
        with self.lock:
            value = max(0.0, min(99.0, float(percent)))
            if self.percent is None or value > self.percent:       # never goes backwards
                self.percent = value
            if stage:
                self.stage = str(stage)[:120]
            self.updated = time.time()

    def cancel(self) -> None:
        self.cancelled = True
        self.paused = False
        proc = self.proc
        if proc is not None:
            _suspend(proc, False)      # a frozen process cannot die politely
            try:
                proc.kill()
            except OSError:
                pass

    def pause(self, on: bool) -> None:
        self.paused = bool(on)
        proc = self.proc
        if proc is not None:
            _suspend(proc, self.paused)


def bind(control) -> None:
    _local.control = control
    _local.spans = []


def unbind() -> None:
    _local.control = None
    _local.spans = []


def current():
    return getattr(_local, "control", None)


def _map(fraction: float) -> float:
    """Turn a fraction inside the innermost span into a fraction of the whole job."""
    value = max(0.0, min(1.0, fraction))
    for lo, hi in reversed(getattr(_local, "spans", [])):
        value = lo + value * (hi - lo)
    return value


def report(fraction: float, stage=None) -> None:
    """The current block of work is `fraction` (0 to 1) done."""
    control = current()
    if control is not None:
        control.set(_map(fraction) * 100.0, stage)


@contextmanager
def span(lo: float, hi: float, stage=None):
    """The block inside covers the part lo..hi (0 to 1) of the enclosing block."""
    spans = getattr(_local, "spans", None)
    if spans is None:
        _local.spans = spans = []
    spans.append((float(lo), float(hi)))
    if stage and current() is not None:
        current().stage = str(stage)[:120]
    try:
        yield
    finally:
        spans.pop()
        report(hi)                     # the block is finished: the enclosing block has reached this block's end


def checkpoint() -> None:
    """Call between steps: stops with Cancelled after Cancel, waits while paused."""
    control = current()
    if control is None:
        return
    while control.paused and not control.cancelled:
        time.sleep(0.2)
    if control.cancelled:
        raise Cancelled("Cancelled.")


def _suspend(proc, on: bool) -> None:
    """Freeze / unfreeze a child process (Pause). Best effort: errors are ignored."""
    try:
        if os.name == "nt":
            import ctypes
            handle = ctypes.windll.kernel32.OpenProcess(0x1F0FFF, False, proc.pid)
            (ctypes.windll.ntdll.NtSuspendProcess if on else ctypes.windll.ntdll.NtResumeProcess)(handle)
            ctypes.windll.kernel32.CloseHandle(handle)
        else:
            os.kill(proc.pid, signal.SIGSTOP if on else signal.SIGCONT)
    except Exception:
        pass


def run_ffmpeg(cmd: list, cwd=None, duration=None, check: bool = True) -> subprocess.CompletedProcess:
    """Run ffmpeg like subprocess.run, but with real progress, Cancel and Pause.

    duration: seconds of OUTPUT this command will make; with it, progress is reported while it runs.
    Raises subprocess.CalledProcessError (stderr kept) when check is True and ffmpeg fails.
    """
    checkpoint()
    full = list(cmd)
    if duration and full and full[0] == "ffmpeg" and "-progress" not in full:
        full[1:1] = ["-progress", "pipe:1", "-nostats"]
    proc = subprocess.Popen(full, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace",     # Windows default cp1252 can choke on ffmpeg text and then
                            stdin=subprocess.DEVNULL)               # the unread pipe fills up and ffmpeg freezes
    control = current()
    if control is not None:
        control.proc = proc
        if control.paused:
            _suspend(proc, True)
    errors = []
    def drain():
        try:
            errors.append(proc.stderr.read())
        except Exception:                                  # noqa: BLE001  (never let this thread die with a full pipe)
            errors.append("")
    reader = threading.Thread(target=drain, daemon=True)
    reader.start()                                     # keeps the pipe empty so ffmpeg never blocks
    try:
        for line in proc.stdout:
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    seconds = int(line.split("=", 1)[1]) / 1_000_000.0
                except ValueError:
                    continue
                if duration:
                    report(seconds / float(duration))
            if control is not None and control.cancelled:
                break
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        reader.join(timeout=2)
        for pipe in (proc.stdout, proc.stderr):                      # close both pipes (no leaked files)
            try:
                pipe.close()
            except OSError:
                pass
        if control is not None:
            control.proc = None
    stderr = errors[0] if errors else ""
    if control is not None and control.cancelled:
        raise Cancelled("Cancelled.")
    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(proc.returncode, full, stderr=stderr)
    return subprocess.CompletedProcess(full, proc.returncode, "", stderr)
