"""Build the site, then run every check on it (links, browser tests, layout audits, label case) and print one line per check."""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["index.html", "principles/index.html", "theplan/index.html", "whitepaper/index.html",
         "massie/index.html", "404.html"]
# The Title Case label checker is a separate tool that lives outside this project; the step is skipped where it is not installed.
TITLE_CASE = Path.home() / ".claude" / "skills" / "title-case" / "scripts" / "check_labels.py"


def run(name, cmd, logs, results, isolated=True):
    """Run one check, keep its full output in a log file, and record whether it passed."""
    log = logs / (name.replace(" ", "-").replace("/", "_") + ".log")
    started = time.time()
    head = [sys.executable, "-I"] if isolated else [sys.executable]
    done = subprocess.run(head + [str(c) for c in cmd], cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    log.write_text((done.stdout or "") + (("\n--- stderr ---\n" + done.stderr) if (done.stderr or "").strip() else ""),
                   encoding="utf-8")
    ok = done.returncode == 0
    last = ((done.stdout or "").strip().splitlines() or [""])[-1]
    results.append((ok, name))
    print(f"{'ok  ' if ok else 'FAIL'}  {name:34} {time.time() - started:6.1f}s  {last[:90]}", flush=True)
    if not ok:
        print(f"      full output: {log}", flush=True)
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--docs", default=str(ROOT / "docs"), help="folder to build into and check (default: docs)")
    ap.add_argument("--logs", default=None, help="folder for the full output of each check (default: a temp folder)")
    ap.add_argument("--engines", nargs="*", default=["chromium", "firefox"], choices=["chromium", "firefox", "webkit"])
    ap.add_argument("--external", action="store_true", help="also request every outside link (slow, one at a time)")
    ap.add_argument("--no-build", action="store_true", help="check the folder as it is, without rebuilding")
    ap.add_argument("--quick", action="store_true", help="skip the slower layout audits (motion on, second engine)")
    a = ap.parse_args()

    docs = Path(a.docs).resolve()
    logs = Path(a.logs).resolve() if a.logs else Path(tempfile.gettempdir()) / "alp-verify"
    logs.mkdir(parents=True, exist_ok=True)
    results = []

    if not a.no_build:
        if not run("build", ["build.py", "--out", docs], logs, results):
            print("\nthe build failed, so nothing else was checked")
            return 1
    run("links", ["tools/check.py", "--docs", docs] + (["--external"] if a.external else []), logs, results)
    run("browser tests", ["tests/run.py", "--docs", docs, "--quiet", "--engines"] + a.engines, logs, results)
    run("layout audit", ["tools/audit.py", "--docs", docs], logs, results)
    if not a.quick:
        run("layout audit motion on", ["tools/audit.py", "--docs", docs, "--motion"], logs, results)
        for engine in a.engines[1:]:
            run(f"layout audit {engine}", ["tools/audit.py", "--docs", docs, "--engine", engine], logs, results)
    if TITLE_CASE.is_file():
        for page in PAGES:
            run(f"label case {page}", [TITLE_CASE, docs / page], logs, results, isolated=False)
    else:
        print("skip  label case (checker not installed on this machine)")

    failed = [name for ok, name in results if not ok]
    print(f"\n{'FAILED: ' + ', '.join(failed) if failed else 'ALL CHECKS PASSED'} ({len(results)} checks; logs in {logs})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
