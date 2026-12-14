"""Make the site's photos: crop each source picture and write small and large WebP copies into assets/photos/.

The sources live outside the repo (the project owner's Adobe Stock folder and downloads from Wikimedia Commons);
PHOTOS below names each one, where it came from and its licence, so the credits can be checked.
Run:  python -I tools/photos.py --src-stock <Resources folder> --src-commons <downloads folder>
"""
import argparse
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "photos")
WIDTHS = (800, 1600)

# name: (folder key, file, crop as fractions (left, top, right, bottom) or None, credit)
PHOTOS = {
    "liberty-torch": ("commons", "liberty-torch.jpg", (0.052, 0.35, 0.97, 0.95),
                      "Jack Boucher, National Park Service (HAER), public domain"),
    "massie": ("commons", "massie-119.jpg", None, "U.S. House of Representatives, public domain"),
    "reno-2022": ("commons", "reno2022-mcardle.jpg", None, "Calvin Lu, CC BY-SA 4.0"),
    "reno-venue": ("commons", "reno-sparks.jpg", (0, 0.12, 1, 1), "Ken Lund, CC BY-SA 2.0"),
    "capitol": ("stock", "AdobeStock_165971483.jpeg", None, "Adobe Stock"),
    "capitol-cut": ("stock", "AdobeStock_540449857.png", None, "Adobe Stock"),
    "flag-dark": ("stock", "AdobeStock_37689462.jpeg", None, "Adobe Stock"),
    "flag-wave": ("stock", "AdobeStock_867778060.jpeg", None, "Adobe Stock"),
    "flag-glitter": ("stock", "AdobeStock_186946881.jpeg", None, "Adobe Stock"),
    "we-the-people": ("stock", "AdobeStock_32915193.jpeg", None, "Adobe Stock"),
    "declaration": ("stock", "AdobeStock_42650768.jpeg", None, "Adobe Stock"),
    "quill": ("stock", "AdobeStock_140866518.jpeg", None, "Adobe Stock"),
    "parchment": ("stock", "AdobeStock_96923054.jpeg", None, "Adobe Stock"),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src-stock", required=True)
    ap.add_argument("--src-commons", required=True)
    a = ap.parse_args()
    folders = {"stock": a.src_stock, "commons": a.src_commons}
    os.makedirs(OUT, exist_ok=True)
    for name, (key, fname, crop, _credit) in PHOTOS.items():
        src = os.path.join(folders[key], fname)
        if not os.path.exists(src):
            sys.exit(f"missing source for {name}: {src}")
        im = Image.open(src)
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        im = im.convert("RGBA" if has_alpha else "RGB")
        if crop:
            w, h = im.size
            im = im.crop((round(crop[0] * w), round(crop[1] * h), round(crop[2] * w), round(crop[3] * h)))
        for width in WIDTHS:
            copy = im.copy()
            if copy.width > width:
                copy = copy.resize((width, round(copy.height * width / copy.width)), Image.LANCZOS)
            path = os.path.join(OUT, f"{name}-{width}.webp")
            copy.save(path, "WEBP", quality=72 if width > 800 else 70, method=6)
            print(f"{os.path.relpath(path, ROOT)}  {copy.width}x{copy.height}  {os.path.getsize(path) // 1024} KB")


if __name__ == "__main__":
    main()
