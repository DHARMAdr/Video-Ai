"""
cache.py - frees disk space by removing TEMPORARY files only.

WHY it exists:
    Working files pile up (analysis caches, previews, debug pictures, strips of the editor, compound
    clips). On a PC with a small disk that matters. You asked for a button that clears them but NEVER
    your finished videos.

WHAT IS TEMPORARY (safe to remove, the app can make it again):
    - <project>/work/*  except the original video (a downloaded link lives there!) and transcript.json
    - <project>/debug/
    - <output>/_editor/preview.mp4, _editor/strips/, _editor/compound/
    - leftover half-written files: *.part.mp4
WHAT IS NEVER TOUCHED:
    - <project>/clips (your shots), <project>/shorts.json, project.json, the "Edits" project,
      your uploaded originals (_uploads), settings, memory, the folder you saved to in Videos.
HOW it works:
    candidates() lists exactly what would go (with sizes); clear() removes them and returns the bytes
    freed. A path is only removed when it passes inside_ok(): it must be below the output folder, must not
    be a link, and must not be on the protected list.
HOW TO IMPROVE:
    - Offer "older than 30 days" and a size limit that clears automatically.
"""

import json
import shutil
from pathlib import Path

KEEP_NAMES = {"transcript.json"}
VIDEO_TYPES = {".mp4", ".mkv", ".mov", ".webm", ".avi"}


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())


def inside_ok(out_dir: Path, path: Path) -> bool:
    """True when path is a real (not linked) location below the output folder."""
    try:
        path.resolve().relative_to(Path(out_dir).resolve())
    except ValueError:
        return False
    return not path.is_symlink()


def _original_of(project: Path) -> str:
    try:
        return str(Path(json.loads((project / "project.json").read_text(encoding="utf-8")).get("video", "")).resolve())
    except (OSError, ValueError):
        return ""


def candidates(out_dir, project: str = "") -> list:
    """[{path, bytes, project}] of everything temporary. project="" means all projects."""
    out_dir = Path(out_dir).resolve()
    found = []
    folders = [out_dir / project] if project else [p for p in out_dir.iterdir() if p.is_dir()]
    for folder in folders:
        if not folder.is_dir() or folder.name.startswith("_") or not (folder / "shorts.json").exists():
            continue
        original = _original_of(folder)
        work = folder / "work"
        if work.is_dir():
            for item in work.iterdir():
                if item.name in KEEP_NAMES or str(item.resolve()) == original:
                    continue
                if item.suffix.lower() in VIDEO_TYPES and original and Path(original).parent == work.resolve():
                    continue                                   # a downloaded original lives next to the caches
                found.append(item)
        if (folder / "debug").is_dir():
            found.append(folder / "debug")
        found += list((folder / "clips").glob("*.part.mp4")) if (folder / "clips").is_dir() else []
    if not project:
        editor = out_dir / "_editor"
        for name in ("preview.mp4", "strips", "compound"):
            if (editor / name).exists():
                found.append(editor / name)
    rows = []
    for item in found:
        if inside_ok(out_dir, item):
            rows.append({"path": str(item), "bytes": _size(item),
                         "project": item.relative_to(out_dir).parts[0]})
    return rows


def summary(out_dir) -> dict:
    """Sizes per project for the Settings screen."""
    per = {}
    for row in candidates(out_dir):
        per[row["project"]] = per.get(row["project"], 0) + row["bytes"]
    return {"total": sum(per.values()), "projects": [{"name": k, "bytes": v} for k, v in sorted(per.items())]}


def clear(out_dir, project: str = "") -> dict:
    """Remove the temporary files. Returns {"freed": bytes, "removed": count}."""
    freed = removed = 0
    for row in candidates(out_dir, project):
        path = Path(row["path"])
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            freed += row["bytes"]
            removed += 1
        except OSError:
            continue                                           # in use or locked: leave it, never crash
    return {"freed": freed, "removed": removed}
