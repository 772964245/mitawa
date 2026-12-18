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


def check_browser(path, executable, outcomes):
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
    completed = re.search(r'data-completed="([a-z0-9,]+)"', dom)
    if completed:
        for section in completed[1].split(","):
            outcomes["Chrome:" + section] = ("pass", "Canvas · " + section)
    if 'data-smoke="passed"' not in dom:
        message = re.search(r'data-failure="([^"]*)"', dom)
        section = re.search(r'data-failed-section="([a-z0-9]+)"', dom)
        if section and message:
            outcomes["Chrome:" + section[1]] = ("fail", message[1])
        print("Canvas browser test failed:", message[1] if message else "no result", file=sys.stderr)
        return False
    if not completed or "Chrome:acceptance" not in outcomes:
        raise ValueError("Missing browser section receipts")
    print("Canvas browser interactions passed")
    return True


class Receipts(unittest.TextTestResult):
    """Report exact test IDs. Skips, expected failures and runner errors provide no pass."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.outcomes = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.outcomes[test.id()] = ("pass", "unittest · OK")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.outcomes[test.id()] = ("fail", err[0].__name__)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err and issubclass(err[0], test.failureException):
            self.outcomes[test.id()] = ("fail", err[0].__name__)


def checks(browser):
    os.chdir(Path(__file__).resolve().parent)
    for path in Path(".").rglob("*.py"):
        if not any(part.startswith(".") for part in path.parts):
            compile(path.read_bytes(), str(path), "exec")
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    result = unittest.TextTestRunner(verbosity=2, resultclass=Receipts).run(suite)
    if not result.testsRun or not result.wasSuccessful():
        return result.outcomes, False
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        board.refresh(root, welcome=True)
        check_page(root / "index.html")
        env = dict(os.environ, HOME=tmp, TMPDIR=tmp, TEMP=tmp, TMP=tmp)
        demo = subprocess.check_output([sys.executable, "-B", "demo.py"], env=env, text=True)
        page = Path(demo.strip())
        check_page(page)
        if browser:
            if not check_browser(page, browser, result.outcomes):
                return result.outcomes, False
            if not result.skipped:
                result.outcomes["ci:complete"] = ("pass", f"{result.testsRun} tests, node --check, Chrome")
    return result.outcomes, True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", help="Run the canvas smoke test in this Chrome executable")
    parser.add_argument("--regression", type=Path, help="Record mapped tests in this local self-test project")
    parser.add_argument("--workspace", help="Expected workspace ID for --regression")
    options = parser.parse_args()
    if bool(options.regression) != bool(options.workspace):
        parser.error("--regression and --workspace must be used together")
    ok = False

    def run():
        nonlocal ok
        outcomes, ok = checks(options.browser)
        return outcomes

    if options.regression:
        root = options.regression.resolve()
        if not (root / board.storage.NAME).is_file():
            parser.error("Expected an existing project")
        with board.storage.connect(root) as db:
            cfg = board.storage.project(db)
        if not cfg or len(cfg.get("repos", {})) != 1 or any(
                Path(r["path"]).expanduser().resolve() != Path(__file__).resolve().parent
                for r in cfg["repos"].values()):
            parser.error("Expected this Mitawa checkout")
        written = board.run_regression(root, options.workspace, run, keys=cfg.get("impact", {}).get("tests", {}))
        print("Recorded regression cases:", len(written))
    else:
        run()
    if not ok:
        raise SystemExit("Checks failed or missing")
    print("Mitawa checks passed")


if __name__ == "__main__":
    main()
