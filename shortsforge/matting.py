"""
matting.py - removes the background behind a person, with no green screen.

WHY it exists:
    CapCut can cut a person out of an ordinary video. This does the same on your own PC.

HOW it works:
    1. A small neural network (PP-HumanSeg from the OpenCV model zoo, Apache 2.0, 6 MB) looks
       at each frame and says, for every pixel, how likely it is part of a person.
    2. That likelihood picture (the "matte") is sharpened and smoothed over time, so the edge
       does not flicker.
    3. The person is placed over the new background: see-through (for layers), blurred, or a
       plain colour.

HONEST LIMITS:
    - v0.20: when no person is found, the main subject (animal, product, logo) is cut out with a plain-background
    key or GrabCut (see subject_matte).
  - The model was made for people near the camera (talking, streaming). Small or far people,
      hands holding things, and hair edges are less accurate. It only knows PEOPLE.
    - It runs on the processor: roughly 10 to 30 frames per second.

HOW TO IMPROVE:
    - A bigger matting model (for example MODNet) for cleaner hair.
    - Run it on the graphics card.
"""

import subprocess
from pathlib import Path

import numpy as np

from . import ingest, paths

MODEL_NAME = "pphumanseg.onnx"
SIDE = 192                      # the model looks at 192 x 192 pictures
SMOOTH = 0.35                   # how much of the previous matte is kept (stops flicker)
BACKGROUNDS = ("blur", "black", "white", "green", "transparent")
COLOURS = {"black": (0, 0, 0), "white": (255, 255, 255), "green": (0, 255, 0)}
MAX_SECONDS = 180
_net = None


def available() -> bool:
    return paths.model_file(MODEL_NAME) is not None


def _load():
    global _net
    if _net is None:
        import cv2
        found = paths.model_file(MODEL_NAME)
        if found is None:
            raise ValueError("The background-removal model is missing. Install the newest app.")
        # Reading the bytes ourselves also works with non-English folder names on Windows.
        _net = cv2.dnn.readNetFromONNX(np.fromfile(str(found), np.uint8))
    return _net


def matte(rgb: np.ndarray) -> np.ndarray:
    """0..1 "is a person" value for every pixel of an RGB picture."""
    import cv2
    net = _load()
    small = cv2.resize(rgb, (SIDE, SIDE), interpolation=cv2.INTER_AREA).astype(np.float32)
    net.setInput(((small / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)[None])
    out = net.forward()[0]                      # two maps: background, person
    if out.min() < 0 or out.max() > 1:          # raw scores: turn them into likelihoods
        out = np.exp(out - out.max(axis=0))
        out /= out.sum(axis=0)
    full = cv2.resize(out[1], (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)
    # Push unsure values towards 0 or 1: firmer edges, less see-through haze.
    return np.clip((full - 0.2) / 0.6, 0.0, 1.0)


SALIENT_NAME = "u2netp.onnx"
_salient = None


def salient_matte(rgb: np.ndarray):
    """0..1 "main object" map from the small U2-Net network, or None when the model file is not installed.

    WHY: finds animals, birds, products and logos even on a busy background (GrabCut cannot).
    HOW: resize to 320 x 320, normalise like ImageNet, run the net, stretch the output to 0..1, resize back.
    HOW TO IMPROVE: use the bigger U2-Net or IS-Net for cleaner fur and feathers.
    """
    global _salient
    import cv2
    found = paths.model_file(SALIENT_NAME)
    if found is None:
        return None
    if _salient is None:
        _salient = cv2.dnn.readNetFromONNX(np.fromfile(str(found), np.uint8))
    h, w = rgb.shape[:2]
    x = cv2.resize(rgb, (320, 320), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    x = ((x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]).astype(np.float32)
    _salient.setInput(cv2.dnn.blobFromImage(x, 1.0, (320, 320), swapRB=False))
    out = _salient.forward()[0, 0]
    out = (out - out.min()) / (out.max() - out.min() + 1e-8)
    soft = cv2.GaussianBlur(cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR), (0, 0), 1.0)
    return np.clip((soft - 0.15) / 0.7, 0.0, 1.0)


def subject_matte(rgb: np.ndarray) -> np.ndarray:
    """0..1 "is the main thing" for pictures with NO person (an animal, a bird, a product, a logo).

    WHY: the person model only knows people. You asked for "the main subject" in general.
    HOW:
      1. If the edges of the picture are one plain colour (black, white, a studio wall), everything that is
         clearly different from that colour is the subject. Fast and clean.
      2. Otherwise OpenCV GrabCut guesses the subject: it assumes it sits in the middle and learns what the
         edge colours look like.
    Small holes are filled and the edge is softened a little. HOW TO IMPROVE: a salient-object network
    (U2-Net) would also handle busy backgrounds well.
    """
    import cv2
    net_matte = salient_matte(rgb)           # best choice when the model file is installed
    if net_matte is not None:
        return net_matte
    h, w = rgb.shape[:2]
    scale = min(1.0, 320 / max(h, w))
    small = cv2.resize(rgb, (max(8, int(w * scale)), max(8, int(h * scale))), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    m = max(2, int(min(sh, sw) * 0.04))
    edge = np.concatenate([small[:m].reshape(-1, 3), small[-m:].reshape(-1, 3),
                           small[:, :m].reshape(-1, 3), small[:, -m:].reshape(-1, 3)]).astype(np.float32)
    base = np.median(edge, axis=0)
    if float(np.mean(np.linalg.norm(edge - base, axis=1) < 28)) > 0.85:       # a plain background
        dist = np.linalg.norm(small.astype(np.float32) - base, axis=2)
        mask = np.clip((dist - 22.0) / 30.0, 0.0, 1.0)
    else:                                                                      # busy background: GrabCut
        gc = np.zeros((sh, sw), np.uint8)
        rect = (max(1, sw // 12), max(1, sh // 12), max(2, sw * 5 // 6), max(2, sh * 5 // 6))
        try:
            cv2.grabCut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR), gc, rect, np.zeros((1, 65)), np.zeros((1, 65)), 3, cv2.GC_INIT_WITH_RECT)
            mask = np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 1.0, 0.0).astype(np.float32)
        except cv2.error:
            mask = np.ones((sh, sw), np.float32)
    binary = (mask > 0.5).astype(np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))          # fill small holes
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary)
    if count > 2:                                                                          # drop tiny specks, keep real parts
        keep = [i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] >= 0.02 * sh * sw]
        binary = np.isin(labels, keep).astype(np.uint8) if keep else binary
    soft = cv2.GaussianBlur(binary.astype(np.float32), (0, 0), 1.2)
    return np.clip(cv2.resize(soft, (w, h), interpolation=cv2.INTER_LINEAR), 0.0, 1.0)


