"""house_cut.py - cuts the big renders from house_scene.py into the pictures the site serves.

    python3 tools/house_cut.py <folder with Mnight.png etc.> night dusk day

house-<m>.jpg         phone page   (middle 13.4 of the 40 units across)
house-<m>-wide.jpg    wide screens (all 40)
house-<m>-widget.jpg  Scriptable widget, smaller so it stays inside iOS's widget memory
Written to site/ and to the repo root (GitHub Pages serves the root; the workflow copies site/).
"""
import os
import sys
from PIL import Image, ImageFilter

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src, moments = sys.argv[1], sys.argv[2:]
for m in moments:
    im = Image.open(os.path.join(src, f"M{m}.png")).convert("RGB")
    w, h = im.size
    phone_w = round(w * 13.4 / 40)
    left = (w - phone_w) // 2
    out = {
        "": (im.crop((left, 0, left + phone_w, h)), 82),
        "-wide": (im.resize((2400, round(2400 * h / w)), Image.LANCZOS), 80),
        "-widget": (im.resize((1800, round(1800 * h / w)), Image.LANCZOS), 84),
    }
    for suffix, (pic, quality) in out.items():
        pic = pic.filter(ImageFilter.UnsharpMask(1.1, 45, 2))
        name = f"house-{m}{suffix}.jpg"
        for folder in ("site", ""):
            pic.save(os.path.join(REPO, folder, name), quality=quality, optimize=True, progressive=suffix != "-widget")
        print(name, pic.size, os.path.getsize(os.path.join(REPO, name)) // 1024, "KB")
