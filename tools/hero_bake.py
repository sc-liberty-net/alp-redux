"""Bake the home hero picture: the starry flag laid into the storm-sunrise photo as one image, plus two layers that move.

    python -I tools/hero_bake.py --flag <AdobeStock_1512658391.jpeg> --sunrise <wheat-storm.jpg> --out <folder>

Writes three PNGs into --out (keep it outside the repo, beside the other photo sources), then make the web copies
with tools/photos.py --src-derived <same folder>:
  hero-baked.png        the sunrise with the flag blended in (soft light at 0.85), sparkles painted out of the flag
  hero-flag-corner.png  the same picture, kept only where the flag is (fading out to the right): a layer that
                        sways a little over the baked picture, so the flag alone seems to move
  hero-sparkles.png     the flag photo's own sparkles on their own, transparent elsewhere, at the same framing
Why one baked picture: blending two full-size photos live made the browser redo the blend on every frame (measured
2026-12-17, about 11 frames a second without a graphics chip).
"""
import argparse
import os

import cv2
import numpy as np

SUNRISE_CROP = (0.269, 0, 1, 1)   # as wheat-storm in tools/photos.py: the sun sits under the gold bird
FLAG_SCALE = 1.06                 # the flag was drawn at scale(1.06) over the hero
FLAG_OPACITY = 0.85               # and at 0.85 in soft light
CORNER = (0.30, 0.50)             # the moving corner is solid to 30% of the width and gone by 50%
FRAME_Y = 0.496                   # the sunrise is framed at 50% 49.6% in the hero (--ph-pos)
VIEW = (1440, 592)                # the desktop hero the navy wash is laid out for


