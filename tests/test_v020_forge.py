"""v0.20: the assistant can reach the new editor features (rows, flip, enhance, remove background, emoji stickers).
Why: every button must also work by talking to Forge. How: call timeline_ops directly (the assistant only wraps these)."""
import pytest
from shortsforge import timeline_ops as t, editor


import subprocess


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    """Real tiny files, because the editor checks that sources exist."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=25:duration=6",
                    "-pix_fmt", "yuv420p", str(tmp_path / "a.mp4")], check=True)
    from PIL import Image
    Image.new("RGB", (20, 20), "red").save(tmp_path / "p.png")
    monkeypatch.chdir(tmp_path)


def base():
    tl = t.empty()
    tl["segments"] = [{"source": str(__import__("pathlib").Path("a.mp4").resolve()), "start": 0, "end": 5}]
    tl["tracks"] = [{"id": "main", "name": "clip", "locked": False, "hidden": False, "muted": False, "volume": 1.0, "layer": 0}]
    return tl


def test_rows_lock_hide_mute():
    tl = t.add_row(base(), "Music")
    tl = t.set_row(tl, "music", locked=True, hidden=True, muted=True)
    row = tl["tracks"][-1]
    assert row["locked"] and row["hidden"] and row["muted"]
    with pytest.raises(ValueError):
        t.set_row(tl, "nope", locked=True)


def test_flip_piece_and_enhance():
    tl = t.flip(base(), "piece", 1, reverse=True, mirror=True, rotate=360)
    seg = tl["segments"][0]
    assert seg["reverse"] and seg["mirror"] and seg["rotate"] == 0      # 360 degrees is a full turn = 0
    tl = t.enhance(tl, "piece", 1, stabilize=True, quality=True, denoise=True, voice=True)
    assert all(tl["segments"][0][k] for k in ("stabilize", "enhance", "denoise", "voice"))
    assert editor.clean(tl)["segments"][0]["stabilize"] is True


def test_emoji_overlay_and_remove_bg():
    tl = t.add_overlay(base(), "emoji:\U0001F525", start=0, end=2)
    assert tl["overlays"][0]["kind"] == "sticker"
    tl = t.add_overlay(tl, str(__import__("pathlib").Path("p.png").resolve()), start=0, end=2, kind="image")
    tl = t.remove_background(tl, 2)
    assert tl["overlays"][1]["remove_bg"] and not tl["overlays"][0].get("remove_bg")
    assert "rows" in t.describe(tl)
