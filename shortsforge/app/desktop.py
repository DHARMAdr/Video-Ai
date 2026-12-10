"""
desktop.py - starts the app: server first, then the window.

WHY it exists:
    This is what runs when you double-click ShortsForge.exe.

HOW it works:
    1. paths.setup_environment() makes the bundled ffmpeg findable.
    2. The local server starts on a free port (see server.py).
    3. A native window (pywebview, which uses the Edge WebView2 that Windows already has) opens
       the page. If pywebview is missing, your normal browser opens instead; it works the same.
    4. `--selftest` (used by the automatic build) starts everything without a window, checks
       that all parts are inside the package, writes selftest.txt and exits.

NOTE: a packaged "windowed" app has no console, so print() output would be lost. We send it
      to a log file (Documents/ShortsForge/app.log) so errors can still be found.

HOW TO IMPROVE:
    - Add a tray icon and "open output folder" menu item.
    - Add an auto-update check that downloads a newer version from your GitHub releases.
    - Remember window size and last used settings.
"""

import argparse
import json
import multiprocessing
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

from .. import __version__, paths
from . import localai, server


def _redirect_streams(log_path) -> None:
    """In the windowed app stdout/stderr are None; give them a log file so nothing crashes."""
    if sys.stdout is None or sys.stderr is None:
        handle = open(log_path, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = handle
        if sys.stderr is None:
            sys.stderr = handle


def _selftest(state, url: str) -> int:
    """Check that everything needed is inside this build. Returns 0 when all is fine."""
    lines, failed = [], False

    def check(name, ok, detail="", required=True):
        nonlocal failed
        lines.append(f"[{'OK' if ok else ('FAIL' if required else 'warn')}] {name} {detail}".rstrip())
        if required and not ok:
            failed = True

    check("version", True, __version__)
    for module, required in (("numpy", True), ("faster_whisper", True), ("yt_dlp", True),
                             ("PIL", True), ("spellchecker", True), ("cv2", False), ("webview", False)):
        try:
            __import__(module)
            check(f"import {module}", True, required=required)
        except Exception as exc:                                   # noqa: BLE001
            check(f"import {module}", False, f"({exc})", required=required)

    if sys.platform == "win32" and paths.is_frozen():      # the window part (pythonnet) must load inside the package
        try:
            import clr  # noqa: F401
            check("window part (pythonnet) loads", True)
        except Exception as exc:                           # noqa: BLE001
            check("window part (pythonnet) loads", False, f"({exc})")
    ffmpeg = shutil.which("ffmpeg")
    check("ffmpeg found", ffmpeg is not None, ffmpeg or "")
    if ffmpeg:
        try:
            out = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=30)
            check("ffmpeg runs", out.returncode == 0, out.stdout.splitlines()[0] if out.stdout else "")
            filters = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True,
                                     text=True, timeout=30).stdout
            check("ffmpeg has subtitles filter", " subtitles " in filters)
            missing = [f for f in ("xfade", "acrossfade", "rgbashift", "curves", "vignette",
                                   "gblur", "amix", "atempo", "colorbalance")
                       if f" {f} " not in filters]
            check("ffmpeg has the editor filters", not missing, " ".join(missing))
            encoders = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True,
                                      text=True, timeout=30).stdout
            check("ffmpeg has libx264", "libx264" in encoders)
        except Exception as exc:                                   # noqa: BLE001
            check("ffmpeg runs", False, str(exc))
    engine = localai.find_engine()
    packaged = paths.is_frozen()                 # the engine is only required in the built app
    check("AI engine found", engine is not None, engine or "", required=packaged)
    if engine:
        try:
            out = subprocess.run([engine, "--version"], capture_output=True, text=True, timeout=60)
            text = (out.stderr or out.stdout).strip().splitlines()
            check("AI engine runs", out.returncode == 0, text[0] if text else f"code {out.returncode}",
                  required=packaged)
        except Exception as exc:                                   # noqa: BLE001
            check("AI engine runs", False, str(exc), required=packaged)
    check("speech model bundled", paths.has_bundled_model("small"),
          "(it will download on first use if not bundled)", required=False)

    try:
        request = urllib.request.Request(url.replace("/?t=", "/api/info?t="))
        info = json.loads(urllib.request.urlopen(request, timeout=10).read())
        check("local server answers", info.get("version") == __version__)
        page = urllib.request.urlopen(urllib.request.Request(url), timeout=10).read()
        check("window page is packaged", b"ShortsForge" in page)
    except Exception as exc:                                       # noqa: BLE001
        check("local server answers", False, str(exc))

    try:
        from .. import config
        config.load_game_profile("valorant")
        config.load_profile()
        check("profiles are packaged", True)
    except Exception as exc:                                       # noqa: BLE001
        check("profiles are packaged", False, str(exc))

    try:
        import cv2
        faces = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        check("face detector for talking videos", not faces.empty(), cv2.__version__)
    except Exception as exc:                                       # noqa: BLE001
        check("face detector for talking videos", False, str(exc))

    try:
        from .. import editor_layers                    # noqa: F401
        from ..find import engine, query                # noqa: F401
        check("scene finder is packaged", "Jett" in query.load_agents())
    except Exception as exc:                                       # noqa: BLE001
        check("scene finder is packaged", False, str(exc))

    try:
        import numpy
        from .. import matting, tracking, tts            # noqa: F401
        person = matting.matte(numpy.zeros((72, 128, 3), numpy.uint8))
        check("background removal model works", person.shape == (72, 128), required=packaged)
    except Exception as exc:                                       # noqa: BLE001
        check("background removal model works", False, str(exc), required=packaged)

    try:
        names = tts.voices()
        check("text to speech voices", bool(names), ", ".join(names[:3]), required=False)
    except Exception as exc:                                       # noqa: BLE001
        check("text to speech voices", False, str(exc), required=False)

    (state.out_dir / "selftest.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if failed else 0


def main(argv=None) -> int:
    multiprocessing.freeze_support()          # needed by some packaged libraries
    paths.setup_environment()
    try:                                       # portable zip: remove Windows' "downloaded from the internet" tag first
        from . import winfix
        winfix.unblock_app_files()
    except Exception:                          # noqa: BLE001
        pass

    parser = argparse.ArgumentParser(prog="ShortsForge")
    parser.add_argument("--selftest", action="store_true", help="check the build and exit")
    parser.add_argument("--browser", action="store_true", help="use the web browser, not a window")
    parser.add_argument("--no-open", action="store_true",
                        help="only start the server and print its address (for tests / servers)")
    parser.add_argument("--voicetest", default=None,
                        help="turn a sound file into text, write voice.txt and exit (for the build)")
    parser.add_argument("--out", default=None, help="folder for finished shorts")
    args = parser.parse_args(argv)

    out_dir = paths.user_output_dir() if not args.out else args.out
    state = server.AppState(out_dir)
    _redirect_streams(state.out_dir / "app.log")
    if args.voicetest:
        from pathlib import Path
        from .voice import transcribe_audio
        text = transcribe_audio(Path(args.voicetest).read_bytes())
        (state.out_dir / "voice.txt").write_text(text, encoding="utf-8")
        print(text)
        return 0

    httpd = server.make_server(state)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{state.port}/?t={state.token}"

    if args.selftest:
        code = _selftest(state, url)
        httpd.shutdown()
        return code

    window = None
    if not args.browser and not args.no_open:
        try:
            import webview
            # BORDERLESS: no Windows title bar; the app draws its own (drag area + minimise / maximise /
            # close in the top bar). Settings > Look > "Window frame" can switch back to the normal one.
            borderless = state.prefs.all().get("sf-frame", "own") != "system"
            state.frameless = borderless
            window = webview.create_window("ShortsForge", url, width=1280, height=840,
                                           min_size=(980, 640), frameless=borderless,
                                           easy_drag=False)
            big = {"on": False}

            def window_ctl(action):
                """minimise / maximise / close, called by the page (POST /api/window)."""
                if action == "min":
                    window.minimize()
                elif action == "max":                 # one button: maximise, press again to restore
                    if big["on"]:
                        window.restore()
                    else:
                        window.maximize()
                    big["on"] = not big["on"]
                elif action == "close":
                    window.destroy()
            state.window_ctl = window_ctl

            def pick(kind):
                """Native 'open file' dialog (called by the page through the server)."""
                dialog = getattr(getattr(webview, "FileDialog", None), "OPEN", None) \
                    or webview.OPEN_DIALOG
                types = "Video files (*.mp4;*.mov;*.mkv;*.webm;*.m4v;*.avi)"
                if kind == "audio":
                    types = "Music files (*.mp3;*.wav;*.m4a;*.aac;*.ogg;*.flac)"
                elif kind == "image":
                    types = "Pictures (*.png;*.jpg;*.jpeg;*.webp;*.bmp)"
                chosen = window.create_file_dialog(
                    dialog, allow_multiple=False, file_types=(types, "All files (*.*)"))
                return chosen[0] if chosen else None
            state.pick_file = pick

            def set_window_icon():
                """Windows only: show the app icon (built-in or your own) on the window and taskbar.
                Best effort - if anything fails the window simply keeps the default icon."""
                try:
                    import ctypes
                    from . import appicon
                    ico = appicon.current_png(state.out_dir).with_suffix(".ico")
                    if sys.platform != "win32" or not ico.is_file():
                        return
                    user32 = ctypes.windll.user32
                    hwnd = user32.FindWindowW(None, "ShortsForge")
                    big = user32.LoadImageW(None, str(ico), 1, 0, 0, 0x10 | 0x40)   # IMAGE_ICON, LR_LOADFROMFILE|DEFAULTSIZE
                    if hwnd and big:
                        user32.SendMessageW(hwnd, 0x80, 1, big)                       # WM_SETICON big
                        user32.SendMessageW(hwnd, 0x80, 0, big)                       # WM_SETICON small
                except Exception:                                                   # noqa: BLE001
                    pass
            window.events.shown += set_window_icon
        except Exception:                                          # noqa: BLE001
            window = None                                          # fall back to the browser

    if window is not None:
        import webview
        try:
            webview.start()                   # blocks until the window is closed
        except Exception as exc:              # noqa: BLE001  (e.g. the .NET window part cannot load)
            print(f"The app window could not start ({exc}). Opening your web browser instead.", flush=True)
            window = None                     # the browser branch below opens the page and keeps running
    if window is None:
        if not args.no_open:
            try:
                webbrowser.open(url)
            except Exception:                                      # noqa: BLE001
                pass
        print(f"ShortsForge is running. Open this address in a browser if it did not open:\n{url}",
              flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    state.local_ai.stop()                     # close the AI engine with the app
    httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