def split_sparkles(img):
    """Return (flag without sparkles, sparkles as BGRA)."""
    lum = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[:, :, 0]
    tophat = cv2.morphologyEx(lum, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
    _, mask = cv2.threshold(tophat, 38, 255, cv2.THRESH_BINARY)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    keep = np.zeros_like(mask)
    for i in range(1, n):   # small points only (the few large glows stay in the flag; lifted out they left rings)
        if 2 <= stats[i, cv2.CC_STAT_AREA] <= 900 and stats[i, cv2.CC_STAT_WIDTH] <= 40 and stats[i, cv2.CC_STAT_HEIGHT] <= 40:
            keep[lab == i] = 255
    grow = cv2.dilate(keep, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
    clean = cv2.inpaint(img, grow, 7, cv2.INPAINT_TELEA)
    soft = cv2.GaussianBlur(grow, (0, 0), 3).astype(np.float32) / 255
    lift = np.clip((img.astype(np.float32) - clean.astype(np.float32)).max(axis=2) / 120, 0, 1)
    alpha = (np.clip(soft * lift * 1.4, 0, 1) * 255).astype(np.uint8)
    return clean, np.dstack([img, alpha])


def place(img, w, h, fill):
    """Place img on a w x h canvas as it sat over the wide desktop hero: across the full width, centred on the
    sunrise's framing line, zoomed by FLAG_SCALE. Returns (canvas, coverage 0..1), coverage fading at the band's
    top and bottom so a tall phone hero shows no hard edge. fill is the canvas colour where the flag is absent."""
    ih, iw = img.shape[:2]
    f = w / iw * FLAG_SCALE
    big = cv2.resize(img, (round(iw * f), round(ih * f)), interpolation=cv2.INTER_AREA)
    bh, bw = big.shape[:2]
    cx, cy = w // 2, round(FRAME_Y * h)
    x0, y0 = cx - bw // 2, cy - bh // 2
    canvas = np.empty((h, w) + img.shape[2:], img.dtype); canvas[:] = fill
    cov = np.zeros((h, w), np.float32)
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0 = max(0, x0), max(0, y0)
    cw, ch = min(w - dx0, bw - sx0), min(h - dy0, bh - sy0)
    canvas[dy0:dy0 + ch, dx0:dx0 + cw] = big[sy0:sy0 + ch, sx0:sx0 + cw]
    yy = np.arange(bh, dtype=np.float32)
    edge = 0.08 * bh
    ramp = np.clip(np.minimum(yy, bh - 1 - yy) / edge, 0, 1)
    ramp = ramp * ramp * (3 - 2 * ramp)
    cov[dy0:dy0 + ch, dx0:dx0 + cw] = ramp[sy0:sy0 + ch, None]
    return canvas, cov


def desktop_wash(img):
    """Lay the desktop hero's navy wash into the picture (it used to be drawn in CSS, under the flag): the
    135-degree gradient from 45-photos.css, placed as a 1440 x 592 hero frames the picture at 50% 49.6%."""
    h, w = img.shape[:2]
    f = VIEW[0] / w
    vh = VIEW[1] / f                                     # the hero's height in picture pixels
    top = (h - vh) * FRAME_Y
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    vx, vy = xx * f, (yy - top) * f                      # picture pixels -> hero pixels
    c = np.cos(np.pi / 4)
    length = VIEW[0] * c + VIEW[1] * c
    p = ((vx - VIEW[0] / 2) * c + (vy - VIEW[1] / 2) * c) / length + 0.5
    a = np.interp(p, [0, .42, .68, .86, 1], [.9, .66, .16, 0, 0]).astype(np.float32)[:, :, None]
    navy = np.array([52, 22, 0], np.float32) / 255      # rgb(0 22 52), in OpenCV's blue-green-red order
    return img * (1 - a) + navy * a


def soft_light(base, top):
    """The W3C soft-light blend, channels 0..1."""
    d = np.where(base <= 0.25, ((16 * base - 12) * base + 4) * base, np.sqrt(base))
    return np.where(top <= 0.5, base - (1 - 2 * top) * base * (1 - base), base + (2 * top - 1) * (d - base))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--flag", required=True)
    ap.add_argument("--sunrise", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    sun = cv2.imread(a.sunrise)
    sh, sw = sun.shape[:2]
    l, t, r, b = SUNRISE_CROP
    sun = sun[round(t * sh):round(b * sh), round(l * sw):round(r * sw)]
    h, w = sun.shape[:2]

    flag, sparkles = split_sparkles(cv2.imread(a.flag))
    flag, cov = place(flag, w, h, 128)
    sparkles, _ = place(sparkles, w, h, 0)

    base = desktop_wash(sun.astype(np.float32) / 255)
    top = flag.astype(np.float32) / 255
    baked = base + (soft_light(base, top) - base) * FLAG_OPACITY * cov[:, :, None]
    baked = (np.clip(baked, 0, 1) * 255).round().astype(np.uint8)
    cv2.imwrite(os.path.join(a.out, "hero-baked.png"), baked)

    x = np.linspace(0, 1, w, dtype=np.float32)
    fade = np.clip((CORNER[1] - x) / (CORNER[1] - CORNER[0]), 0, 1)
    fade = fade * fade * (3 - 2 * fade)                       # smooth, no visible edge
    alpha = np.repeat((fade * 255).astype(np.uint8)[None, :], h, axis=0)
    corner = np.dstack([baked, alpha])
    corner[alpha < 2, :3] = 0                 # blank the colour where nothing shows, so the file stays small
    # The sparkles keep their own colour around each point (black there would darken their edges when the picture
    # is shrunk); further out the colour is a heavy blur, which costs almost nothing to store.
    near = cv2.dilate((sparkles[:, :, 3] > 0).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) > 0
    sparkles[~near, :3] = cv2.GaussianBlur(sparkles[:, :, :3], (0, 0), 25)[~near]
    cv2.imwrite(os.path.join(a.out, "hero-flag-corner.png"), corner)
    cv2.imwrite(os.path.join(a.out, "hero-sparkles.png"), sparkles)
    print(f"wrote hero-baked, hero-flag-corner, hero-sparkles ({w}x{h}) to {a.out}")


if __name__ == "__main__":
    main()
