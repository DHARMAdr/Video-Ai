"""
server.py - the small web server that connects the window to the real work.

WHY it exists:
    The window is a web page. A web page cannot touch your files or run ffmpeg by itself, so it
    asks this server ("make shorts from this video", "chat with the assistant", ...).

HOW it works:
    - Python's built-in http.server (nothing to install).
    - TWO possible doors into the same app:
        1. The LOCAL door: 127.0.0.1 only (this computer). Always on. Full power.
        2. The PHONE door ("phone access"): listens on your home Wi-Fi so a phone/tablet can use
           the app. OFF until you turn it on in Settings. It has LESS power: it cannot change
           settings, open folders on the PC, use the PC file picker, or read any PC path -
           it can only upload videos, make shorts, watch clips and chat.
    - SAFETY for both doors: a secret token (new at every start) is required, the Host name must
      be one we expect (stops "DNS rebinding"), and files are only served from the output folder
      (Documents/ShortsForge).
    - Video preview needs HTTP "Range" requests (jumping around in a clip); supported.

ROUTES (all need the token):
    GET  /                  the page              GET  /api/info        version, folders, mode
    GET  /api/projects      past projects         GET  /api/project     one project's clips
    GET  /api/job           progress of a task    GET  /files/...       a clip / picture
    GET  /api/chat          saved chat            GET  /api/settings    assistant settings (keys hidden)
    GET  /api/lan           phone-access status + QR code            (local door only)
    GET  /api/localai       built-in AI: models, download progress   (local door only)
    POST /api/localai       download / cancel / remove a model       (local door only)
    POST /api/posttext      AI writes titles + hashtags for a project
    GET  /api/videos        videos found on the PC     GET  /api/video   play one of them
    GET  /api/teach         what was taught            POST /api/teach   area / name / learn / reset
    GET  /api/find          example pictures, last search   POST /api/find  picture / search / make
    GET  /api/report        troubleshooting report (local door only)
    POST /api/voice         microphone recording -> text
    GET  /api/editor        editor choices + saved draft   GET /api/probe  video length/size
    POST /api/editor        save draft / preview / export
    POST /api/pick          file dialog           (local only)       POST /api/start       make shorts
    POST /api/calibrate     check kill scan       POST /api/rerender   export a clip again
    POST /api/open_folder   show in Explorer      (local only)       POST /api/upload      send a video
    POST /api/chat          talk to the assistant (built-in commands first, then the AI)
    POST /api/chat/clear    forget the chat       GET/POST /api/memory(/clear) the assistant's notes
    POST /api/feedback      thumbs up/down on an answer (saved to _feedback.jsonl for future training)
    POST /api/settings      save settings (local only)               POST /api/settings/test  try the AI
    POST /api/lan           turn phone access on/off (local only)

HOW TO IMPROVE:
    - Stream chat answers (Server-Sent Events) so words appear while the AI writes.
    - Add https + a pairing code for the phone door.
    - Add a Cancel route once the work runs in a separate process.
"""

import traceback
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import __version__, paths
from .. import combine, editor, ingest, packs, reframe, sequences, teach_refs, tts
from . import lan as lan_tools
from . import edits, findapi, library, report, strips, voice
from .assistant import looker
from .jobs import JobManager
from .localai import LocalAI, LocalAIError
from .memory import Memory
from .settings import Settings
from .prefs import Prefs

STATIC_DIR = Path(__file__).parent / "static"
CHUNK = 256 * 1024
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".wmv", ".ts"}
MAX_UPLOAD = 20 * 1024 ** 3            # 20 GB, a safety limit
MAX_CHAT_TEXT = 4000                   # characters per chat message
MAX_STORED_CHAT = 200                  # messages kept in the chat file
NO_AI_REPLY = ("I can do video commands without any AI. Type **help** to see them, for example "
               "\"make 5 shorts from my last video\" or \"show my projects\".\n\n"
               "For open questions (ideas, writing, explanations) I need an AI connected. "
               "Open **Settings** and choose Built-in (free, offline), Claude or another AI.")


