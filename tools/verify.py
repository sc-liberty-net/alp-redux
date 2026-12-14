"""Build the site into a temporary folder, run every check on it (links, browser tests, layout audits, label case) and print one line per check; the build is copied over docs/ only when ALL CHECKS PASSED."""
import argparse
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["index.html", "principles/index.html", "theplan/index.html", "whitepaper/index.html",
         "massie/index.html", "404.html"]
# The Title Case label checker is a separate tool that lives outside this project; the step is skipped where it is not installed.
TITLE_CASE = Path.home() / ".claude" / "skills" / "title-case" / "scripts" / "check_labels.py"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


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
    record(name, ok, last, started, log, results)
    return ok


def record(name, ok, last, started, log, results):
    results.append((ok, name))
    print(f"{'ok  ' if ok else 'FAIL'}  {name:34} {time.time() - started:6.1f}s  {last[:90]}", flush=True)
    if not ok:
        print(f"      full output: {log}", flush=True)


class HiddenLabels(HTMLParser):
    """Collects the labels a screen reader hears but the page's own label checker never sees:
    every aria-label value, and the visually hidden text inside a button. Anything inside
    [data-titlecase="off"] is skipped, as the checker skips it."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []   # (tag, off, in_button, hidden_here)
        self.found = []   # (line, kind, text)
        self.buf = None   # text being gathered for the current hidden span in a button
        self.buf_depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        parent = self.stack[-1] if self.stack else ("", False, False, False)
        off = parent[1] or a.get("data-titlecase") == "off"
        in_button = parent[2] or tag == "button"
        hidden = "visually-hidden" in (a.get("class") or "").split()
        if not off and (a.get("aria-label") or "").strip():
            self.found.append((self.getpos()[0], "aria-label", a["aria-label"].strip()))
        if tag in VOID:
            return
        if self.buf is not None:
            self.buf_depth += 1
        elif hidden and in_button and not off:
            self.buf, self.buf_depth = [], 1
            self.buf_line = self.getpos()[0]
        self.stack.append((tag, off, in_button, hidden))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        while self.stack:
            t = self.stack.pop()[0]
            if self.buf is not None:
                self.buf_depth -= 1
                if self.buf_depth == 0:
                    text = " ".join("".join(self.buf).split())
                    if text:
                        self.found.append((self.buf_line, "hidden button text", text))
                    self.buf = None
            if t == tag:
                break

    def handle_data(self, data):
        if self.buf is not None:
            self.buf.append(data)


def hidden_label_step(docs, logs, results):
    """Judge aria-labels and hidden button text with the title-case skill's own rule (label_case)."""
    started = time.time()
    log = logs / "label-case-hidden-labels.log"
    spec = importlib.util.spec_from_file_location("check_labels", TITLE_CASE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    lines, bad = [], 0
    for page in PAGES:
        path = docs / page
        ignore = mod.read_ignore(mod.find_ignore(None, str(path)))
        p = HiddenLabels()
        p.feed(path.read_text(encoding="utf-8"))
        for line, kind, text in sorted(set(p.found)):
            fixed = mod.label_case(text)
            if fixed != text and text not in ignore:
                bad += 1
                lines.append(f"{page}:{line} {kind} {text!r} -> {fixed!r}")
    last = f"{bad} violation{'s' if bad != 1 else ''} in aria-labels & hidden button text"
    log.write_text("\n".join(lines + [last]) + "\n", encoding="utf-8")
    record("label case hidden labels", bad == 0, last, started, log, results)


def publish(site, docs):
    """Replace docs with the checked build, using the build's own swap (docs must be a build.py folder)."""
    if docs.exists() and any(docs.iterdir()) and not (docs / ".alp-build").exists():
        raise SystemExit(f"refusing to replace {docs}: it is not empty and was not made by build.py")
    sys.path.insert(0, str(ROOT))
    sys.dont_write_bytecode = True  # no __pycache__ left in the project root
    from build import swap_into_place
    docs.parent.mkdir(parents=True, exist_ok=True)
    stage = docs.parent / f".{docs.name}.verified"
    if stage.exists():
        shutil.rmtree(stage)
    shutil.copytree(site, stage)
    swap_into_place(stage, docs)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--docs", default=str(ROOT / "docs"),
                    help="folder that receives the build when every check passes (default: docs)")
    ap.add_argument("--logs", default=None, help="folder for the full output of each check (default: a temp folder)")
    ap.add_argument("--engines", nargs="*", default=["chromium", "firefox"], choices=["chromium", "firefox", "webkit"])
    ap.add_argument("--external", action="store_true", help="also request every outside link (slow, one at a time)")
    ap.add_argument("--no-build", action="store_true", help="check the --docs folder as it is, without rebuilding or copying")
    ap.add_argument("--quick", action="store_true", help="skip the slower layout audits (motion on, second engine)")
    a = ap.parse_args()

    docs = Path(a.docs).resolve()
    logs = Path(a.logs).resolve() if a.logs else Path(tempfile.gettempdir()) / "alp-verify"
    logs.mkdir(parents=True, exist_ok=True)
    results = []

    if a.no_build:
        site = docs
    else:
        # Build and check away from docs/, so a failing run never leaves an unchecked build where it is served.
        work = Path(tempfile.mkdtemp(prefix="alp-verify-"))
        site = work / "site"
        if not run("build", ["build.py", "--out", site], logs, results):
            print(f"\nthe build failed, so nothing else was checked; {docs} was not touched")
            shutil.rmtree(work, ignore_errors=True)
            return 1
    run("links", ["tools/check.py", "--docs", site] + (["--external"] if a.external else []), logs, results)
    run("browser tests", ["tests/run.py", "--docs", site, "--quiet", "--engines"] + a.engines, logs, results)
    run("layout audit", ["tools/audit.py", "--docs", site], logs, results)
    if not a.quick:
        run("layout audit motion on", ["tools/audit.py", "--docs", site, "--motion"], logs, results)
        for engine in a.engines[1:]:
            run(f"layout audit {engine}", ["tools/audit.py", "--docs", site, "--engine", engine], logs, results)
    if TITLE_CASE.is_file():
        for page in PAGES:
            run(f"label case {page}", [TITLE_CASE, site / page], logs, results, isolated=False)
        hidden_label_step(site, logs, results)
    else:
        print("skip  label case (checker not installed on this machine)")

    failed = [name for ok, name in results if not ok]
    print(f"\n{'FAILED: ' + ', '.join(failed) if failed else 'ALL CHECKS PASSED'} ({len(results)} checks; logs in {logs})")
    if a.no_build:
        print(f"checked {docs} as it was; nothing copied")
    elif failed:
        print(f"{docs} was NOT updated; the checked build is kept at {site}")
    else:
        publish(site, docs)
        shutil.rmtree(work, ignore_errors=True)
        print(f"copied the checked build over {docs}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
