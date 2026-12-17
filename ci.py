"""Run the same offline checks locally and on the two hosted CI platforms."""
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
    if not scripts or re.search(r"__(VERSION|CONFIG|BOARD)__", html):
        raise ValueError(f"Incomplete page: {path.name}")
    for script in scripts:
        subprocess.run(["node", "--check"], input=script, text=True, check=True)


def main():
    os.chdir(Path(__file__).resolve().parent)
    for path in Path(".").rglob("*.py"):
        if not any(part.startswith(".") for part in path.parts):
            compile(path.read_bytes(), str(path), "exec")
    suite = unittest.defaultTestLoader.discover(".")
    if not suite.countTestCases() or not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit("Unit tests failed or missing")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        board.refresh(root, welcome=True)
        check_page(root / "index.html")
        env = dict(os.environ, HOME=tmp, TMPDIR=tmp, TEMP=tmp, TMP=tmp)
        demo = subprocess.check_output([sys.executable, "-B", "demo.py"], env=env, text=True)
        check_page(Path(demo.strip()))
    print("Mitawa checks passed")


if __name__ == "__main__":
    main()
