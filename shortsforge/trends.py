"""
trends.py - finds currently popular gaming hashtags on the internet (optional, never required).

WHY it exists:
    You asked titles and tags to use famous words of the moment. Offline we cannot know them.
HOW it works:
    search(query) is the app's web search (websearch.search). We read its text, collect #tags and a few
    short hot words, keep the most repeated, and cache the list in <output>/_trends.json for a day.
    No internet or an error simply returns the old list (or nothing): titles still work offline.
HOW TO IMPROVE:
    - Search Reddit/YouTube trending pages directly; keep a history to see which tags rise.
"""

import json
import re
import time
from collections import Counter
from pathlib import Path

DAY = 24 * 3600


def read_cache(out_dir) -> list:
    try:
        data = json.loads((Path(out_dir) / "_trends.json").read_text(encoding="utf-8"))
        return [str(w) for w in data.get("words", [])]
    except (OSError, ValueError):
        return []


def refresh(out_dir, search, game: str = "valorant", force: bool = False) -> list:
    """Words to use now. `search(query)` returns {"results": [{"title","text",...}]}; may raise."""
    file = Path(out_dir) / "_trends.json"
    try:
        old = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    if not force and old.get("words") and time.time() - float(old.get("time", 0)) < DAY:
        return [str(w) for w in old["words"]]
    try:
        found = search(f"trending {game} youtube shorts hashtags this week")
    except Exception:                                  # no internet, limit used up ...: keep what we had
        return [str(w) for w in old.get("words", [])]
    text = " ".join(f"{r.get('title', '')} {r.get('text', '')}" for r in (found or {}).get("results", []))
    tags = Counter(t.lower() for t in re.findall(r"#([A-Za-z][A-Za-z0-9]{2,24})", text))
    words = [w for w, _ in tags.most_common(6) if w not in (game, "shorts", "reels", "fyp", "viral")]
    if words:
        file.write_text(json.dumps({"time": time.time(), "words": words}), encoding="utf-8")
    return words or [str(w) for w in old.get("words", [])]
