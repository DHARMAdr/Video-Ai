"""
savepc.py - copies finished shorts into a normal folder on the PC (Videos\\ShortsForge).

WHY it exists:
    The old "Download" button was a plain web link. The Windows app window (WebView2) ignores
    those links, so nothing happened. Here the app itself copies the file, which always works.

HOW it works:
    1. save_folder(): picks Videos\\ShortsForge (or the folder named in SHORTSFORGE_SAVE_DIR).
    2. save_clips(): copies the chosen clips there, never overwriting (adds _2, _3 ...).
    3. The caller then opens that folder so you can see the files.

HOW TO IMPROVE:
    - Let the settings screen choose the folder; add "save as .gif" or a ZIP of all clips.
"""

import json
import os
import re
import shutil
from pathlib import Path


def save_folder(project_name: str = "") -> Path:
    """Where saved videos go: <Videos>/ShortsForge[/project]. Created if missing."""
    base = os.environ.get("SHORTSFORGE_SAVE_DIR")
    root = Path(base) if base else Path.home() / "Videos" / "ShortsForge"
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(project_name)).strip(" .")
    folder = root / safe if safe else root
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _free_name(folder: Path, name: str) -> Path:
    """A file path that does not exist yet (clip.mp4, clip_2.mp4 ...)."""
    target = folder / name
    n = 2
    while target.exists():
        target = folder / f"{Path(name).stem}_{n}{Path(name).suffix}"
        n += 1
    return target


def save_clips(project_dir: Path, numbers=None) -> dict:
    """Copy clips (1-based numbers; None = all) of a project to the save folder.

    Returns {"folder": str, "files": [paths], "count": n}.
    """
    project_dir = Path(project_dir)
    try:
        entries = json.loads((project_dir / "shorts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        entries = []
    if not entries:
        raise ValueError("This project has no clips to save.")
    wanted = list(range(1, len(entries) + 1)) if not numbers else [int(n) for n in numbers]
    folder = save_folder(project_dir.name)
    files = []
    for n in wanted:
        if not 1 <= n <= len(entries):
            raise ValueError(f"There is no clip {n}. This project has {len(entries)}.")
        source = project_dir / "clips" / entries[n - 1]["file"]
        if not source.is_file():
            raise ValueError(f"Clip {n} is missing on disk.")
        title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(entries[n - 1].get("title", ""))).strip()[:60]
        name = f"{n:02d} {title}".strip() + source.suffix
        target = _free_name(folder, name)
        shutil.copy2(source, target)
        files.append(str(target))
    return {"folder": str(folder), "files": files, "count": len(files)}


def save_file(source, name: str, project_name: str = "") -> dict:
    """Copy ONE finished file (for example the combined video) to the save folder."""
    source = Path(source)
    if not source.is_file():
        raise ValueError("Make the combined video first.")
    folder = save_folder(project_name)
    target = _free_name(folder, re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name))
    shutil.copy2(source, target)
    return {"folder": str(folder), "files": [str(target)], "count": 1}
