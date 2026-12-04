"""
appicon.py - the app's picture (icon): the built-in one, or one you choose in Settings.

WHY it exists:
    You wanted to change the app icon yourself later with a picture you are allowed to use.
    Windows bakes the .exe icon in when the app is built, so a built program cannot change it.
    What we CAN change at any time: the picture shown in the app window/browser tab, and a desktop
    shortcut that uses your picture. This file does both.

HOW it works:
    - The built-in icon is static/icon.png (drawn by packaging/make_icon.py, no watermark).
    - save_custom(out_dir, bytes) checks it is a real picture, cuts it to a square, saves
      <out_dir>/_icon/icon.png (512 px) and icon.ico (several sizes).
    - current_png() says which file the page should show.
    - make_shortcut() (Windows only) writes a desktop shortcut that uses your icon.ico.

HOW TO IMPROVE:
    - A real tray icon, or changing the taskbar icon of a running window.
    - Let the user crop the picture before saving.
"""
import io
import sys
from pathlib import Path

STATIC = Path(__file__).parent / "static"
MAX_BYTES = 12 * 1024 * 1024


def _folder(out_dir) -> Path:
    return Path(out_dir) / "_icon"


def current_png(out_dir) -> Path:
    """The custom picture when there is one, else the built-in one."""
    mine = _folder(out_dir) / "icon.png"
    return mine if mine.is_file() else STATIC / "icon.png"


def is_custom(out_dir) -> bool:
    return (_folder(out_dir) / "icon.png").is_file()


def save_custom(out_dir, data: bytes) -> dict:
    """Turn the picture you chose into the app icon (PNG + ICO). Raises ValueError for a bad picture."""
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Choose a picture smaller than 12 MB.")
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:                                  # noqa: BLE001
        raise ValueError("That file is not a picture the app can read (use PNG, JPG or WEBP).") from exc
    img = img.convert("RGBA")
    side = min(img.size)                                      # cut the middle square
    left, top = (img.width - side) // 2, (img.height - side) // 2
    img = img.crop((left, top, left + side, top + side)).resize((512, 512), Image.LANCZOS)
    folder = _folder(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    img.save(folder / "icon.png")
    img.save(folder / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return {"custom": True}


def reset(out_dir) -> dict:
    """Go back to the built-in icon."""
    for name in ("icon.png", "icon.ico"):
        try:
            (_folder(out_dir) / name).unlink()
        except OSError:
            pass
    return {"custom": False}


def make_shortcut(out_dir) -> dict:
    """Desktop shortcut that starts this app with the chosen icon (Windows only)."""
    if sys.platform != "win32":
        raise ValueError("Desktop shortcuts with an icon are made on Windows only.")
    import subprocess
    ico = _folder(out_dir) / "icon.ico"
    if not ico.is_file():
        raise ValueError("Choose your own icon first.")
    exe = sys.executable if getattr(sys, "frozen", False) else sys.argv[0]
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut("
              "[IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'ShortsForge.lnk'));"
              f"$s.TargetPath='{exe}';$s.IconLocation='{ico}';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, timeout=30)
    return {"done": True}
