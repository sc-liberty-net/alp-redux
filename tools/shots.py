"""Rebuild nothing, just photograph: every page as desktop tiles and a phone sheet, into one folder, for a visual review."""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = [("home", ""), ("principles", "principles/"), ("theplan", "theplan/"),
         ("whitepaper", "whitepaper/"), ("massie", "massie/"), ("404", "404.html")]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", help="folder to write the PNG files into")
    ap.add_argument("--docs", default=os.path.join(ROOT, "docs"))
    ap.add_argument("--pages", nargs="*", help="page names to include (default: all): " + ", ".join(n for n, _ in PAGES))
    ap.add_argument("--scheme", choices=["light", "dark"], default="light")
    ap.add_argument("--engine", choices=["chromium", "firefox", "webkit"], default="chromium")
    ap.add_argument("--only", choices=["desktop", "phone"], help="take just one of the two sets")
    ap.add_argument("--reduced-motion", action="store_true")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    shot = os.path.join(ROOT, "tools", "shot.py")
    failed = 0
    for name, target in PAGES:
        if a.pages and name not in a.pages:
            continue
        jobs = []
        tag = "" if a.scheme == "light" else "-dark"
        if a.only != "phone":
            jobs.append([os.path.join(a.out, "%s-d%s.png" % (name, tag)), "--width", "1280", "--height", "800", "--tiles", "1500"])
        if a.only != "desktop":
            jobs.append([os.path.join(a.out, "%s-m%s.png" % (name, tag)), "--width", "375", "--height", "812", "--mobile", "--sheet", "1700"])
        for job in jobs:
            cmd = [sys.executable, "-I", shot, target, job[0]] + job[1:] + ["--settle", "--scheme", a.scheme, "--engine", a.engine, "--docs", a.docs]
            if a.reduced_motion:
                cmd.append("--reduced-motion")
            done = subprocess.run(cmd, capture_output=True, text=True)
            sys.stdout.write(done.stdout)
            if done.returncode:
                failed += 1
                sys.stdout.write(done.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
