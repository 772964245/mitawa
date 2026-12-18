"""Run the same offline checks locally and on GitHub Actions."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import board


def check_page(path):
    html = path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    if not scripts or re.search(r"__(VERSION|CONFIG|BOARD|LAYOUT|NAV|\([\w./-]+\))__", html):
        raise ValueError(f"Incomplete page: {path.name}")
    for script in scripts:
        subprocess.run(["node", "--check"], input=script, text=True, check=True)


def check_browser(path, executable):
    page = path.read_text(encoding="utf-8")
    probe = Path("tests/test_canvas_browser.js").read_text(encoding="utf-8")
    test_page = path.with_name("browser-test.html")
    test_page.write_text(page.replace("</body>", "<script>" + probe + "</script></body>"),
                         encoding="utf-8")
    args = [executable, "--headless", "--no-first-run", "--disable-background-networking",
            "--disable-sync", "--disable-extensions", "--disable-gpu", "--no-default-browser-check",
            "--window-size=1380,860", "--user-data-dir=" + str(path.parent / "profile"),
            "--dump-dom", test_page.as_uri()]
    dom = subprocess.check_output(args, timeout=45, encoding="utf-8", stderr=subprocess.PIPE)
    if 'data-smoke="passed"' not in dom:
        message = re.search(r'data-failure="([^"]*)"', dom)
        raise ValueError("Canvas browser test failed: " + (message[1] if message else "no result"))
    print("Canvas browser interactions passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", help="Run the canvas smoke test in this Chrome executable")
    options = parser.parse_args()
    os.chdir(Path(__file__).resolve().parent)
    for path in Path(".").rglob("*.py"):
        if not any(part.startswith(".") for part in path.parts):
            compile(path.read_bytes(), str(path), "exec")
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    if not suite.countTestCases() or not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit("Unit tests failed or missing")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        board.refresh(root, welcome=True)
        check_page(root / "index.html")
        env = dict(os.environ, HOME=tmp, TMPDIR=tmp, TEMP=tmp, TMP=tmp)
        demo = subprocess.check_output([sys.executable, "-B", "demo.py"], env=env, text=True)
        page = Path(demo.strip())
        check_page(page)
        if options.browser:
            check_browser(page, options.browser)
    print("Mitawa checks passed")


if __name__ == "__main__":
    main()
