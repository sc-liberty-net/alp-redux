"""Make a numbered contact sheet of every picture in one or more folders, to choose photos for the site's sections.

Run:  python -I tools/contact_sheet.py <sheet.jpg> <folder> [more folders ...]
Writes the sheet, plus <sheet.jpg>.txt listing each number with its size and full path.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H, COLS = 320, 220, 6


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    out, dirs = sys.argv[1], sys.argv[2:]
    files = []
    for d in dirs:
        for f in sorted(os.listdir(d)):
            if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                files.append(os.path.join(d, f))
    rows = max(1, (len(files) + COLS - 1) // COLS)
    sheet = Image.new("RGB", (W * COLS, (H + 30) * rows), (30, 30, 30))
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 14)
    except OSError:
        font = ImageFont.load_default()
    lines = []
    for i, p in enumerate(files):
        try:
            im = Image.open(p).convert("RGB")
            size = im.size
            im.thumbnail((W - 6, H - 6))
            x, y = (i % COLS) * W, (i // COLS) * (H + 30)
            sheet.paste(im, (x + 3, y + 3))
            dr.text((x + 4, y + H + 4), f"{i} {os.path.basename(p)[:30]}", fill=(255, 255, 0), font=font)
            lines.append(f"{i}\t{size[0]}x{size[1]}\t{p}")
        except Exception as e:
            lines.append(f"{i}\tERR {e}\t{p}")
    sheet.save(out, quality=80)
    with open(out + ".txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
