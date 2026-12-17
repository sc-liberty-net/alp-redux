"""Make the site's photos: crop each source picture and write small and large WebP copies into assets/photos/.

The sources live outside the repo (the project owner's Adobe Stock folder and downloads from Wikimedia Commons);
PHOTOS below names each one, where it came from and its licence, so the credits can be checked.
Run:  python -I tools/photos.py --src-stock <Resources folder> --src-commons <downloads folder>
      (--src-party and --src-convention for those pictures)
      add --only <name> to make one photo (then only its folder is needed)
"""
import argparse
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "photos")
WIDTHS = (800, 1600)

CONV_CREDIT = "The System Is Down (thesystemisdown.tv)"

# name: (folder key, file, crop, credit). crop is None, fractions (left, top, right, bottom),
# or (width / height, centre x as a fraction) for a full-height cut at that shape.
PHOTOS = {
    # Home hero: "Wheat Fields After a Storm, Ontario Oregon" from Wikimedia Commons, cut from the left so the sun
    # sits under the gold bird (chosen 2026-12-16).
    "wheat-storm": ("commons", "wheat-storm.jpg", (0.269, 0, 1, 1), "ItsWolfeh, CC BY-SA 3.0"),
    # The cutout is massie-119.jpg with the studio backdrop removed (OpenCV GrabCut seeded around the head so the hair is kept whole; v2, 2026-12-16), so the poster
    # stripes show behind him.
    "massie": ("commons", "massie-119-cut-v2.png", None, "U.S. House of Representatives, public domain"),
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
    # The party's own pictures, saved from americanlibertyparty.com.
    "america-first-flag": ("party", "america-first-flag.webp", None, "americanlibertyparty.com"),
    "lady-justice": ("party", "lady-justice.webp", None, "americanlibertyparty.com"),
    "freedom-eagle": ("party", "freedom-eagle.webp", None, "americanlibertyparty.com"),
    # Convention photos for the Operational Head-Start background wash on So What's The Plan?, supplied by
    # the project owner; most carry the thesystemisdown.tv mark.
    # Clean copies (no watermark) of The System Is Down's 2022 convention photos, used as step washes.
    "caucus-vote-yes": ("convention", "caucus-vote-yes.jpg", None, CONV_CREDIT),
    "caucus-stage": ("convention", "caucus-stage.jpg", None, CONV_CREDIT),
    "caucus-floor-vote": ("convention", "caucus-floor-vote.jpg", None, CONV_CREDIT),
    # Home page plan tiles (chosen 2026-12-17): the 2024 convention stage from the owner's own convention folder,
    # and three Adobe Stock photos licensed that day.
    "plan-stage": ("lpn", "2024 LPN Convention/LP_DC_9.PNG", None, "2024 Libertarian National Convention"),
    "rally-flag": ("stock", "AdobeStock_129846495.jpeg", None, "Adobe Stock"),
    "el-paso-dusk": ("stock", "AdobeStock_306572578.jpeg", None, "Adobe Stock"),
    "chess-dark": ("stock", "AdobeStock_444683235.jpeg", None, "Adobe Stock"),
    # The home hero (2026-12-17): the sunrise with the Adobe Stock starry flag baked in, the flag corner alone (it
    # sways) and the flag photo's sparkles alone (they twinkle). Made by tools/hero_bake.py.
    "hero-baked": ("derived", "hero-baked.png", None, "ItsWolfeh, CC BY-SA 3.0, with Adobe Stock"),
    "hero-flag-corner": ("derived", "hero-flag-corner.png", None, "ItsWolfeh, CC BY-SA 3.0, with Adobe Stock"),
    "hero-sparkles": ("derived", "hero-sparkles.png", None, "Adobe Stock"),
}

# Photos mirrored left to right before cropping.
FLIP = {"chess-dark"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src-stock")
    ap.add_argument("--src-commons")
    ap.add_argument("--src-party", help="pictures saved from americanlibertyparty.com")
    ap.add_argument("--src-convention", help="the 2022 convention photos for the plan washes")
    ap.add_argument("--src-lpn", help="the owner's LP Graphics folder (holds the 2024 and 2026 convention folders)")
    ap.add_argument("--src-derived", help="pictures made by tools/hero_bake.py")
    ap.add_argument("--only", action="append", help="make only this photo (repeatable)")
    a = ap.parse_args()
    folders = {"stock": a.src_stock, "commons": a.src_commons, "party": a.src_party, "convention": a.src_convention,
               "lpn": a.src_lpn, "derived": a.src_derived}
    os.makedirs(OUT, exist_ok=True)
    for name, (key, fname, crop, _credit) in PHOTOS.items():
        if a.only and name not in a.only:
            continue
        if not folders[key]:
            sys.exit(f"{name} needs --src-{key}")
        src = os.path.join(folders[key], fname)
        if not os.path.exists(src):
            sys.exit(f"missing source for {name}: {src}")
        im = Image.open(src)
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        im = im.convert("RGBA" if has_alpha else "RGB")
        if name in FLIP:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if crop and len(crop) == 2:
            w, h = im.size
            cw = min(w, round(h * crop[0]))
            left = min(max(0, round(crop[1] * w - cw / 2)), w - cw)
            im = im.crop((left, 0, left + cw, h))
        elif crop:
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
