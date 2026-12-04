"""
approved.py - the app learns from the shots YOU keep.

WHY it exists:
    You asked that the app improves from shots you approve (the ones you save to your PC). A shot you
    keep is a small vote: "this length, this kind of moment, this score - good".

HOW it works:
    - record(project_dir, entries) is called when shots are saved. It appends one line per shot to
      <output folder>/_approved.jsonl: the project, mode, length, score, kills, and the title.
      Nothing leaves your computer. A shot is written once (same project + file + time range).
    - summary(out_dir) reads that file and returns simple facts: how many shots, the length you
      usually keep, and the average score. Forge and the Settings page can show them, and
      preferred_length() can be used to pick the default clip length next time.
    - forget(out_dir) deletes the file (your choice at any time).

HOW TO IMPROVE:
    - Also record which shots you DELETED, and train the scoring weights from both lists.
    - Use the summary to change the default "shot length" automatically after 20+ approved shots.
"""
import json
import statistics
from pathlib import Path


def _file(out_dir) -> Path:
    return Path(out_dir) / "_approved.jsonl"


def _read(out_dir) -> list:
    rows = []
    try:
        for line in _file(out_dir).read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue                                  # a half-written line is skipped
    except OSError:
        pass
    return rows


def record(project_dir, entries, mode="") -> int:
    """Remember the shots that were just kept. Returns how many NEW lines were written."""
    project_dir = Path(project_dir)
    out_dir = project_dir.parent
    seen = {(r.get("project"), r.get("file"), r.get("start"), r.get("end")) for r in _read(out_dir)}
    new = []
    for e in entries:
        key = (project_dir.name, e.get("file"), e.get("start"), e.get("end"))
        if key in seen:
            continue
        score = e.get("score") if isinstance(e.get("score"), dict) else {}
        new.append({"project": project_dir.name, "file": e.get("file"), "start": e.get("start"), "end": e.get("end"),
                    "length": round(float(e.get("end", 0)) - float(e.get("start", 0)), 2),
                    "score": score.get("total"), "kills": e.get("kills") or e.get("kill_count"),
                    "mode": mode or e.get("mode", ""), "title": (e.get("post") or {}).get("title") or e.get("title", "")})
    if new:
        try:
            with _file(out_dir).open("a", encoding="utf-8") as fh:
                for row in new:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            return 0                                      # learning is optional; never break saving
    return len(new)


def summary(out_dir) -> dict:
    rows = _read(out_dir)
    lengths = [r["length"] for r in rows if isinstance(r.get("length"), (int, float)) and r["length"] > 0]
    scores = [r["score"] for r in rows if isinstance(r.get("score"), (int, float))]
    return {"count": len(rows),
            "typical_length": round(statistics.median(lengths), 1) if lengths else None,
            "average_score": round(statistics.mean(scores), 1) if scores else None}


def preferred_length(out_dir, minimum=10):
    """The length (seconds) you usually keep, once there are enough approved shots; else None."""
    s = summary(out_dir)
    return s["typical_length"] if s["count"] >= minimum else None


def forget(out_dir) -> bool:
    try:
        _file(out_dir).unlink()
        return True
    except OSError:
        return False
