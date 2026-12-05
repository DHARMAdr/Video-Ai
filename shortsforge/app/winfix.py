"""
winfix.py - makes the portable (unzipped) Windows app start even when Windows "blocked" its files.

WHY it exists:
    When you download a .zip from the internet and unzip it, Windows marks every file inside with a
    hidden "came from the internet" tag (the Zone.Identifier stream). The window part of the app
    (pywebview -> pythonnet) loads .NET files, and with that tag Windows may refuse to load them.
    The error you saw was:
        RuntimeError: Failed to resolve Python.Runtime.Loader.Initialize from ...Python.Runtime.dll
    The installer version never shows it because installed files do not carry the tag.

HOW it works:
    unblock_app_files() deletes that hidden tag from the files the window needs (pythonnet,
    clr_loader, webview and the DLLs next to the .exe). It runs once, before the window code is
    imported. It only removes the tag; it never changes a file's content. On other systems it does nothing.

HOW TO IMPROVE:
    - Unblock the whole folder in a background thread.
    - Show a friendly dialog (not a console error) if the window still cannot start.
"""
import os
import sys
from pathlib import Path

TAG = ":Zone.Identifier"


def _app_dirs() -> list:
    """The folders that hold the files the window needs."""
    base = Path(getattr(sys, "_MEIPASS", "") or Path(sys.executable).parent)
    exe_dir = Path(sys.executable).parent
    found = [exe_dir, base]
    for name in ("pythonnet", "clr_loader", "webview"):
        found.append(base / name)
    return [p for p in dict.fromkeys(found) if p.is_dir()]


def unblock_app_files() -> int:
    """Remove the "downloaded from the internet" tag. Returns how many files were unblocked."""
    if sys.platform != "win32" or os.environ.get("SF_NO_UNBLOCK") == "1":
        return 0
    count = 0
    for folder in _app_dirs():
        top_only = folder == Path(sys.executable).parent        # the exe folder: just its own files
        for root, _dirs, files in os.walk(folder):
            for name in files:
                if name.endswith(TAG):
                    continue
                target = os.path.join(root, name) + TAG
                try:
                    os.remove(target)                            # fails quietly when there is no tag
                    count += 1
                except OSError:
                    pass
            if top_only:
                break
    return count