def auto_matte(rgb: np.ndarray, mode: str) -> np.ndarray:
    """mode "person" uses the person model, "subject" the general one."""
    return matte(rgb) if mode == "person" else subject_matte(rgb)


def compose(rgb: np.ndarray, alpha: np.ndarray, background: str) -> np.ndarray:
    """The new frame (RGBA when background is "transparent", otherwise RGB)."""
    import cv2
    if background == "transparent":
        return np.dstack([rgb, (alpha * 255).astype(np.uint8)])
    if background == "blur":
        h, w = rgb.shape[:2]
        tiny = cv2.resize(rgb, (max(8, w // 8), max(8, h // 8)), interpolation=cv2.INTER_AREA)
        behind = cv2.resize(cv2.GaussianBlur(tiny, (0, 0), 3), (w, h))
    else:
        behind = np.full_like(rgb, COLOURS[background])
    a = alpha[..., None]
    return (rgb * a + behind * (1 - a) + 0.5).astype(np.uint8)


def process(source, start: float, duration: float, out: Path, background: str,
            fps: int = 30, log=print) -> Path:
    """Write a copy of [start, start+duration] with the background replaced.

    out should end in .mkv. The sound is copied along.
    """
    if background not in BACKGROUNDS:
        raise ValueError("Unknown background.")
    if duration > MAX_SECONDS:
        raise ValueError("Background removal works on pieces up to 3 minutes.")
    try:
        _load()
        have_model = True
    except ValueError:                           # no person model installed: the general subject cut still works
        have_model = False
    info = ingest.probe(Path(source))
    scale = min(1.0, 1920 / max(info["width"], info["height"]))
    w, h = int(info["width"] * scale) // 2 * 2, int(info["height"] * scale) // 2 * 2
    still = Path(source).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
    head = (["-loop", "1", "-framerate", str(fps)] if still else ["-ss", f"{start:.3f}"])
    head += ["-t", f"{duration:.3f}", "-i", str(source)]
    reader = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-nostdin", *head, "-an", "-vf",
         f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    clear = background == "transparent"
    sound = not still and info["has_audio"]
    command = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt",
               "rgba" if clear else "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    if sound:
        command += ["-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(source),
                    "-map", "0:v", "-map", "1:a:0", "-c:a", "pcm_s16le"]
    # "transparent" needs a format that stores see-through pixels without loss.
    command += (["-c:v", "ffv1", "-pix_fmt", "yuva420p"] if clear else
                ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p"])
    writer = subprocess.Popen(command + [str(out)], stdin=subprocess.PIPE,
                              stderr=subprocess.DEVNULL)
    size, previous, count = w * h * 3, None, 0
    mode = None                                  # decided from the first picture: a person, or "something else"
    try:
        while True:
            raw = reader.stdout.read(size)
            if len(raw) < size:
                break
            rgb = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
            if mode is None:
                mode = "person" if have_model and float(matte(rgb).mean()) > 0.03 else "subject"
                log("Background removal: found a person." if mode == "person" else "Background removal: no person, using the main subject.")
            alpha = auto_matte(rgb, mode)
            if previous is not None:
                alpha = alpha * (1 - SMOOTH) + previous * SMOOTH
            previous = alpha
            writer.stdin.write(compose(rgb, alpha, background).tobytes())
            count += 1
            if count % (fps * 5) == 0:
                log(f"Removing the background: {count // fps} seconds done ...")
    finally:
        reader.kill()
        reader.wait()
        reader.stdout.close()
        writer.stdin.close()
        writer.wait()
    if not count or writer.returncode != 0:
        raise RuntimeError("Background removal could not read or write the video.")
    return out
