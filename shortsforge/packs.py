"""
packs.py - effect packs from open-source GitHub repos (v0.24): download, look inside, sort, send to the editor Library.

WHY it exists:
    You wanted to paste a link to an open-source repo (flame effects, stickers, sounds, themes) and have the app
    show what is inside, arranged, and add the usable items to the right Library tab.

SAFETY (the most important part):
    - Only DATA is taken from a repo: pictures, short videos, sounds, fonts, colour tables (.cube), small JSON.
      Code (.py .js .exe .dll .sh .bat ...) is NEVER extracted and NEVER run.
    - Only github.com links are accepted. The repo is fetched as a zip (no git needed on your PC).
    - Zip entries with ".." or absolute paths are skipped (zip-slip). Size limits stop huge repos.
    - Nothing outside <output folder>/_packs/<id>/ is touched. The editor core and kill detection are not involved.
    - A repo's LICENSE file is shown. Using someone's files in a video you publish still needs their licence to
      allow it: the app only reminds you, it cannot decide that for you.

HOW it works:
    parse_repo_url -> download_zip -> scan_zip (extract allowed files, classify) -> manifest.json.
    send() marks a pack as "in the editor"; library_items() lists its usable items for the editor Library.

HOW TO IMPROVE:
    - Use .cube colour tables as real "Looks" (needs an ffmpeg lut3d step in the export).
    - Use Lottie JSON and fonts (needs a renderer / font loading in the export).
    - Show a thumbnail per item and a licence badge from the SPDX id.
"""

import json
import re
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

MAX_ZIP = 80 * 1024 * 1024          # download limit
MAX_FILES = 600                     # files taken from one repo
MAX_TOTAL = 250 * 1024 * 1024       # extracted size limit
MAX_ONE = 60 * 1024 * 1024          # one file

IMAGE = {".png", ".webp", ".gif", ".jpg", ".jpeg", ".svg"}
VIDEO = {".mp4", ".webm", ".mov", ".mkv"}
AUDIO = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
FONT = {".ttf", ".otf", ".woff", ".woff2"}
LUT = {".cube", ".3dl"}
PRESET = {".json"}
ALLOWED = IMAGE | VIDEO | AUDIO | FONT | LUT | PRESET | {".txt", ".md"}
# Which editor tab can use which kind of file TODAY (the rest is listed but marked "not usable yet").
USABLE = {"image": "stickers", "video": "effects", "audio": "media"}

_URL = re.compile(r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?:/.*)?$")


def parse_repo_url(url: str):
    """('owner', 'repo') from a github.com link; ValueError for anything else."""
    m = _URL.match(str(url or "").strip())
    if not m:
        raise ValueError("Paste a GitHub link like https://github.com/owner/repo")
    return m.group(1), m.group(2)


def folder(root) -> Path:
    path = Path(root) / "_packs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def download_zip(owner: str, repo: str, target: Path, opener=urllib.request.urlopen) -> Path:
    """Save the repo's default branch as a zip. `opener` can be replaced in tests (no internet needed)."""
    req = urllib.request.Request(f"https://codeload.github.com/{owner}/{repo}/zip/HEAD",
                                 headers={"User-Agent": "ShortsForge"})
    got = 0
    with opener(req, timeout=60) as r, open(target, "wb") as out:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            got += len(chunk)
            if got > MAX_ZIP:
                raise ValueError("This repo is too big (over 80 MB). Pick a smaller one or a sub-folder zip.")
            out.write(chunk)
    return target


def _kind(ext: str) -> str:
    for name, group in (("image", IMAGE), ("video", VIDEO), ("audio", AUDIO), ("font", FONT), ("lut", LUT), ("preset", PRESET)):
        if ext in group:
            return name
    return "doc"


def _theme(rel: str, kind: str) -> str:
    """Which Library tab the file belongs to by its name and folder (looks, text, effects, transitions, stickers, media)."""
    low = rel.lower()
    if kind == "lut" or re.search(r"\b(look|lut|grade|filter)\b", low):
        return "looks"
    if kind == "font" or re.search(r"\b(text|title|font|caption)\b", low):
        return "text"
    if re.search(r"transition", low):
        return "transitions"
    if kind == "audio":
        return "media"
    if kind == "video" or re.search(r"(effect|fire|flame|smoke|spark|glitch|overlay|particle|explosion|blood|light)", low):
        return "effects"
    if kind == "image":
        return "stickers"
    return "media"


