"""Your window settings, kept in a file on your computer.

WHY this file exists:
    The app starts on a new web address (port) every time. A browser keeps its storage per address,
    so the menu-bar switch, panel layout, look and icon size were forgotten at the next start.
    Here they are saved in `_prefs.json` inside the ShortsForge output folder instead. That folder
    survives closing the app and even uninstalling it (it lives in your Documents).

HOW it works:
    The page gets all saved values when it loads (see PREF_SHIM in server.py) and sends the whole
    set back a moment after anything changes. Only keys that start with "sf" are kept, and each
    value must be a small piece of text, so a bad page cannot fill your disk.

HOW TO IMPROVE:
    Keep a few older copies, or add an "export my settings" button.
"""
import json
import os
import tempfile
import threading
from pathlib import Path

MAX_KEYS = 400           # more than this is never a real setting
MAX_VALUE = 200_000      # saved panel layouts and custom editors are the biggest values


class Prefs:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._data = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = self._clean(raw)
        except (OSError, ValueError):
            self._data = {}            # first start, or a damaged file: begin empty

    @staticmethod
    def _clean(raw):
        out = {}
        for key, value in raw.items():
            if isinstance(key, str) and key.startswith("sf") and isinstance(value, str) \
                    and len(value) <= MAX_VALUE and len(out) < MAX_KEYS:
                out[key] = value
        return out

    def all(self):
        with self._lock:
            return dict(self._data)

    def replace(self, new):
        """Save the whole set the page sends (it always sends everything it knows)."""
        cleaned = self._clean(new if isinstance(new, dict) else {})
        with self._lock:
            self._data = cleaned
            try:                                   # write to a temp file first, so a crash cannot leave half a file
                fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(cleaned, handle)
                os.replace(tmp, self.path)
            except OSError:
                pass                               # settings are nice-to-have; never crash the app
