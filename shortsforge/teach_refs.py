"""
teach_refs.py - kill PICTURES as references for the Teach tab, plus a frame-by-frame scan (v0.24).

WHY it exists:
    Teach could only learn from a video. A single picture of a kill (blood splatter, hit marker, kill banner)
    is often a clearer example. Frame-by-frame scanning then shows where in a video that look appears.

WHAT it does NOT do (on purpose):
    It does not change kill detection or the saved profile. It only produces EVIDENCE for you: a ranked list of the
    frames that look most like your reference pictures. You decide what to mark. (Rewiring detection from it would risk
    the working detector; that can be a separate, tested step.)

HOW it works:
    - add_reference: copies the picture into <output>/_teach_refs/ and stores its colour fingerprint (an HSV histogram
      plus how much "blood red" it has).
    - scan_video: reads the video every `step` seconds, makes the same fingerprint for each frame and compares it
      with every reference (histogram correlation) and with the red amount; returns the best frames.

HOW TO IMPROVE:
    - Compare only the kill-feed area (use the box from Teach), use ORB feature matching, or a small trained model.
"""

import json
import re
import shutil
import time
from pathlib import Path

IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def folder(root) -> Path:
    p = Path(root) / "_teach_refs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _fingerprint(bgr):
    import cv2
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [18, 8], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = ((h < 8) | (h > 172)) & (s > 120) & (v > 60)                   # "blood red" pixels
    return hist, float(red.mean())


def _read_image(path):
    import cv2
    import numpy as np
    data = np.fromfile(str(path), np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    if img is None:
        raise ValueError("That picture could not be read.")
    h, w = img.shape[:2]
    if max(h, w) > 640:
        k = 640 / max(h, w)
        img = cv2.resize(img, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
    return img


def add_reference(root, source, label: str = "kill") -> dict:
    source = Path(str(source))
    if source.suffix.lower() not in IMAGES or not source.is_file():
        raise ValueError("Choose a picture file (PNG, JPG or WebP).")
    img = _read_image(source)
    hist, red = _fingerprint(img)
    base = folder(root)
    n = 1
    while (base / f"ref_{n:03d}{source.suffix.lower()}").exists():
        n += 1
    target = base / f"ref_{n:03d}{source.suffix.lower()}"
    shutil.copyfile(source, target)
    index = _index(root)
    index.append({"file": target.name, "label": re.sub(r"[^\w .-]", "", str(label))[:40] or "kill",
                  "red": round(red, 4), "hist": hist.flatten().round(4).tolist(), "made": time.time()})
    _save(root, index)
    return {"file": target.name, "red": round(red, 4)}


def _index(root) -> list:
    f = folder(root) / "index.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(root, index) -> None:
    (folder(root) / "index.json").write_text(json.dumps(index), encoding="utf-8")


def list_references(root) -> list:
    return [{"file": r["file"], "label": r["label"], "red": r["red"]} for r in _index(root)]


def remove_reference(root, name: str) -> None:
    name = Path(str(name)).name
    index = [r for r in _index(root) if r["file"] != name]
    (folder(root) / name).unlink(missing_ok=True)
    _save(root, index)


def scan_video(root, video, start: float = 0.0, end: float = 0.0, step: float = 0.5, top: int = 12) -> list:
    """The frames that look most like your reference pictures. [{time, score, red}] best first."""
    import cv2
    import numpy as np
    refs = _index(root)
    if not refs:
        raise ValueError("Add at least one kill picture first.")
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError("The video could not be opened.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    length = (cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) / fps
    end = min(float(end) or length, length or float(end) or 1e9)
    step = max(0.1, float(step))
    ref_hists = [np.array(r["hist"], np.float32).reshape(18, 8) for r in refs]
    ref_red = max(r["red"] for r in refs)
    rows, t = [], max(0.0, float(start))
    prev = None
    while t < end and len(rows) < 6000:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (320, int(320 * frame.shape[0] / frame.shape[1])))
        hist, red = _fingerprint(small)
        sim = max(float(cv2.compareHist(hist.astype(np.float32), h, cv2.HISTCMP_CORREL)) for h in ref_hists)
        grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        change = float(np.abs(grey.astype(np.int16) - prev.astype(np.int16)).mean()) / 255 if prev is not None else 0.0
        prev = grey
        redscore = min(1.0, red / ref_red) if ref_red > 0 else 0.0
        rows.append({"time": round(t, 2), "score": round(0.6 * max(0.0, sim) + 0.3 * redscore + 0.1 * min(1.0, change * 8), 4),
                     "red": round(red, 4)})
        t += step
    cap.release()
    rows.sort(key=lambda r: -r["score"])
    best, seen = [], []
    for r in rows:                                          # one result per moment (skip neighbours within 2 s)
        if all(abs(r["time"] - s) > 2 for s in seen):
            best.append(r); seen.append(r["time"])
        if len(best) >= top:
            break
    return best