def scan_zip(zip_path: Path, dest: Path, strip_top: bool = True) -> dict:
    """Extract the allowed files into `dest` and describe them. Never extracts or runs code."""
    items, total, skipped = [], 0, {"code_or_other": 0, "too_big": 0, "unsafe_path": 0}
    license_text = ""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split("/")[1 if strip_top else 0:]    # a GitHub zip has a "repo-HEAD/" top folder; your own zip may not
            rel = "/".join(parts)
            if not rel:
                continue
            if rel.startswith("/") or ".." in parts or ":" in parts[0]:
                skipped["unsafe_path"] += 1
                continue
            name = parts[-1]
            ext = Path(name).suffix.lower()
            if name.upper().startswith(("LICENSE", "LICENCE", "COPYING")) and not license_text:
                license_text = z.read(info)[:4000].decode("utf-8", "replace")
                continue
            if ext not in ALLOWED or ext in (".txt", ".md"):
                skipped["code_or_other"] += 1
                continue
            if info.file_size > MAX_ONE or total + info.file_size > MAX_TOTAL or len(items) >= MAX_FILES:
                skipped["too_big"] += 1
                continue
            if ext == ".json" and info.file_size > 400_000:     # a preset is small; big JSON is data we cannot use
                skipped["too_big"] += 1
                continue
            safe = re.sub(r"[^A-Za-z0-9._ -]", "_", rel).replace("/", "__")[:150]
            out = dest / safe
            with z.open(info) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
            total += info.file_size
            kind = _kind(ext)
            tab = _theme(rel, kind)
            items.append({"name": Path(name).stem[:60], "rel": rel, "file": safe, "kind": kind, "tab": tab,
                          "bytes": info.file_size, "usable": kind in USABLE and USABLE[kind] != "x"})
    counts = {}
    for it in items:
        counts[it["tab"]] = counts.get(it["tab"], 0) + 1
    return {"items": items, "counts": counts, "skipped": skipped, "license": license_text}


def add_pack(root, url: str, opener=urllib.request.urlopen) -> dict:
    """Download + scan a repo. Returns the manifest (also saved on disk)."""
    owner, repo = parse_repo_url(url)
    pack_id = f"{owner}__{repo}"
    base = folder(root) / pack_id
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    try:
        z = download_zip(owner, repo, base / "repo.zip", opener)
        info = scan_zip(z, base / "files")
    except zipfile.BadZipFile:
        shutil.rmtree(base, ignore_errors=True)
        raise ValueError("That did not download as a repo zip. Check the link and that the repo is public.")
    except Exception:
        shutil.rmtree(base, ignore_errors=True)
        raise
    (base / "repo.zip").unlink(missing_ok=True)             # keep only the allowed files
    manifest = {"id": pack_id, "source": f"https://github.com/{owner}/{repo}", "made": time.time(), "sent": False, **info}
    (base / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def add_local(root, path: str, look=None) -> dict:
    """v0.25: add your OWN effects / looks / stickers from this computer: a .zip, or one picture / gif / video / sound / preset.
    It goes through the same safe sorting as a GitHub repo (only allowed file types are copied, nothing is ever run).
    The "analysis" is rule-based: file type + words in the name decide the Library tab. HOW TO IMPROVE: let Forge look at
    a preview frame and name the effect."""
    src = Path(str(path or "").strip().strip('"'))
    if not src.is_file():
        raise ValueError("I could not find that file. Paste the full path of a .zip or a single picture, gif, video or sound.")
    pack_id = "local__" + re.sub(r"[^A-Za-z0-9_-]", "_", src.stem)[:40]
    base = folder(root) / pack_id
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    try:
        if src.suffix.lower() == ".zip":
            info = scan_zip(src, base / "files", strip_top=False)
        else:
            ext = src.suffix.lower()
            if ext not in ALLOWED or ext in (".txt", ".md"):
                raise ValueError("That file type is not supported (only pictures, gifs, videos, sounds and small presets).")
            if src.stat().st_size > MAX_ONE:
                raise ValueError("That file is too big for a Library item.")
            (base / "files").mkdir()
            safe = re.sub(r"[^A-Za-z0-9._ -]", "_", src.name)[:150]
            shutil.copyfile(src, base / "files" / safe)
            kind = _kind(ext)
            tab = _theme(src.name, kind)
            info = {"items": [{"name": src.stem[:60], "rel": src.name, "file": safe, "kind": kind, "tab": tab, "bytes": src.stat().st_size,
                               "usable": kind in USABLE and USABLE[kind] != "x"}],
                    "counts": {tab: 1}, "skipped": {"code_or_other": 0, "too_big": 0, "unsafe_path": 0}, "license": ""}
    except zipfile.BadZipFile:
        shutil.rmtree(base, ignore_errors=True)
        raise ValueError("That zip file could not be opened.")
    except Exception:
        shutil.rmtree(base, ignore_errors=True)
        raise
    manifest = {"id": pack_id, "source": "your computer: " + src.name, "made": time.time(), "sent": False, **info}
    manifest["analysed"] = analyse_items(base / "files", manifest["items"], look)
    (base / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


TABS = ("looks", "filters", "effects", "transitions", "stickers", "text", "media")


def _frame_url(file: Path):
    """One picture of the item as a data: URL for the picture AI (a still is used as it is; a video/gif gives its middle frame)."""
    import base64
    import subprocess
    ext = file.suffix.lower()
    if ext in IMAGE and ext != ".gif":
        data = file.read_bytes()
        if len(data) > 4 * 1024 * 1024:
            return None
        return "data:image/" + ("jpeg" if ext in (".jpg", ".jpeg") else ext[1:]) + ";base64," + base64.b64encode(data).decode()
    if ext in VIDEO or ext == ".gif":
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(file), "-vf", "thumbnail,scale=320:-2", "-frames:v", "1",
                              "-f", "mjpeg", "-"], capture_output=True, timeout=60)
        return "data:image/jpeg;base64," + base64.b64encode(out.stdout).decode() if out.stdout else None
    return None


