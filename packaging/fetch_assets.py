"""
fetch_assets.py - downloads the things the app carries inside it: ffmpeg, the speech model and
the AI engine (llama.cpp).

WHY it exists:
    The standalone app must work with NOTHING installed. So the build downloads ffmpeg.exe /
    ffprobe.exe and the Whisper speech model once, and puts them in packaging/assets/. The build
    script then copies them next to ShortsForge.exe (folders bin/ and models/).

HOW it works:
    - ffmpeg: a ready-made Windows build (with libx264 and subtitles support) from the
      BtbN/FFmpeg-Builds project on GitHub (a zip file). We take only ffmpeg.exe + ffprobe.exe.
    - AI engine: llama-server from llama.cpp (Vulkan build, pinned version, checksum checked).
      The AI MODEL itself is not bundled; the app downloads it when you ask (see localai.py).
    - model: the converted "faster-whisper" model from Hugging Face (Systran/faster-whisper-<size>).
    Use `--no-model` to skip the model (the app then downloads it on first use, ~460 MB for small).
    Use `--ffmpeg-zip path` if you already downloaded an ffmpeg zip yourself.

LICENSES: llama.cpp is MIT licensed. FFmpeg is GPL when built with libx264. Shipping it inside your app is allowed, but if
    you SHARE the app with others you must also make the ffmpeg source/licence available
    (link to https://ffmpeg.org and keep the licence files). Whisper models are MIT licensed.

HOW TO IMPROVE:
    - Pin exact versions + check SHA256 so builds are repeatable.
    - Offer a smaller LGPL ffmpeg build + hardware (NVENC) encoders.
"""

import argparse
import hashlib
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"
# The 8.1 release branch (only bug fixes), not "master": a newer master once broke exports without
# any change on our side. When you move to a newer branch, run all the tests with that version first.
FFMPEG_URL = ("https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
              "ffmpeg-n8.1-latest-win64-gpl-8.1.zip")


def get_ffmpeg(local_zip=None) -> None:
    """Put ffmpeg.exe and ffprobe.exe into assets/bin."""
    bin_dir = ASSETS / "bin"
    if (bin_dir / "ffmpeg.exe").exists() and (bin_dir / "ffprobe.exe").exists():
        print("ffmpeg already present, skipping.")
        return
    bin_dir.mkdir(parents=True, exist_ok=True)
    archive = Path(local_zip) if local_zip else ASSETS / "ffmpeg.zip"
    if not local_zip:
        print(f"Downloading ffmpeg from {FFMPEG_URL} ...")
        urllib.request.urlretrieve(FFMPEG_URL, archive)
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            base = Path(name).name
            if base in ("ffmpeg.exe", "ffprobe.exe"):          # ignore everything else
                with bundle.open(name) as src, open(bin_dir / base, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    if not local_zip:
        archive.unlink(missing_ok=True)
    print("ffmpeg ready:", sorted(p.name for p in bin_dir.iterdir()))

# Pinned engine version. To update: change all three together.
LLAMA_TAG = "b12600"
LLAMA_URL = ("https://github.com/ggml-org/llama.cpp/releases/download/"
             f"{LLAMA_TAG}/llama-{LLAMA_TAG}-bin-win-vulkan-x64.zip")
LLAMA_SHA256 = "cca8bf28bf4193d0b7d674e8498bec8c8b82fb8fbd09a97759b79f542d984906"


def get_engine() -> None:
    """Put llama-server.exe and its .dll files into assets/llama."""
    target = ASSETS / "llama"
    if (target / "llama-server.exe").exists():
        print("AI engine already present, skipping.")
        return
    archive = ASSETS / "llama.zip"
    print(f"Downloading AI engine from {LLAMA_URL} ...")
    urllib.request.urlretrieve(LLAMA_URL, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != LLAMA_SHA256:
        archive.unlink()
        raise SystemExit("The AI engine download failed its checksum. Stopping the build.")
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            base = Path(name).name
            # keep the server, the libraries it needs and licence files; skip the other tools
            if base == "llama-server.exe" or base.endswith(".dll") or base.upper().startswith("LICENSE"):
                with bundle.open(name) as src, open(target / base, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    archive.unlink()
    print("AI engine ready:", len(list(target.iterdir())), "files")


# Person cut-out model for "remove background" (PP-HumanSeg, Apache 2.0, from the OpenCV zoo).
SEG_URL = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
           "human_segmentation_pphumanseg/human_segmentation_pphumanseg_2023mar.onnx")
SEG_SHA256 = "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24"


def get_segmenter() -> None:
    target = ASSETS / "models" / "pphumanseg.onnx"
    if target.exists():
        print("Background-removal model already present, skipping.")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    print("Downloading the background-removal model (6 MB) ...")
    data = urllib.request.urlopen(SEG_URL, timeout=120).read()
    if hashlib.sha256(data).hexdigest() != SEG_SHA256:
        raise SystemExit("The background-removal model failed its checksum. Stopping the build.")
    target.write_bytes(data)


# General "main subject" cut-out model (U2-Net small, Apache 2.0, 4.6 MB): animals, birds, products, logos.
# WHY: the person model only knows people; this one finds the most eye-catching object of any kind.
SALIENT_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"
SALIENT_SHA256 = "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8"


def get_salient() -> None:
    target = ASSETS / "models" / "u2netp.onnx"
    if target.exists():
        print("Subject cut-out model already present, skipping.")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    print("Downloading the subject cut-out model (5 MB) ...")
    data = urllib.request.urlopen(SALIENT_URL, timeout=120).read()
    if hashlib.sha256(data).hexdigest() != SALIENT_SHA256:
        raise SystemExit("The subject cut-out model failed its checksum. Stopping the build.")
    target.write_bytes(data)


def get_model(size: str) -> None:
    """Download the speech model into assets/models/<size>."""
    target = ASSETS / "models" / size
    if (target / "model.bin").exists():
        print(f"Model '{size}' already present, skipping.")
        return
    from huggingface_hub import snapshot_download      # installed with faster-whisper
    print(f"Downloading speech model '{size}' (this is a few hundred MB) ...")
    snapshot_download(repo_id=f"Systran/faster-whisper-{size}", local_dir=str(target))
    print("model ready:", target)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="small", help="tiny, base, small, medium (default small)")
    parser.add_argument("--no-model", action="store_true", help="do not bundle a speech model")
    parser.add_argument("--ffmpeg-zip", default=None, help="use this ffmpeg zip instead of downloading")
    args = parser.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    get_ffmpeg(args.ffmpeg_zip)
    get_engine()
    get_segmenter()
    get_salient()
    if not args.no_model:
        get_model(args.model)
    return 0


if __name__ == "__main__":
    sys.exit(main())
