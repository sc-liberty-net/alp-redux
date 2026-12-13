"""Copy the icons this site uses out of the Phosphor icon set into content/partials/icon_<name>.svg.

    python -I tools/icons.py <path to @phosphor-icons/core package folder>

Phosphor is MIT licensed; its licence is copied to assets/img/LICENSE-Phosphor-Icons.txt.
Add a line to ICONS and run again to bring in another icon. Never draw icon paths by hand.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# token name (used as {{icon_<name>}}) -> (Phosphor weight, Phosphor icon name)
ICONS = {
    "arrow": ("bold", "arrow-right"),
    "arrow_left": ("bold", "arrow-left"),
    "arrow_up": ("bold", "arrow-up"),
    "arrow_down": ("bold", "arrow-down"),
    "arrow_up_right": ("bold", "arrow-up-right"),
    "external": ("bold", "arrow-square-out"),
    "close": ("bold", "x"),
    "menu": ("bold", "list"),
    "check": ("bold", "check"),
    "caret_down": ("bold", "caret-down"),
    "caret_right": ("bold", "caret-right"),
    "sun": ("regular", "sun"),
    "moon": ("regular", "moon"),
    "x": ("regular", "x-logo"),
    "instagram": ("regular", "instagram-logo"),
    "facebook": ("regular", "facebook-logo"),
    "pdf": ("regular", "file-pdf"),
    "file": ("regular", "file-text"),
    "play": ("fill", "play"),
    "pause": ("fill", "pause"),
    "star": ("fill", "star"),
    "cycle": ("bold", "arrows-clockwise"),
    "mail": ("regular", "envelope-simple"),
    "signpost": ("regular", "signpost"),
    "pin": ("regular", "map-pin"),
    "info": ("regular", "info"),
    "warning": ("regular", "warning-circle"),
    "path": ("regular", "path"),
    "compass": ("regular", "compass"),
    "quotes": ("fill", "quotes"),
    "scales": ("regular", "scales"),
    "flag": ("regular", "flag-banner"),
    "megaphone": ("regular", "megaphone-simple"),
    "link": ("bold", "link-simple"),
    "users": ("regular", "users-three"),
    "calendar": ("regular", "calendar-blank"),
    "coins": ("regular", "coins"),
    "lightning": ("regular", "lightning"),
    "cow": ("regular", "cow"),
    "cap": ("regular", "graduation-cap"),
    "house": ("regular", "house-line"),
    "eye": ("regular", "eye"),
    "cursor": ("regular", "cursor-click"),
    "tap": ("regular", "hand-tap"),
    "list": ("regular", "list-bullets"),
    "gavel": ("regular", "gavel"),
    "handshake": ("regular", "handshake"),
    "ballot": ("regular", "check-square-offset"),
    "bird": ("regular", "bird"),
    "torch": ("regular", "fire-simple"),
    "shield": ("regular", "shield-check"),
    "trend": ("regular", "trend-up"),
    "clock": ("regular", "clock-countdown"),
    "lock": ("regular", "lock-simple-open"),
}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    pkg = Path(sys.argv[1])
    out = ROOT / "content" / "partials"
    out.mkdir(parents=True, exist_ok=True)
    missing = []
    for name, (weight, icon) in sorted(ICONS.items()):
        suffix = "" if weight == "regular" else f"-{weight}"
        src = pkg / "assets" / weight / f"{icon}{suffix}.svg"
        if not src.is_file():
            missing.append(f"{name}: {src}")
            continue
        svg = src.read_text(encoding="utf-8").strip()
        inner = re.sub(r"^<svg[^>]*>|</svg>$", "", svg)
        if "<svg" in inner or not inner:
            missing.append(f"{name}: unexpected markup in {src.name}")
            continue
        (out / f"icon_{name}.svg").write_text(
            f'<svg class="icon" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true" focusable="false">{inner}</svg>\n',
            encoding="utf-8", newline="\n")
    licence = pkg / "LICENSE"
    if licence.is_file():
        dest = ROOT / "assets" / "img" / "LICENSE-Phosphor-Icons.txt"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(licence.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    if missing:
        print("MISSING")
        for m in missing:
            print("  -", m)
        sys.exit(1)
    print(f"{len(ICONS)} icons written to {out}")


if __name__ == "__main__":
    main()