def analyse_items(folder: Path, items: list, look) -> int:
    """v0.25: ask the PICTURE AI (`look`) what each picture / gif / video is and which Library tab it belongs in.
    `look` is the local picture AI from assistant.looker (it runs on this PC; nothing is sent over the internet).
    With no picture AI (look is None) nothing changes and the rule-based sorting stays. Returns how many items were read.
    HOW TO IMPROVE: send several frames of a video, or ask for a licence/brand warning (logos, watermarks)."""
    if look is None:
        return 0
    done = 0
    system = "You sort visual effect files for a video editor Library. Reply with ONLY one line of JSON."
    question = ('What is this? Reply as {"name": "2-4 words", "tab": one of looks, filters, effects, transitions, stickers, text, media, '
                '"what": "one short sentence"}')
    for item in items[:12]:
        try:
            url = _frame_url(folder / item["file"])
            if not url:
                continue
            match = re.search(r"\{.*\}", str(look(system, question, url)), re.S)
            answer = json.loads(match.group()) if match else {}
        except Exception:                          # a failed look must never break adding the file
            continue
        if answer.get("tab") in TABS:
            item["tab"] = answer["tab"]
        name = re.sub(r"[^A-Za-z0-9 _-]", "", str(answer.get("name") or ""))[:40].strip()
        if name:
            item["name"] = name
        item["what"] = str(answer.get("what") or "")[:140]
        done += 1
    return done


def _read(root, pack_id: str):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "", pack_id)
    file = folder(root) / safe / "manifest.json"
    if not file.is_file():
        raise ValueError("Pack not found.")
    return file, json.loads(file.read_text(encoding="utf-8"))


def list_packs(root) -> list:
    out = []
    for f in sorted(folder(root).glob("*/manifest.json")):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
            out.append({k: m[k] for k in ("id", "source", "sent", "counts", "skipped", "license") if k in m} | {"items": len(m["items"])})
        except Exception:
            continue
    return out


def detail(root, pack_id: str) -> dict:
    return _read(root, pack_id)[1]


def send(root, pack_id: str, on: bool = True) -> dict:
    file, m = _read(root, pack_id)
    m["sent"] = bool(on)
    file.write_text(json.dumps(m, indent=1), encoding="utf-8")
    return m


def remove(root, pack_id: str) -> None:
    file, _ = _read(root, pack_id)
    shutil.rmtree(file.parent, ignore_errors=True)


def library_items(root) -> list:
    """What the editor Library gets: usable items of every pack that was sent. [{tab, path, name, pack}]"""
    out = []
    for f in sorted(folder(root).glob("*/manifest.json")):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not m.get("sent"):
            continue
        for it in m["items"]:
            tab = USABLE.get(it["kind"])
            if tab and not it["file"].lower().endswith(".svg"):      # the export cannot draw SVG pictures yet
                out.append({"tab": tab, "kind": it["kind"], "name": it["name"], "pack": m["id"],
                            "path": str(f.parent / "files" / it["file"])})
    return out[:800]