class AppState:
    """Everything the handlers share."""

    def __init__(self, out_dir):
        self.out_dir = Path(out_dir).resolve()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe(16)    # secret, new on every start
        self.jobs = JobManager(self.out_dir / "_jobs.json")     # remembers unfinished jobs across restarts
        from ..report import ErrorLog
        self.errors = ErrorLog(self.out_dir / "_errors.log")      # feeds the Activity screen and the error report
        self.jobs.on_error = self.errors.add
        self.settings = Settings(self.out_dir / "_settings.json")
        self.local_ai = LocalAI()                 # the built-in offline model
        self.settings.local_ready = self.local_ai.installed
        self.pick_file = None                     # set by desktop.py when a native dialog exists
        self.prefs = Prefs(self.out_dir / "_prefs.json")   # your settings, kept on disk (see PREF_SHIM)
        self.frameless = False                    # desktop.py sets True when the window has no system title bar
        self.window_ctl = None                    # desktop.py sets a function(action) for minimise / maximise / close
        self.port = None                          # local door port
        self.lan_server = None                    # phone-door server (None = off)
        self.lan_port = None
        self.chat_lock = threading.Lock()         # one chat answer at a time
        self.chat_file = self.out_dir / "_chat.json"
        self.memory = Memory(self.out_dir / "_memory.json")
        self.feedback_file = self.out_dir / "_feedback.jsonl"
        self.ui_keys = []                         # the editor's current keyboard shortcuts (sent by the window)
        self.context = {}                         # what is on screen: view, video, marked range (sent with each chat)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _log_gap(state: AppState, text: str) -> str:
    """Remember a command Forge did not understand (so it can be taught), and say how to ask for it.

    WHY: this is the self-improving loop at its safest level: the app NEVER rewrites itself. It saves
         what it could not do in _gaps.jsonl; you can copy the list into a chat with Claude, which then
         adds the command in the next version (see PROJECT.md).
    """
    try:
        line = json.dumps({"time": time.strftime("%Y-%m-%d %H:%M"), "said": text[:300],
                           "screen": (state.context or {}).get("view", "")}, ensure_ascii=False)
        with open(state.out_dir / "_gaps.jsonl", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        return ""
    return ("\n\nI did not understand that command yet, so I saved it (Activity → copy report includes "
            "the list). Ask Claude to add it in the next version.")


def clean_context(raw) -> dict:
    """What the window says is on screen. Only plain, bounded values are kept."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"view": str(raw.get("view") or "")[:20]}
    video = clean_path(raw.get("video"))
    if video and Path(video).suffix.lower() in library.EXTENSIONS:
        out["video"] = video[:1000]
    start, end = _num(raw.get("start"), -1, -1), _num(raw.get("end"), -1, -1)
    if start >= 0 and end > start:
        out["start"], out["end"] = start, end
    return out


def clean_path(text) -> str:
    """Remove spaces and the quotes Windows adds when you use 'Copy as path'."""
    return str(text or "").strip().strip('"').strip("'").strip()


def _num(value, default, low=None, high=None):
    """Read a number from user input safely."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    if low is not None:
        number = max(low, number)
    if high is not None:
        number = min(high, number)
    return number


def _floats(value, n):
    """List/str of n numbers -> list of floats, or None."""
    if value in (None, "", []):
        return None
    if isinstance(value, str):
        value = value.split(",")
    try:
        numbers = [float(v) for v in value]
    except (TypeError, ValueError):
        return None
    return numbers if len(numbers) == n else None


def project_dir(state: AppState, name: str) -> Path:
    """Folder of a project; the name must be a plain folder name inside the output folder."""
    if not name or Path(name).name != name or name.startswith("."):
        raise ValueError("Bad project name.")
    folder = state.out_dir / name
    if not folder.is_dir():
        raise ValueError("Project not found.")
    return folder


def list_projects(state: AppState) -> list:
    """All finished projects, newest first."""
    found = []
    for folder in state.out_dir.iterdir():
        shorts = folder / "shorts.json"
        if folder.is_dir() and not folder.name.startswith("_") and shorts.exists():
            try:
                count = len(json.loads(shorts.read_text("utf-8")))
            except ValueError:
                count = 0
            found.append({"name": folder.name, "count": count, "modified": shorts.stat().st_mtime})
    return sorted(found, key=lambda p: p["modified"], reverse=True)


def read_project(state: AppState, name: str) -> dict:
    """The clips list + details of one project."""
    folder = project_dir(state, name)
    shorts_file, meta_file = folder / "shorts.json", folder / "project.json"
    return {"name": folder.name,
            "shorts": json.loads(shorts_file.read_text("utf-8")) if shorts_file.exists() else [],
            "meta": json.loads(meta_file.read_text("utf-8")) if meta_file.exists() else {},
            "strip": combine.read_strip(folder),
            "combined": combine.list_combined(folder),
            "deleted": len(_deleted_list(folder))}


def _busy(state: AppState) -> bool:
    """Is a task (making shorts, exporting ...) still running?"""
    return state.jobs.any_running()


def _deleted_list(folder: Path) -> list:
    """Clips in the project's recycle bin (they can be restored)."""
    try:
        data = json.loads((folder / "_deleted" / "list.json").read_text("utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _numbers(value) -> list:
    """The ticked shot numbers sent by the page (a list of 1-based whole numbers; bad items are dropped)."""
    if not isinstance(value, list):
        return []
    return sorted({int(n) for n in value if isinstance(n, (int, float)) and not isinstance(n, bool) and 1 <= n <= 9999})


def make_strip_job(state: AppState, payload: dict):
    """Build the function for 'make the combined video of this project (from the original video)'."""
    name = str(payload.get("project", ""))
    folder = project_dir(state, name)
    if not (folder / "shorts.json").exists():
        raise ValueError("Pick a project first.")
    out = reframe.clean_output(payload.get("output")) if payload.get("output") else {}
    aspect = str(payload.get("aspect") or out.get("aspect") or "9:16")
    numbers = _numbers(payload.get("numbers"))
    size = payload.get("size", out.get("size", 1080))
    resolution = 0 if size in ("native", 0, "0", "original") else _num(size, 1080, 0, 2160)

    def job(log):
        info = combine.make_strip(folder, aspect, int(resolution), str(payload.get("fit") or "crop"),
                                  str(payload.get("transition") or "none"),
                                  from_source=payload.get("keep_captions") is not True, log=log,
                                  numbers=numbers or None, name=str(payload.get("label") or ""))
        return {"project_name": name, "strip": info}
    return job


def load_chat(state: AppState) -> list:
    try:
        data = json.loads(state.chat_file.read_text("utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_chat(state: AppState, messages: list) -> None:
    try:
        state.chat_file.write_text(json.dumps(messages[-MAX_STORED_CHAT:], ensure_ascii=False),
                                   encoding="utf-8")
    except OSError:
        pass                                          # losing chat history is not fatal


def safe_upload_name(name: str) -> str:
    """Make an uploaded file name safe: no folders, no odd characters, a known video extension."""
    name = Path(urllib.parse.unquote(name or "")).name
    stem, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext not in VIDEO_EXTENSIONS:
        raise ValueError("That does not look like a video file (mp4, mov, mkv, webm, avi...).")
    stem = re.sub(r"[^\w.\- ()]", "_", stem).strip(" .") or "video"
    return stem[:80] + ext


# ---------------------------------------------------------------------------
# Jobs (what the buttons start)
# ---------------------------------------------------------------------------
def _register_original(state: AppState, result: dict) -> None:
    """After shots are made: the uploaded video gets its own editor sequence (project 1 -> sequence 1 ...)."""
    try:
        from .. import sequences
        folder = Path(result["project"])
        meta = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        sequences.register_original(state.out_dir, folder.name, meta["video"], float(meta.get("duration", 0)))
    except (OSError, ValueError, KeyError):
        pass                                          # the shots are made; a missing tab is not worth failing for


def _project_name(state: AppState, result: dict) -> str:
    """Folder name of the project, relative to the output folder."""
    return Path(result["project"]).resolve().relative_to(state.out_dir).parts[0]


def _check_source(source: str, only_inside: Path = None) -> str:
    """Make sure the video exists (or looks like a link).

    only_inside: when set (phone door), a file path must be inside that folder.
    """
    source = clean_path(source)
    if not source:
        raise ValueError("Choose a video first.")
    if ingest.is_url(source):
        return source
    path = Path(source)
    if not path.is_file():
        raise ValueError(f"File not found: {source}")
    if only_inside is not None:
        try:
            path.resolve().relative_to(only_inside)
        except ValueError:
            raise ValueError("From a phone you can only use videos you uploaded or links.")
    return source


def make_start_job(state: AppState, payload: dict, only_inside: Path = None):
    """Build the function for a 'make shorts' job."""
    source = _check_source(payload.get("source"), only_inside)
    library.remember(state.out_dir, source)           # so it can be found again, even if this fails
    mode = payload.get("mode", "talk")
    o = payload.get("options") or {}
    count = int(_num(o.get("count"), 5, 1, 20))
    out_root = str(state.out_dir)
    output = o.get("output") or None            # aspect / size / fit / quality / fps (see reframe.clean_output)

    if mode == "game":
        facecam = _floats(o.get("facecam"), 4)
        layout = o.get("layout") or "center"
        if layout not in ("center", "blur", "stack"):
            raise ValueError("Unknown layout.")
        overrides = {"roi": _floats(o.get("roi"), 4)} if _floats(o.get("roi"), 4) else None

        def job(log):
            from .. import pipeline
            res = pipeline.run_game(
                source, game="valorant", out_root=out_root, count=count,
                min_kills=int(_num(o.get("min_kills"), 1, 1, 5)), layout=layout,
                facecam=facecam, with_popups=bool(o.get("popups", True)),
                hook_title=bool(o.get("hook_title", True)),
                speech_captions=bool(o.get("speech", False)), overrides=overrides,
                fallback=bool(o.get("fallback", True)), output=output, log=log)
            _register_original(state, res)
            return {"project_name": _project_name(state, res), "count": len(res["shorts"]),
                    "note": res.get("note", "")}
        return job

    reframe_mode = o.get("reframe") or "auto"
    if reframe_mode not in ("auto", "face", "center", "blur", "black", "color"):
        raise ValueError("Unknown framing.")

    def job(log):
        from .. import pipeline
        res = pipeline.run(source, out_root=out_root, count=count, reframe_mode=reframe_mode,
                           with_captions=bool(o.get("captions", True)),
                           hook_title=bool(o.get("hook_title", True)), output=output, log=log)
        _register_original(state, res)
        return {"project_name": _project_name(state, res), "count": len(res["shorts"])}
    return job


def make_calibrate_job(state: AppState, payload: dict, only_inside: Path = None):
    """Build the function for a 'check kill detection' job."""
    source = _check_source(payload.get("source"), only_inside)
    time_s = _num(payload.get("time"), 0, 0)
    roi = _floats(payload.get("roi"), 4)
    out = state.out_dir / "_calibrate"

    def job(log):
        from ..calibrate import calibrate
        res = calibrate(source, time_s, "valorant", None, roi, str(out), log=log)
        return {"rows": res["rows"],
                "images": ["_calibrate/full_frame.png", "_calibrate/roi.png", "_calibrate/mask.png"]}
    return job


def make_teach_job(state: AppState, payload: dict, only_inside: Path = None):
    """Build the function for 'learn from my marked kills'."""
    source = _check_source(payload.get("source"), only_inside)
    library.remember(state.out_dir, source)
    marks = [_num(m, 0, 0) for m in (payload.get("marks") or [])][:20]
    if not marks:
        raise ValueError("Mark at least one moment where you got a kill.")

    def job(log):
        from .. import teach
        return {"teach": teach.learn(state.out_dir, source, marks, log=log)}
    return job


def make_rerender_job(state: AppState, payload: dict):
    """Build the function for 'export this clip again'."""
    name = str(payload.get("project", ""))
    if Path(name).name != name or not (state.out_dir / name / "project.json").exists():
        raise ValueError("This project cannot be edited (it was made by an older version).")
    index = int(_num(payload.get("index"), 0, 0))
    start, end = _num(payload.get("start"), 0, 0), _num(payload.get("end"), 0, 0)
    title = payload.get("title")
    frame = payload.get("frame") or None       # hand zoom / pan / fit for this clip
    text_layer = payload.get("text_layer")     # which kill pop-ups / title to keep on the picture

    def job(log):
        from .. import pipeline
        pipeline.rerender(state.out_dir / name, index, start, end, title, frame=frame, log=log,
                          text_layer=text_layer if isinstance(text_layer, dict) else None)
        return {"project_name": name}
    return job


def make_reexport_all_job(state: AppState, payload: dict):
    """Build the function for 'make every clip of this project again in a new size/quality'."""
    name = str(payload.get("project", ""))
    if Path(name).name != name or not (state.out_dir / name / "project.json").exists():
        raise ValueError("This project cannot be edited (it was made by an older version).")
    output = payload.get("output") or None

    def job(log):
        from .. import pipeline
        pipeline.rerender_all(state.out_dir / name, output=output, log=log)
        return {"project_name": name}
    return job


def make_combine_job(state: AppState, payload: dict):
    """Build the function for 'join all shorts into one editable video'."""
    name = str(payload.get("project", ""))
    if Path(name).name != name or not (state.out_dir / name / "shorts.json").exists():
        raise ValueError("Pick a project first.")

    def job(log):
        from .. import combine
        res = combine.combine(state.out_dir / name, state.out_dir, order=str(payload.get("order", "made")),
                              transition=str(payload.get("transition", "none")), log=log)
        return {"project_name": res.get("project_name", "Edits"), "file": res.get("file", ""),
                "count": res["clips"]}
    return job


def make_add_clip_job(state: AppState, payload: dict):
    """Build the function for 'make a new clip from this time range'."""
    name = str(payload.get("project", ""))
    if Path(name).name != name or not (state.out_dir / name / "project.json").exists():
        raise ValueError("This project cannot be edited (it was made by an older version).")
    start, end = _num(payload.get("start"), 0, 0), _num(payload.get("end"), 0, 0)
    title = payload.get("title")

    def job(log):
        from .. import pipeline
        pipeline.add_clip(state.out_dir / name, start, end, title, log=log)
        return {"project_name": name}
    return job


# File types the window may read from the output folder.
SERVED_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".png", ".jpg", ".srt", ".vtt",
                ".ass", ".txt", ".md"}


PREF_SHIM = """<script>
/* WHY: the app starts on a new port every launch, and a browser keeps its storage per port, so
   every setting (menu bar, panels, look) was forgotten. This shim keeps the same localStorage
   calls working, but saves 'sf*' keys in a file on your computer (via /api/prefs) and puts them
   back at the next start. HOW TO IMPROVE: save per-profile files, or sync them to the cloud. */
(() => {
  const seed = %PREFS%, data = Object.assign({}, seed);
  let timer = 0, tok = new URLSearchParams(location.search).get('t') || '';
  const push = () => { clearTimeout(timer); timer = setTimeout(() => { try { fetch('/api/prefs', { method: 'POST', headers: { 'X-Token': tok, 'Content-Type': 'application/json' }, body: JSON.stringify({ set: data }) }); } catch (e) {} }, 400); };
  const shim = {
    getItem: k => Object.prototype.hasOwnProperty.call(data, k) ? data[k] : null,
    setItem: (k, v) => { data[k] = String(v); push(); },
    removeItem: k => { delete data[k]; push(); },
    clear: () => { Object.keys(data).forEach(k => delete data[k]); push(); },
    key: i => Object.keys(data)[i] || null,
    get length() { return Object.keys(data).length; }
  };
  try { Object.defineProperty(window, 'localStorage', { value: shim, configurable: true }); } catch (e) { /* keep the browser's own */ }
  window.__FRAMELESS__ = %FRAMELESS%;
  if (window.__FRAMELESS__) document.documentElement.dataset.frameless = '1';
})();
</script>
"""


def build_page(state=None) -> bytes:
    """index.html with the other screens' scripts (static/*.js) placed inside it.

    WHY: one single page needs one token check, and each screen's code stays in its own file.
    """
    page = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    scripts = "".join(f"<script>\n{p.read_text(encoding='utf-8')}\n</script>\n"
                      for p in sorted(STATIC_DIR.glob("*.js")))
    page = page.replace("<!--EXTRA-SCRIPTS-->", scripts)
    prefs = state.prefs.all() if state is not None else {}
    shim = (PREF_SHIM.replace("%PREFS%", json.dumps(prefs).replace("</", "<\\/"))
            .replace("%FRAMELESS%", "true" if state is not None and state.frameless else "false"))
    return page.replace("<head>", "<head>\n" + shim, 1).encode("utf-8")


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------
def make_server(state: AppState, port: int = 0, lan: bool = False) -> ThreadingHTTPServer:
    """Create a server. lan=False: this computer only. lan=True: the phone door (Wi-Fi)."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):          # keep the console quiet
            pass

        # ----- helpers -----------------------------------------------------
        def _query(self):
            return urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)

        def _authorized(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            if lan:
                if not lan_tools.is_private_host(host):
                    return False                # the phone door only answers private addresses
            elif host not in ("127.0.0.1", "localhost"):
                return False                    # blocks "DNS rebinding" tricks
            given = self.headers.get("X-Token") or (self._query().get("t") or [""])[0]
            return secrets.compare_digest(given, state.token)

        def _send(self, status: int, body: bytes, ctype: str, extra=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, status: int = 200):
            self._send(status, json.dumps(data).encode("utf-8"), "application/json")

        def _fail(self, status: int, message: str):
            self._json({"error": message}, status)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > 2_000_000:
                raise ValueError("Request too large.")
            return json.loads(self.rfile.read(length).decode("utf-8") or "{}")

        def _local_only(self) -> bool:
            """Refuse (and say so) when a phone tries a PC-only action."""
            if lan:
                self._fail(403, "This can only be done on the computer itself.")
                return False
            return True

        # ----- GET -----------------------------------------------------------
        def do_GET(self):
            try:
                self._route_get()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass                            # the window closed the connection; fine
            except ValueError as exc:
                self._fail(400, str(exc))
            except Exception as exc:
                state.errors.add(f"GET {self.path.split('?')[0]}", str(exc), traceback.format_exc())
                self._fail(500, str(exc))

        def _route_get(self):
            route = urllib.parse.urlparse(self.path).path
            if not self._authorized():
                return self._fail(403, "Not allowed.")
            q = self._query()

            if route == "/":
                page = build_page(state)
                return self._send(200, page, "text/html; charset=utf-8")
            if route == "/api/info":
                return self._json({"version": __version__, "out_dir": str(state.out_dir),
                                   "can_browse": state.pick_file is not None and not lan,
                                   "remote": lan,
                                   "ffmpeg": shutil.which("ffmpeg") is not None,
                                   "model_bundled": paths.has_bundled_model("small"),
                                   "assistant_ready": state.settings.configured(),
                                   "assistant_name": state.settings.data.get("name", "Forge")})
            if route == "/api/shortcuts":
                return self._json({"keys": state.ui_keys, "overrides": state.settings.data.get("shortcuts", {})})
            if route == "/api/activity":
                from .. import report
                return self._json(report.activity(state))
            if route == "/api/report":
                from .. import report
                return self._json({"text": report.build(state)})
            if route == "/api/cache":
                from .. import cache
                return self._json(cache.summary(state.out_dir))
            if route == "/api/jobs":                       # every job: percent, time left, state (Activity + header chip)
                return self._json(state.jobs.listing())
            if route == "/api/job":
                try:
                    return self._json(state.jobs.snapshot((q.get("id") or [""])[0],
                                                          int((q.get("since") or ["0"])[0])))
                except KeyError as exc:
                    return self._fail(404, str(exc))
            if route == "/api/projects":
                return self._json(list_projects(state))
            if route == "/api/project":
                return self._json(read_project(state, (q.get("name") or [""])[0]))
            if route == "/api/videos":
                from .assistant import ToolBox
                box = ToolBox(state, remote=lan)
                return self._json(box.t_find_videos((q.get("q") or [""])[0]))
            if route == "/api/media_used":               # Media tab: only videos of your sequences that still exist
                return self._json({"videos": sequences.used_media(state.out_dir)})
            if route == "/api/thumb":                    # small picture of a video (made once, kept in _thumbs)
                return self._thumb((q.get("path") or [""])[0])
            if route == "/api/legal":                    # v0.24: the policy pages shown in the small pop-up in Settings
                return self._legal((q.get("doc") or [""])[0])
            if route == "/api/cutout":                   # v0.24: a see-through copy of a picture, so the preview can show it
                return self._cutout((q.get("path") or [""])[0])
            if route == "/api/video":
                return self._serve_video((q.get("path") or [""])[0])
            if route == "/api/app_icon":                 # the built-in or your own app picture
                from . import appicon
                return self._stream(appicon.current_png(state.out_dir))
            if route == "/api/teach":
                from .. import teach
                return self._json(teach.describe(state.out_dir))
            if route == "/api/find":
                return self._json(findapi.status(state, state.out_dir if lan else None))
            if route == "/api/editor":
                return self._json({"filters": list(editor.FILTERS), "effects": list(editor.EFFECTS),
                                   "animations": list(editor.TEXT_ANIMATIONS),
                                   "stickers": list(editor.layers.STICKERS),
                                   # your own sticker pictures: drop PNG / WebP files in <output folder>/stickers
                                   "my_stickers": sorted(str(f) for f in (state.out_dir / "stickers").glob("*")
                                                         if f.suffix.lower() in editor.layers.IMAGE_TYPES)[:300]
                                   if (state.out_dir / "stickers").is_dir() else [],
                                   "pack_items": packs.library_items(state.out_dir),
                                   "transitions": list(editor.TRANSITIONS),
                                   "aspects": list(editor.SIZES), "draft": edits.load_draft(state.out_dir),
                                   "curves": {n: editor.extras.curve_factor(n) for n in editor.extras.CURVES},
                                   "masks": list(editor.extras.MASKS), "blends": list(editor.extras.BLENDS),
                                   "backgrounds": list(editor.matting.BACKGROUNDS[:-1]),
                                   "cutout": editor.matting.available(), "voices": tts.voices()})
            if route == "/api/strip":
                path = _check_source((q.get("path") or [""])[0], state.out_dir if lan else None)
                # Real files of a known type only: never let ffmpeg open a web address here.
                if ingest.is_url(path) or Path(path).suffix.lower() not in \
                        set(library.EXTENSIONS) | editor.AUDIO_TYPES:
                    raise ValueError("That is not a video or sound file.")
                return self._json(strips.strip(state.out_dir, Path(path),
                                               (q.get("kind") or ["film"])[0]))
            if route == "/api/probe":
                path = _check_source((q.get("path") or [""])[0], state.out_dir if lan else None)
                if Path(path).suffix.lower() not in library.EXTENSIONS:
                    raise ValueError("That is not a video file.")
                library.remember(state.out_dir, path)
                return self._json({**ingest.probe(Path(path)), "path": path})
            if route == "/api/report":
                if not self._local_only():
                    return
                return self._json({"text": report.build(state)})
            if route == "/api/prefs":
                if not self._local_only():
                    return
                return self._json({"prefs": state.prefs.all()})
            if route == "/api/chat":
                return self._json({"messages": load_chat(state)})
            if route == "/api/settings":
                if not self._local_only():
                    return
                return self._json(state.settings.public())
            if route == "/api/memory":
                return self._json({"notes": state.memory.texts()})
            if route == "/api/lan":
                if not self._local_only():
                    return
                return self._json(lan_status(state))
            if route == "/api/localai":
                if not self._local_only():
                    return
                return self._json(state.local_ai.status())
            if route.startswith("/files/"):
                return self._serve_file(urllib.parse.unquote(route[len("/files/"):]))
            return self._fail(404, "Not found.")

        def _post_texts(self, payload):
            from . import posttext
            from .assistant import AssistantError, ToolBox, complete
            box = ToolBox(state)
            folder = box._project(payload.get("project"))       # ValueError for a bad name
            if box._busy():
                raise ValueError("Another task is still running. Try again when it finishes.")
            if not state.chat_lock.acquire(blocking=False):
                raise ValueError("The AI is busy answering. Try again in a moment.")
            try:
                result = posttext.write_post_texts(
                    folder, lambda s, p: complete(state.settings, state.local_ai, s, p))
            except AssistantError as exc:
                raise ValueError(str(exc))
            finally:
                state.chat_lock.release()
            return self._json({"written": len(result["written"]), "failed": result["failed"]})

        def _serve_file(self, relative: str):
            target = (state.out_dir / relative).resolve()
            try:
                target.relative_to(state.out_dir)       # must stay inside the output folder
            except ValueError:
                return self._fail(403, "Not allowed.")
            # Only media and result texts. Never .json: the settings file holds your API key, and
            # a list of "forbidden names" can be tricked ("./_settings.json", other letter case).
            if target.suffix.lower() not in SERVED_TYPES:
                return self._fail(403, "Not allowed.")
            return self._stream(target)

        def _thumb(self, path: str):
            """A small JPEG from the first second of a video; cached so the Media tab stays fast."""
            import hashlib
            import subprocess
            target = Path(clean_path(path))
            if target.suffix.lower() not in (library.EXTENSIONS | editor.layers.IMAGE_TYPES) or not target.is_file():
                return self._fail(404, "Video not found.")
            if lan:
                try:
                    target.resolve().relative_to(state.out_dir)
                except ValueError:
                    return self._fail(403, "Not allowed.")
            folder = state.out_dir / "_thumbs"
            folder.mkdir(exist_ok=True)
            key = hashlib.sha1(f"{target}|{target.stat().st_mtime_ns}".encode()).hexdigest()[:20]
            out = folder / (key + ".jpg")
            if not out.is_file():
                ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
                try:
                    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", "1", "-i", str(target), "-frames:v", "1",
                                    "-vf", "scale=160:-2", str(out)], capture_output=True, timeout=30, check=False)
                    if not out.is_file():             # very short video: take the first frame
                        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(target), "-frames:v", "1",
                                        "-vf", "scale=160:-2", str(out)], capture_output=True, timeout=30, check=False)
                except (OSError, subprocess.SubprocessError):
                    pass
            if not out.is_file():
                return self._fail(404, "No picture.")
            return self._stream(out)

        def _legal(self, doc: str):
            """The <main> part of one policy page (privacy, terms, cookies, refund, accessibility).

            WHY: the pages live in static/legal so the app can show them offline, in a small window.
            HOW: only these five fixed names are allowed, so nobody can read other files through this route.
            """
            import re
            if doc not in ("privacy", "terms", "cookies", "refund", "accessibility"):
                return self._fail(404, "Page not found.")
            html = (STATIC_DIR / "legal" / (doc + ".html")).read_text(encoding="utf-8")
            m = re.search(r"<main[^>]*>(.*?)</main>", html, re.S | re.I)
            body = (m.group(1) if m else html).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _cutout(self, path: str):
            """A PNG of the picture with its background removed (made once, kept in _cutouts).

            WHY: Remove background used to show only in the exported video. The preview needs a real picture.
            HOW: the same matting code the export uses (person model first, main-object model as the fallback).
            HOW TO IMPROVE: run it in a job so a huge picture does not hold this request.
            """
            import hashlib
            target = Path(clean_path(path))
            if target.suffix.lower() not in editor.layers.IMAGE_TYPES or not target.is_file():
                return self._fail(404, "Picture not found.")
            if lan:
                try:
                    target.resolve().relative_to(state.out_dir)
                except ValueError:
                    return self._fail(403, "Not allowed.")
            folder = state.out_dir / "_cutouts"
            folder.mkdir(exist_ok=True)
            key = hashlib.sha1(f"{target}|{target.stat().st_mtime_ns}".encode()).hexdigest()[:20]
            out = folder / (key + ".png")
            if not out.is_file():
                try:
                    import cv2
                    import numpy as np
                    from .. import matting
                    bgr = cv2.imdecode(np.fromfile(str(target), np.uint8), cv2.IMREAD_UNCHANGED)
                    if bgr is None:
                        return self._fail(404, "Picture could not be read.")
                    if bgr.ndim == 2:
                        bgr = cv2.cvtColor(bgr, cv2.COLOR_GRAY2BGR)
                    bgr = bgr[:, :, :3]
                    h, w = bgr.shape[:2]
                    if max(h, w) > 1600:                    # keep it quick
                        k = 1600 / max(h, w)
                        bgr = cv2.resize(bgr, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
                    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                    alpha = matting.matte(rgb) if matting.available() else None
                    if alpha is None or float(alpha.mean()) < 0.02:       # no person found: use the main object
                        alpha = matting.subject_matte(rgb)
                    rgba = np.dstack([bgr, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)])
                    ok, buf = cv2.imencode(".png", rgba)
                    if not ok:
                        return self._fail(500, "Could not make the cut-out.")
                    buf.tofile(str(out))
                except Exception as exc:                             # never crash the server for a picture
                    return self._fail(500, "Could not remove the background: " + str(exc)[:120])
            return self._stream(out)

        def _serve_video(self, path: str):
            """Play one of your videos inside the window (for Teach and the editor)."""
            target = Path(clean_path(path))
            # The editor also previews the pictures and sounds you add to the timeline.
            playable = library.EXTENSIONS | editor.AUDIO_TYPES | editor.layers.IMAGE_TYPES
            if target.suffix.lower() not in playable or not target.is_file():
                return self._fail(404, "Video not found.")
            if lan:                                    # phone: only files inside the app folder
                try:
                    target.resolve().relative_to(state.out_dir)
                except ValueError:
                    return self._fail(403, "Not allowed.")
            return self._stream(target)

        def _stream(self, target: Path):
            """Send a file, or the part of it the video player asked for."""
            if not target.is_file():
                return self._fail(404, "File not found.")
            size = target.stat().st_size
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            start, end, status = 0, size - 1, 200
            header = self.headers.get("Range")
            if header and header.startswith("bytes="):
                first, _, last = header[6:].partition("-")
                try:
                    if first == "":                      # "last N bytes"
                        start = max(0, size - int(last))
                    else:
                        start = int(first)
                        end = min(int(last), size - 1) if last else size - 1
                except ValueError:
                    return self._fail(416, "Bad range.")
                if start > end or start >= size:
                    return self._fail(416, "Bad range.")
                status = 206
            length = end - start + 1
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with open(target, "rb") as handle:
                handle.seek(start)
                left = length
                while left > 0:
                    chunk = handle.read(min(CHUNK, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)

        # ----- POST ----------------------------------------------------------
        def do_POST(self):
            try:
                self._route_post()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except (ValueError, RuntimeError) as exc:
                self.close_connection = True            # an unread body must not confuse the next request
                self._fail(400, str(exc))
            except Exception as exc:
                state.errors.add(f"POST {self.path.split('?')[0]}", str(exc), traceback.format_exc())
                self.close_connection = True
                self._fail(500, str(exc))

        def _route_post(self):
            route = urllib.parse.urlparse(self.path).path
            if not self._authorized():
                return self._fail(403, "Not allowed.")
            if route == "/api/upload":
                return self._upload()
            if route == "/api/voice":
                return self._voice()
            if route == "/api/voiceover":
                return self._voiceover()
            payload = self._body()
            inside = (state.out_dir) if lan else None   # phone: only files inside the app folder
            # remembered with the job, so an interrupted job can be started again with "Resume"
            state.jobs.request.value = {"path": route, "body": payload} if route != "/api/chat" else None

            if route in ("/api/icon_set", "/api/icon_reset", "/api/icon_shortcut"):
                from . import appicon                    # change the app picture (this computer only)
                if not self._local_only():
                    return
                if route == "/api/icon_set":
                    import base64
                    raw = str(payload.get("data", "")).split(",", 1)[-1]
                    return self._json(appicon.save_custom(state.out_dir, base64.b64decode(raw or "")))
                if route == "/api/icon_reset":
                    return self._json(appicon.reset(state.out_dir))
                return self._json(appicon.make_shortcut(state.out_dir))
            if route == "/api/pick":
                if not self._local_only():
                    return
                if state.pick_file is None:
                    return self._json({"path": None, "unsupported": True})
                try:
                    chosen = state.pick_file(payload.get("kind", "video"))
                    library.remember(state.out_dir, chosen)
                    return self._json({"path": chosen})
                except Exception:
                    return self._json({"path": None, "unsupported": True})
            if route == "/api/start":
                job = state.jobs.start("make", make_start_job(state, payload, inside))
                return self._json({"job": job.id})
            if route == "/api/calibrate":
                job = state.jobs.start("calibrate", make_calibrate_job(state, payload, inside))
                return self._json({"job": job.id})
            if route == "/api/teach_refs":               # v0.24: kill pictures as references (advisory only)
                action = payload.get("action")
                try:
                    if action == "add":
                        source = Path(clean_path(str(payload.get("source") or "")))
                        if inside:                       # a phone may only use pictures inside the app folder
                            try:
                                source.resolve().relative_to(inside)
                            except ValueError:
                                return self._fail(403, "Not allowed.")
                        teach_refs.add_reference(state.out_dir, source, payload.get("label") or "kill")
                    elif action == "remove":
                        teach_refs.remove_reference(state.out_dir, payload.get("file") or "")
                    elif action == "scan":
                        video = _check_source(payload.get("source"), inside)
                        return self._json({"frames": teach_refs.scan_video(state.out_dir, video, _num(payload.get("start"), 0, 0),
                                                                           _num(payload.get("end"), 0, 0), _num(payload.get("step"), 0.5, 0.1)),
                                           "refs": teach_refs.list_references(state.out_dir)})
                    elif action != "list":
                        return self._fail(400, "Unknown action.")
                except ValueError as exc:
                    return self._fail(400, str(exc))
                return self._json({"refs": teach_refs.list_references(state.out_dir)})
            if route == "/api/packs":                    # v0.24: effect packs from open-source GitHub repos
                action = payload.get("action")
                try:
                    if action == "scan":
                        return self._json({"pack": packs.add_pack(state.out_dir, payload.get("url"))})
                    if action == "local":                # v0.25: your own file or zip from this computer
                        return self._json({"pack": packs.add_local(state.out_dir, payload.get("path"), look=looker(state.settings, state.local_ai))})
                    if action == "detail":
                        return self._json({"pack": packs.detail(state.out_dir, payload.get("id", ""))})
                    if action == "send":
                        return self._json({"pack": packs.send(state.out_dir, payload.get("id", ""), bool(payload.get("on", True)))})
                    if action == "remove":
                        packs.remove(state.out_dir, payload.get("id", ""))
                    elif action != "list":
                        return self._fail(400, "Unknown action.")
                except ValueError as exc:
                    return self._fail(400, str(exc))
                except OSError as exc:
                    return self._fail(502, "Could not download the repo: " + str(exc)[:120])
                return self._json({"packs": packs.list_packs(state.out_dir)})
            if route == "/api/teach":
                from .. import teach
                action = payload.get("action")
                if action == "reset":
                    teach.reset(state.out_dir)
                elif action == "area":
                    teach.save_area(state.out_dir, payload.get("box"))
                elif action == "name":
                    source = _check_source(payload.get("source"), inside)
                    library.remember(state.out_dir, source)
                    teach.save_name(state.out_dir, source, _num(payload.get("time"), 0, 0),
                                    payload.get("box"))
                elif action == "learn":
                    job = state.jobs.start("teach", make_teach_job(state, payload, inside))
                    return self._json({"job": job.id})
                else:
                    raise ValueError("Unknown action.")
                return self._json(teach.describe(state.out_dir))
            if route == "/api/editor":
                return self._editor(payload)
            if route == "/api/find":
                return self._json(findapi.action(state, payload, _check_source, inside))
            if route == "/api/rerender":
                job = state.jobs.start("rerender", make_rerender_job(state, payload))
                return self._json({"job": job.id})
            if route == "/api/shortcuts":                # the editor tells us its keys; keys can be changed or reset
                if isinstance(payload.get("keys"), list):
                    state.ui_keys = [{"key": str(k.get("key", ""))[:30], "label": str(k.get("label", ""))[:80]}
                                     for k in payload["keys"][:200] if isinstance(k, dict)]
                if isinstance(payload.get("set"), dict):
                    state.settings.update({"shortcuts": {str(payload["set"]["label"])[:80]: str(payload["set"]["key"])[:30]}})
                if payload.get("reset"):
                    state.settings.data["shortcuts"] = {}
                    state.settings.update({})
                return self._json({"overrides": state.settings.data.get("shortcuts", {})})
            if route == "/api/clienterror":              # an error inside the page (JavaScript)
                state.errors.add("window: " + str(payload.get("where", ""))[:100], str(payload.get("message", "")),
                                 str(payload.get("stack", "")))
                return self._json({"ok": True})
            if route == "/api/clear_errors":
                state.errors.clear()
                return self._json({"ok": True})
            if route == "/api/reexport_all":
                job = state.jobs.start("reexport", make_reexport_all_job(state, payload))
                return self._json({"job": job.id})
            if route == "/api/combine":
                job = state.jobs.start("combine", make_combine_job(state, payload))
                return self._json({"job": job.id})
            if route == "/api/strip_build":              # the combined video shown below the shorts
                job = state.jobs.start("strip", make_strip_job(state, payload))
                return self._json({"job": job.id})
            if route == "/api/save_strip":
                if not self._local_only():
                    return
                from .. import savepc
                folder = project_dir(state, str(payload.get("project", "")))
                done = savepc.save_file(folder / "_strip" / "strip.mp4", f"{folder.name} all shots.mp4")
                try:
                    _open_in_explorer(Path(done["folder"]))
                except Exception:
                    pass
                return self._json(done)
            if route == "/api/seq":                      # several small timelines in the editor
                act, out = str(payload.get("do", "list")), state.out_dir
                if act == "export_all":
                    return self._json({"job": state.jobs.start("export", lambda log: sequences.export_all(out, log)).id})
                run = {"list": lambda: sequences.listing(out),
                       "new": lambda: sequences.new(out, payload.get("name", "")),
                       "switch": lambda: sequences.switch(out, str(payload.get("id", ""))),
                       "rename": lambda: sequences.rename(out, str(payload.get("id", "")), str(payload.get("name", ""))),
                       "tl_new": lambda: sequences.timeline_new(out, payload.get("name", ""), bool(payload.get("copy"))),
                       "tl_switch": lambda: sequences.timeline_switch(out, payload.get("id", "")),
                       "tl_rename": lambda: sequences.timeline_rename(out, payload.get("id", ""), str(payload.get("name", ""))),
                       "tl_delete": lambda: sequences.timeline_delete(out, payload.get("id", "")),
                       "delete": lambda: sequences.delete(out, str(payload.get("id", ""))),
                       "copy": lambda: sequences.copy_range(out, _num(payload.get("start"), 0, 0), _num(payload.get("end"), 0, 0)),
                       "cut": lambda: sequences.copy_range(out, _num(payload.get("start"), 0, 0), _num(payload.get("end"), 0, 0), cut=True),
                       "paste": lambda: sequences.paste_here(out, payload.get("at")),
                       "tl_move": lambda: sequences.move_to_timeline(out, payload.get("to", ""), _num(payload.get("start"), 0, 0),
                                                                      _num(payload.get("end"), 0, 0), payload.get("at"), bool(payload.get("cut")))}.get(act)
                if not run:
                    raise ValueError("Unknown sequence action.")
                return self._json(run())
            if route == "/api/strip_editor":             # send that combined video to the editor
                combine.strip_to_editor(project_dir(state, str(payload.get("project", ""))), state.out_dir,
                                        str(payload.get("id") or ""))
                return self._json(sequences.listing(state.out_dir))
            if route == "/api/spell":                    # right-click spelling help in the Text tab
                from . import fuzzy
                text = str(payload.get("text", ""))[:2000]
                word = str(payload.get("word", ""))[:60]
                if word:
                    return self._json({"word": word, "suggestions": fuzzy.suggest(word), "available": fuzzy.available()})
                found = fuzzy.check(text)
                return self._json({"available": fuzzy.available(), "misspelled": found})
            if route == "/api/shots_editor":             # the TICKED shots, one after another, as a new sequence
                folder = project_dir(state, str(payload.get("project", "")))
                nums = _numbers(payload.get("numbers"))
                if not nums:
                    raise ValueError("Tick at least one shot first.")
                timeline = combine.build_source_timeline(folder, str(payload.get("aspect") or "9:16"), 1080, "crop",
                                                         "none", nums)
                sequences.add_sequence(state.out_dir, f"Shots {combine._range_text(nums)} - "
                                       + folder.name.replace("_", " "), timeline)
                return self._json(sequences.listing(state.out_dir))
            if route == "/api/combined_delete":
                combine.delete_combined(project_dir(state, str(payload.get("project", ""))), str(payload.get("id", "")))
                return self._json(read_project(state, project_dir(state, str(payload.get("project", ""))).name))
            if route == "/api/save_combined":
                if not self._local_only():
                    return
                from .. import savepc
                folder = project_dir(state, str(payload.get("project", "")))
                cid = str(payload.get("id", ""))
                src = combine._combined_folder(folder, cid) / "strip.mp4"
                done = savepc.save_file(src, f"{folder.name} shots.mp4")
                try:
                    _open_in_explorer(Path(done["folder"]))
                except Exception:
                    pass
                return self._json(done)
            if route == "/api/cache_clear":              # temporary files only; never clips, exports or originals
                from .. import cache
                if _busy(state):
                    raise ValueError("A task is still running. Clear the cache when it has finished.")
                project = str(payload.get("project", ""))
                if project and Path(project).name != project:
                    raise ValueError("Bad project name.")
                return self._json(cache.clear(state.out_dir, project))
            if route == "/api/open_saved":                # "Open folder" after an export (only the save folder or the output folder)
                if not self._local_only():
                    return
                from .. import savepc
                target = Path(str(payload.get("path", ""))).resolve()
                target = target if target.is_dir() else target.parent
                allowed = [savepc.save_folder("").resolve(), state.out_dir]
                if not any(target == a or a in target.parents for a in allowed):
                    raise ValueError("That folder is not one of the app's save folders.")
                _open_in_explorer(target)
                return self._json({"ok": True})
            if route in ("/api/job_cancel", "/api/job_pause", "/api/job_resume", "/api/job_dismiss"):
                job_id = str(payload.get("id", ""))
                try:
                    if route == "/api/job_cancel":
                        return self._json(state.jobs.cancel(job_id))
                    if route == "/api/job_pause":
                        return self._json(state.jobs.pause(job_id, True))
                    if route == "/api/job_resume":
                        return self._json(state.jobs.pause(job_id, False))
                    state.jobs.forget_old(job_id)
                    return self._json({"ok": True})
                except KeyError as exc:
                    return self._fail(404, str(exc))
            if route == "/api/clip_editor":              # one shot -> a NEW editor sequence, cut from the original
                done = combine.shot_to_sequence(project_dir(state, str(payload.get("project", ""))),
                                                state.out_dir, int(_num(payload.get("number"), 0, 0)))
                return self._json(done)
            if route == "/api/clip_delete":              # delete some / all shots (they can be restored)
                if _busy(state):
                    raise ValueError("Another task is still running. Try again when it finishes.")
                folder = project_dir(state, str(payload.get("project", "")))
                count = edits.delete_clips(folder, payload.get("numbers"), all_clips=bool(payload.get("all")))
                return self._json({"deleted": count, **read_project(state, folder.name)})
            if route == "/api/clip_restore":
                folder = project_dir(state, str(payload.get("project", "")))
                entry = edits.restore_clip(folder)
                return self._json({"restored": entry.get("title"), **read_project(state, folder.name)})
            if route == "/api/project_delete":           # delete a whole project (clips only; the original video stays)
                if _busy(state):
                    raise ValueError("Another task is still running. Try again when it finishes.")
                edits.delete_project(state.out_dir, str(payload.get("project", "")))
                return self._json({"deleted": True})
            if route == "/api/save":
                if not self._local_only():
                    return
                from .. import savepc
                done = savepc.save_clips(project_dir(state, str(payload.get("project", ""))),
                                         payload.get("numbers") or None)
                try:
                    _open_in_explorer(Path(done["folder"]))
                except Exception:
                    pass                                   # saving worked even if Explorer did not open
                return self._json(done)
            if route == "/api/add_clip":
                job = state.jobs.start("add_clip", make_add_clip_job(state, payload))
                return self._json({"job": job.id})
            if route == "/api/open_folder":
                if not self._local_only():
                    return
                _open_in_explorer(project_dir(state, str(payload.get("project", ""))))
                return self._json({"ok": True})
            if route == "/api/chat":
                return self._chat(payload)
            if route == "/api/posttext":
                return self._post_texts(payload)
            if route == "/api/clip_title":               # save a typed title at once so the card, list and file agree
                folder = project_dir(state, str(payload.get("project", "")))
                from .. import titlegen
                titlegen.set_title(folder, int(payload.get("number", 0)), str(payload.get("title", "")))
                return self._json(read_project(state, folder.name))
            if route == "/api/title_regen":              # new numbered titles + descriptions + tags (offline; web words if on)
                from .. import titlegen, trends, savepc
                folder = project_dir(state, str(payload.get("project", "")))
                words = trends.read_cache(state.out_dir)
                web = state.settings.data.get("web", {})
                if web.get("enabled") and payload.get("trends"):
                    from . import websearch
                    words = trends.refresh(state.out_dir, lambda q: websearch.search(q, web.get("api_key", "")),
                                           force=True)
                number = payload.get("number")
                count = titlegen.regenerate(folder, state.out_dir, None if number in (None, "", "all") else int(number),
                                            words)
                return self._json({"changed": count, "trends": words, **read_project(state, folder.name)})
            if route == "/api/memory/clear":
                state.memory.clear()
                return self._json({"notes": []})
            if route == "/api/feedback":
                rating = payload.get("rating")
                if rating not in ("up", "down"):
                    raise ValueError("Bad rating.")
                record = {"time": time.time(), "rating": rating, "via": str(payload.get("via", ""))[:10],
                          "user": str(payload.get("user", ""))[:MAX_CHAT_TEXT],
                          "reply": str(payload.get("reply", ""))[:8000]}
                with open(state.feedback_file, "a", encoding="utf-8") as handle:
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                return self._json({"ok": True})
            if route == "/api/chat/clear":
                save_chat(state, [])
                return self._json({"ok": True})
            if route == "/api/prefs":
                if not self._local_only():
                    return
                state.prefs.replace(payload.get("set") or {})
                return self._json({"ok": True})
            if route == "/api/window":
                if not self._local_only():
                    return
                if state.window_ctl is None:
                    return self._json({"ok": False, "why": "This is not the app window."})
                result = state.window_ctl(str(payload.get("action", "")))
                return self._json(dict(result if isinstance(result, dict) else {}, ok=True) if not (isinstance(result, dict) and result.get("ok") is False) else result)
            if route == "/api/settings":
                if not self._local_only():
                    return
                state.settings.update(payload)
                return self._json(state.settings.public())
            if route == "/api/settings/test":
                if not self._local_only():
                    return
                from .assistant import AssistantError, ping
                try:
                    return self._json({"ok": True, "reply": ping(state.settings, state.local_ai)})
                except AssistantError as exc:
                    return self._json({"ok": False, "error": str(exc)})
            if route == "/api/localai":
                if not self._local_only():
                    return
                action, model = payload.get("action"), str(payload.get("model", ""))
                try:
                    if action == "download":
                        state.local_ai.start_download(model)
                    elif action == "cancel":
                        state.local_ai.cancel_download()
                    elif action == "remove":
                        state.local_ai.remove(model)
                    else:
                        raise ValueError("Unknown action.")
                except LocalAIError as exc:
                    raise ValueError(str(exc))
                return self._json(state.local_ai.status())
            if route == "/api/lan":
                if not self._local_only():
                    return
                if payload.get("enabled"):
                    start_lan(state)
                else:
                    stop_lan(state)
                return self._json(lan_status(state))
            return self._fail(404, "Not found.")

        def _voice(self):
            """A microphone recording (raw bytes) -> {"text": ...}."""
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= voice.MAX_AUDIO:
                self.close_connection = True
                raise ValueError("The recording is empty or too long.")
            return self._json({"text": voice.transcribe_audio(self.rfile.read(length))})

        def _voiceover(self):
            """A voiceover recording (raw bytes from the microphone) -> saved as an .m4a sound -> {"path", "duration"}.

            WHY: the editor's Voiceover button records you while the video plays and puts the sound on its own
            row. The file is kept in the output folder (voiceovers) so it is still there next time.
            """
            import subprocess
            import time
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 200 * 1024 * 1024:
                self.close_connection = True
                raise ValueError("The recording is empty or too long.")
            data = self.rfile.read(length)
            folder = state.out_dir / "voiceovers"
            folder.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            raw, final = folder / f"voice_{stamp}.webm", folder / f"voice_{stamp}.m4a"
            raw.write_bytes(data)
            try:
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-nostdin", "-i", str(raw), "-vn", "-ac", "2", "-ar", "48000",
                                "-c:a", "aac", "-b:a", "192k", str(final)], check=True, capture_output=True, timeout=600)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as err:
                raise ValueError("The recording could not be read. Try again.") from err
            finally:
                raw.unlink(missing_ok=True)
            return self._json({"path": str(final), "duration": round(ingest.length_of(final), 2)})   # length_of also works for sound-only files (probe needs a picture)

        def _editor(self, payload: dict):
            """Save the draft, or render it (preview or final)."""
            action, timeline = payload.get("action"), payload.get("timeline") or {}
            if action == "save":
                edits.save_draft(state.out_dir, timeline)
                return self._json({"ok": True})
            if action == "captions":                       # words of the timeline, from speech
                if lan:
                    for s in timeline.get("segments", []):
                        _check_source(s.get("source"), state.out_dir)
                plan = editor.clean(timeline)
                job = state.jobs.start("captions", lambda log: {
                    "captions": edits.captions(state.out_dir, plan, log=log)})
                return self._json({"job": job.id})
            if action in ("track", "matchcut", "compound", "speak"):
                return self._editor_tool(action, timeline, payload)
            if action not in ("preview", "export"):
                raise ValueError("Unknown action.")
            if lan:                                       # phone: only files inside the app folder
                used = [s.get("source") for s in timeline.get("segments", [])]
                used.append((timeline.get("music") or {}).get("path"))
                used += [o.get("source") for o in timeline.get("overlays") or []
                         if o.get("kind") != "sticker"]
                used += [a.get("path") for a in timeline.get("audio") or []]
                for path in filter(None, used):
                    _check_source(path, state.out_dir)
            plan = editor.clean(timeline)                 # fail now with a clear message
            title, small = payload.get("title", ""), action == "preview"
            kind = "preview" if small else "export"
            # Clicking Export again while the same kind of render is going must not start a second copy.
            if any(j.kind == kind and j.status in ("queued", "running", "paused") and j.request
                   and str(j.request.get("path", "")).startswith("/api/editor")
                   for j in state.jobs.jobs.values()):
                raise ValueError("Already rendering. Wait for it to finish, or cancel it first." if not small
                                 else "The preview is already rendering.")
            job = state.jobs.start(kind, lambda log: edits.export_and_save(
                state.out_dir, plan, title, log=log, preview=small))
            return self._json({"job": job.id})

        def _editor_tool(self, action: str, timeline: dict, payload: dict):
            """Motion tracking, match cut, compound clip and text to speech."""
            from . import editortools
            if lan:                                       # phone: only files inside the app folder
                used = [s.get("source") for s in timeline.get("segments") or []]
                used += [o.get("source") for o in timeline.get("overlays") or []
                         if o.get("kind") != "sticker"]
                for path in filter(None, used):
                    _check_source(path, state.out_dir)
            if action == "speak":
                words, voice, rate = payload.get("text"), payload.get("voice"), payload.get("rate")
                job = state.jobs.start("voice", lambda log: editortools.speak(
                    state.out_dir, words, voice, rate))
            elif action == "track":
                number = int(_num(payload.get("overlay"), -1, -1, 100))
                job = state.jobs.start("track", lambda log: editortools.track(
                    timeline, number, log=log))
            elif action == "matchcut":
                number = int(_num(payload.get("piece"), -1, -1, 100))
                job = state.jobs.start("matchcut", lambda log: editortools.match_cut(
                    timeline, number))
            else:
                numbers = [int(_num(n, -1, -1, 100)) for n in payload.get("pieces") or []][:60]
                job = state.jobs.start("compound", lambda log: editortools.compound(
                    state.out_dir, timeline, numbers, log=log))
            return self._json({"job": job.id})

        def _chat(self, payload: dict):
            """One chat turn with the assistant."""
            from . import router
            from .assistant import AssistantError, ToolBox, ask
            text = str(payload.get("text", "")).strip()[:MAX_CHAT_TEXT]
            if not text:
                raise ValueError("Type a message first.")
            if not state.chat_lock.acquire(blocking=False):
                return self._fail(409, "The assistant is still answering the last message.")
            try:
                state.context = clean_context(payload.get("context"))
                history = load_chat(state)
                toolbox = ToolBox(state, remote=lan)
                intent = router.parse(text)
                understood = ""
                if intent is None:                          # polite wording or typos: try cleaned-up versions
                    from . import fuzzy
                    for variant in fuzzy.variants(text):
                        intent = router.parse(variant)
                        if intent is not None:
                            understood = variant
                            break
                via = "rules"                              # answered by built-in rules, no AI needed
                try:
                    if intent is not None:
                        reply, actions = router.execute(intent, toolbox, state.memory)
                        if understood:
                            reply = f'(I read that as "{understood}".)\n' + reply
                    elif not state.settings.configured():
                        reply, actions = NO_AI_REPLY + _log_gap(state, text), []
                    else:
                        via = "ai"
                        reply, actions = ask(state.settings, history, text, toolbox)
                except AssistantError as exc:
                    # Keep the failed turn in the saved chat too, so every screen (the Ask Forge tab, the
                    # editor bar, the phone) shows the same conversation, errors included.
                    history.append({"role": "user", "text": text, "time": time.time()})
                    history.append({"role": "assistant", "text": "Sorry, that did not work: " + str(exc),
                                    "actions": [], "via": "error", "jobs": [], "time": time.time()})
                    save_chat(state, history)
                    return self._fail(400, str(exc))
                now = time.time()
                history.append({"role": "user", "text": text, "time": now})
                ui = toolbox.ui
                history.append({"role": "assistant", "text": reply, "actions": actions, "via": via,
                                "jobs": toolbox.started_jobs, "time": time.time()})
                save_chat(state, history)
                return self._json({"reply": reply, "actions": actions, "jobs": toolbox.started_jobs,
                                   "via": via, "ui": ui})
            finally:
                state.chat_lock.release()

        def _upload(self):
            """Receive a video sent from the phone (raw body, name in the X-Filename header)."""
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                raise ValueError("The file is empty.")
            if length > MAX_UPLOAD:
                raise ValueError("The file is too large (limit 20 GB).")
            name = safe_upload_name(self.headers.get("X-Filename", ""))
            folder = state.out_dir / "_uploads"
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / name
            n = 1
            while target.exists():                      # never overwrite an earlier upload
                target = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
                n += 1
            part = target.with_suffix(target.suffix + ".part")
            left = length
            try:
                with open(part, "wb") as handle:
                    while left > 0:
                        chunk = self.rfile.read(min(CHUNK, left))
                        if not chunk:
                            raise ValueError("The upload was interrupted.")
                        handle.write(chunk)
                        left -= len(chunk)
                part.replace(target)
                library.remember(state.out_dir, target)
            finally:
                if part.exists():
                    part.unlink()
            self._json({"path": str(target), "name": target.name})

    server = ThreadingHTTPServer(("0.0.0.0" if lan else "127.0.0.1", port), Handler)
    server.daemon_threads = True
    if not lan:
        state.port = server.server_address[1]
    return server


# ---------------------------------------------------------------------------
# Phone access (the second door)
# ---------------------------------------------------------------------------
def start_lan(state: AppState) -> None:
    """Open the phone door (idempotent)."""
    if state.lan_server is not None:
        return
    server = make_server(state, 0, lan=True)
    state.lan_server = server
    state.lan_port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()


def stop_lan(state: AppState) -> None:
    """Close the phone door."""
    server, state.lan_server, state.lan_port = state.lan_server, None, None
    if server is not None:
        server.shutdown()
        server.server_close()


def lan_status(state: AppState) -> dict:
    """What the Settings window shows about phone access."""
    if state.lan_server is None:
        return {"enabled": False}
    ip = lan_tools.local_ip()
    if not ip:
        return {"enabled": True, "url": "", "qr": "",
                "problem": "This computer does not seem to be on a Wi-Fi/network."}
    url = f"http://{ip}:{state.lan_port}/?t={state.token}"
    return {"enabled": True, "url": url, "qr": lan_tools.qr_svg(url)}


def _open_in_explorer(folder: Path) -> None:
    """Show a folder in the system file manager."""
    if os.name == "nt":
        os.startfile(str(folder))                                  # noqa: S606 (Windows only)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])
