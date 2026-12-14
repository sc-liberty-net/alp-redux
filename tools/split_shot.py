"""Cut a tall full-page screenshot into slices short enough to view: <name>-0.png, <name>-1.png, ...

Run:  python -I tools/split_shot.py <screenshot.png> <slice height in px>
Prints how many slices it wrote.
"""
import sys

from PIL import Image


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, h = sys.argv[1], int(sys.argv[2])
    im = Image.open(src)
    n = 0
    for y in range(0, im.height, h):
        im.crop((0, y, im.width, min(im.height, y + h))).save(src.replace(".png", f"-{n}.png"))
        n += 1
    print(n)


if __name__ == "__main__":
    main()
