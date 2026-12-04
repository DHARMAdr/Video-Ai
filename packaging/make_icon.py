"""
make_icon.py - draws the ShortsForge app icon from code (vector SVG -> PNG + ICO). No photo is used.

WHY it exists:
    The icon you showed (a dark rounded square with a collage of a camera, clapperboard, film strip,
    scissors, play button, sliders, photos and sparkles) came from an image tool and carried its small
    watermark star. This script redraws the same idea as clean vector shapes, so it is sharp at every
    size and has NO watermark. It is original artwork drawn here, not a copy of the picture's pixels.

HOW it works:
    1. build_svg() writes one SVG string: background, glow, then each object (photo, film, clapperboard,
       cameras, play disc, scissors, sliders, sparkles) as simple shapes with gradients.
    2. rsvg-convert (or PIL as a fallback is NOT used for SVG) turns it into icon.png (1024 px).
    3. Pillow shrinks the PNG into icon.ico with the Windows sizes (16...256).
    Run:  python packaging/make_icon.py        (needs rsvg-convert and Pillow)
    The result files (icon.svg, icon.png, icon.ico) are committed, so the build does not need this script.

HOW TO IMPROVE:
    - Add more small details (lens reflections, film perforations) in build_svg().
    - Change the colours in PALETTE to try another mood.
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# the colours of the glow and the objects
PALETTE = {"purple": "#8b5cf6", "blue": "#38bdf8", "orange": "#fb923c", "pink": "#f472b6", "dark": "#14121c"}


def sparkle(x, y, r, fill="#fff"):
    """A four-point star. (Different from the tool watermark: it is only part of the artwork.)"""
    k = r * 0.22
    return (f'<path d="M{x} {y-r} Q{x+k} {y-k} {x+r} {y} Q{x+k} {y+k} {x} {y+r} Q{x-k} {y+k} {x-r} {y} '
            f'Q{x-k} {y-k} {x} {y-r}Z" fill="{fill}"/>')


def build_svg() -> str:
    s = []
    a = s.append
    a('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024">')
    a('''<defs>
  <linearGradient id="rim" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#38bdf8"/><stop offset=".5" stop-color="#8b5cf6"/><stop offset="1" stop-color="#fb7185"/></linearGradient>
  <radialGradient id="bg" cx=".5" cy=".45" r=".7"><stop offset="0" stop-color="#2a2040"/><stop offset="1" stop-color="#0f0e17"/></radialGradient>
  <radialGradient id="burst" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fb923c" stop-opacity=".9"/><stop offset=".45" stop-color="#8b5cf6" stop-opacity=".5"/><stop offset="1" stop-color="#8b5cf6" stop-opacity="0"/></radialGradient>
  <linearGradient id="play" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#38bdf8"/><stop offset=".5" stop-color="#a3e635"/><stop offset="1" stop-color="#fb923c"/></linearGradient>
  <linearGradient id="photoA" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6d5dfc"/><stop offset="1" stop-color="#c084fc"/></linearGradient>
  <linearGradient id="photoB" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fb923c"/><stop offset="1" stop-color="#f472b6"/></linearGradient>
  <linearGradient id="film" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#38bdf8"/><stop offset="1" stop-color="#7c3aed"/></linearGradient>
  <linearGradient id="metal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4b4a5c"/><stop offset="1" stop-color="#1b1a24"/></linearGradient>
  <radialGradient id="lens" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#7dd3fc"/><stop offset=".35" stop-color="#1e3a5f"/><stop offset="1" stop-color="#050509"/></radialGradient>
  <filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="8" stdDeviation="8" flood-color="#000" flood-opacity=".55"/></filter>
  <filter id="blur"><feGaussianBlur stdDeviation="22"/></filter>
  <clipPath id="tile"><rect x="118" y="118" width="788" height="788" rx="190"/></clipPath>
</defs>''')
    # the dark rounded tile with a glowing rim
    a('<rect x="104" y="104" width="816" height="816" rx="200" fill="url(#rim)" opacity=".9"/>')
    a('<rect x="118" y="118" width="788" height="788" rx="190" fill="url(#bg)"/>')
    a('<g clip-path="url(#tile)">')
    a('<ellipse cx="512" cy="470" rx="330" ry="300" fill="url(#burst)"/>')
    # light streaks behind the objects
    for x, c, h in ((330, "#fb923c", 190), (400, "#a78bfa", 240), (620, "#c084fc", 260), (690, "#38bdf8", 200)):
        a(f'<rect x="{x}" y="{300 - h//3}" width="26" height="{h}" rx="13" fill="{c}" opacity=".85" transform="rotate({(x-512)/18:.1f} {x} 400)"/>')
    # photos (back left)
    a('<g filter="url(#soft)"><g transform="rotate(-14 280 300)"><rect x="196" y="236" width="170" height="150" rx="14" fill="url(#photoB)"/>'
      '<rect x="212" y="252" width="138" height="118" rx="8" fill="#241a3a"/><path d="M212 350 L262 290 L300 330 L322 308 L350 350Z" fill="#7c6cff"/><circle cx="322" cy="282" r="11" fill="#fde68a"/></g>')
    a('<g transform="rotate(6 330 270)"><rect x="262" y="196" width="170" height="150" rx="14" fill="url(#photoA)"/>'
      '<rect x="278" y="212" width="138" height="118" rx="8" fill="#1e1b4b"/><path d="M278 310 L330 250 L366 290 L388 268 L416 310Z" fill="#6366f1"/><circle cx="386" cy="240" r="11" fill="#fde68a"/></g></g>')
    # film strip curling across (right)
    a('<g filter="url(#soft)" transform="rotate(-30 650 330)"><rect x="470" y="290" width="400" height="92" rx="12" fill="url(#film)"/>')
    for i in range(11):
        a(f'<rect x="{486 + i*36}" y="298" width="18" height="12" rx="3" fill="#0f0e17"/><rect x="{486 + i*36}" y="362" width="18" height="12" rx="3" fill="#0f0e17"/>')
    for i in range(4):
        a(f'<rect x="{500 + i*92}" y="318" width="66" height="44" rx="6" fill="#0f0e17" opacity=".55"/>')
    a('</g>')
    # clapperboard
    a('<g filter="url(#soft)" transform="rotate(-8 640 330)"><rect x="520" y="310" width="230" height="150" rx="10" fill="url(#metal)"/>'
      '<g><rect x="516" y="262" width="240" height="46" rx="8" fill="#1b1a24"/>')
    for i in range(6):
        a(f'<path d="M{528 + i*40} 308 L{552 + i*40} 308 L{576 + i*40} 264 L{552 + i*40} 264Z" fill="#f4f4f5"/>')
    a('</g><rect x="540" y="340" width="190" height="10" rx="5" fill="#44425a"/><rect x="540" y="368" width="150" height="10" rx="5" fill="#44425a"/><rect x="540" y="396" width="170" height="10" rx="5" fill="#44425a"/></g>')
    # retro movie camera (left)
    a('<g filter="url(#soft)"><circle cx="352" cy="318" r="52" fill="url(#metal)"/><circle cx="352" cy="318" r="22" fill="#0b0a10" stroke="#8a88a0" stroke-width="6"/>'
      '<circle cx="470" cy="318" r="52" fill="url(#metal)"/><circle cx="470" cy="318" r="22" fill="#0b0a10" stroke="#8a88a0" stroke-width="6"/>'
      '<rect x="330" y="360" width="190" height="120" rx="16" fill="url(#metal)"/><rect x="252" y="396" width="120" height="100" rx="14" fill="#2a2938"/>'
      '<circle cx="312" cy="446" r="38" fill="url(#lens)" stroke="#8a88a0" stroke-width="6"/>'
      '<rect x="372" y="480" width="26" height="70" rx="6" fill="#2a2938"/></g>')
    # sliders panel (right)
    a('<g filter="url(#soft)"><rect x="724" y="500" width="200" height="130" rx="14" fill="#26243a" stroke="#4b4870" stroke-width="3"/>')
    for i, (c, x) in enumerate((("#fb7185", 780), ("#38bdf8", 840), ("#fb923c", 800), ("#a78bfa", 860))):
        y = 526 + i * 26
        a(f'<rect x="744" y="{y}" width="160" height="7" rx="3.5" fill="#4b4870"/><rect x="744" y="{y}" width="{x-744}" height="7" rx="3.5" fill="{c}"/><circle cx="{x}" cy="{y+3.5}" r="11" fill="{c}"/>')
    a('</g>')
    # audio wave panel (left)
    a('<g filter="url(#soft)"><rect x="150" y="500" width="190" height="96" rx="12" fill="#26243a" stroke="#4b4870" stroke-width="3"/>')
    import math
    for i in range(24):
        h = 8 + 34 * abs(math.sin(i * 0.9)) * (0.5 + 0.5 * math.sin(i * 0.3 + 1))
        a(f'<rect x="{166 + i*7}" y="{548 - h/2:.1f}" width="4" height="{h:.1f}" rx="2" fill="{"#38bdf8" if i % 3 else "#c084fc"}"/>')
    a('</g>')
    # DSLR camera (bottom right)
    a('<g filter="url(#soft)"><rect x="560" y="560" width="190" height="130" rx="20" fill="url(#metal)"/><rect x="600" y="536" width="80" height="34" rx="8" fill="#1b1a24"/>'
      '<circle cx="704" cy="636" r="82" fill="#0e0d14" stroke="#34324a" stroke-width="10"/><circle cx="704" cy="636" r="58" fill="url(#lens)"/>'
      '<circle cx="684" cy="616" r="12" fill="#fff" opacity=".5"/><circle cx="598" cy="590" r="10" fill="#fb923c"/></g>')
    # big lens (bottom left)
    a('<g filter="url(#soft)"><circle cx="340" cy="660" r="100" fill="#0e0d14" stroke="#34324a" stroke-width="12"/><circle cx="340" cy="660" r="72" fill="url(#lens)"/>'
      '<circle cx="312" cy="632" r="14" fill="#fff" opacity=".45"/></g>')
    # the big play disc in the middle
    a('<g filter="url(#soft)"><circle cx="520" cy="522" r="112" fill="#17151f" stroke="url(#rim)" stroke-width="10"/>'
      '<path d="M488 462 L488 582 L592 522Z" fill="url(#play)" stroke="url(#play)" stroke-width="12" stroke-linejoin="round"/></g>')
    # scissors
    a('<g filter="url(#soft)" transform="rotate(25 790 420)"><path d="M716 392 L866 440 L716 424Z" fill="#e2e8f0"/><path d="M716 488 L866 440 L716 456Z" fill="#94a3b8"/><circle cx="716" cy="440" r="9" fill="#475569"/>'
      '<circle cx="700" cy="384" r="24" fill="none" stroke="#fb7185" stroke-width="12"/><circle cx="700" cy="496" r="24" fill="none" stroke="#fb7185" stroke-width="12"/></g>')
    a('<g filter="url(#soft)" transform="rotate(-20 440 720)"><path d="M432 600 L452 770 L436 770Z" fill="#e2e8f0"/><path d="M448 600 L470 770 L452 770Z" fill="#94a3b8"/>'
      '<circle cx="410" cy="800" r="26" fill="none" stroke="#c084fc" stroke-width="12"/><circle cx="478" cy="806" r="26" fill="none" stroke="#c084fc" stroke-width="12"/></g>')
    # stacked layers (bottom right corner)
    a('<g filter="url(#soft)"><path d="M770 700 L860 676 L930 700 L840 728Z" fill="#7c3aed"/><path d="M770 678 L860 654 L930 678 L840 706Z" fill="#f472b6"/><path d="M770 656 L860 632 L930 656 L840 684Z" fill="#38bdf8"/></g>')
    # little video tile and trim frame
    a('<rect x="300" y="520" width="70" height="60" rx="10" fill="#4338ca"/><path d="M322 536 L322 566 L350 551Z" fill="#fff"/>')
    a('<rect x="455" y="720" width="96" height="62" rx="12" fill="#6d28d9" filter="url(#soft)"/><path d="M488 734 L488 768 L520 751Z" fill="#fff"/>')
    a('<circle cx="584" cy="772" r="30" fill="#15131d" stroke="#6b6a85" stroke-width="5"/><path d="M584 752 L584 772" stroke="#fff" stroke-width="5" stroke-linecap="round"/>')
    # sparkles and confetti
    for x, y, r, c in ((236, 210, 30, "#f0abfc"), (790, 250, 34, "#fde68a"), (880, 340, 22, "#fde68a"), (840, 760, 24, "#fde68a"),
                       (236, 760, 34, "#fde68a"), (200, 330, 18, "#7dd3fc"), (650, 170, 20, "#fff"), (470, 200, 18, "#fde68a")):
        a(sparkle(x, y, r, c))
    for x, y, c in ((760, 180, "#a78bfa"), (820, 210, "#f472b6"), (300, 820, "#38bdf8"), (700, 830, "#fb923c"), (880, 520, "#38bdf8")):
        a(f'<rect x="{x}" y="{y}" width="14" height="14" rx="3" fill="{c}"/>')
    a('</g>')
    a('</svg>')
    return "\n".join(s)


def main() -> int:
    svg = HERE / "icon.svg"
    svg.write_text(build_svg(), encoding="utf-8")
    png = HERE / "icon.png"
    tool = shutil.which("rsvg-convert")
    if not tool:
        print("rsvg-convert is needed to turn the SVG into a PNG.")
        return 1
    subprocess.run([tool, "-w", "1024", "-h", "1024", str(svg), "-o", str(png)], check=True)
    from PIL import Image
    img = Image.open(png).convert("RGBA")
    img.save(HERE / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Wrote icon.svg, icon.png and icon.ico in", HERE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
