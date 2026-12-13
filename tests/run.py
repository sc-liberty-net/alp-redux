"""Run every browser test file in this folder against the built site, in one or more browser engines."""
import argparse
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--docs", default=os.path.join(ROOT, "docs"), help="built site folder to test")
    ap.add_argument("--engines", nargs="*", default=["chromium", "firefox"], choices=["chromium", "firefox", "webkit"])
    ap.add_argument("--quiet", action="store_true", help="print only failures and the totals")
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(HERE, "test_*.py")))
    if not files:
        print("no test files found")
        return 1
    bad = 0
    for engine in a.engines:
        for f in files:
            done = subprocess.run([sys.executable, "-I", f, "--docs", a.docs, "--engine", engine],
                                  capture_output=True, text=True)
            lines = (done.stdout or "").rstrip().splitlines()
            if done.returncode:
                bad += 1
                print("\n".join(lines))
                if done.stderr.strip():
                    print(done.stderr.rstrip())
            elif a.quiet:
                print(lines[-1] if lines else "%s on %s: no output" % (os.path.basename(f), engine))
            else:
                print("\n".join(lines))
    print("\n%s: %d of %d test runs failed" % ("FAILED" if bad else "ALL PASSED", bad, len(files) * len(a.engines)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
