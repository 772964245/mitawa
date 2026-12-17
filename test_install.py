import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import install


class InstallTests(unittest.TestCase):
    def test_mobile_preview_dimensions(self):
        import base64
        import xml.etree.ElementTree as ET
        import demo
        for index in range(4):
            src = demo.screen(index)
            root = ET.fromstring(base64.b64decode(src.split(",",1)[1]))
            self.assertEqual((root.get("width"),root.get("height")), ("390","844"))

    def test_isolated_install_and_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = install.install(home)
            self.assertEqual(target, home / ".agents" / "skills" / install.NAME)
            self.assertIn(f"name: {install.NAME}\n", (target / "SKILL.md").read_text())
            self.assertIn("allow_implicit_invocation: false", (target / "agents/openai.yaml").read_text())
            self.assertEqual({p.relative_to(target).as_posix() for p in target.rglob("*")
                              if p.is_file()}, set(install.FILES))
            with self.assertRaises(FileExistsError):
                install.install(home)
            out = subprocess.check_output(
                [sys.executable, "-B", str(target / "demo.py")], cwd=home, text=True,
                env={**os.environ, "TMPDIR": tmp, "TEMP": tmp, "TMP": tmp})
            html = Path(out.strip())
            self.assertTrue(html.is_file())
            summary = json.loads(subprocess.check_output(
                [sys.executable, "-I", "-B", str(target / "board.py"), str(html.parent), "summary"],
                cwd=home, text=True))
            self.assertFalse(list(html.parent.rglob("*.json")))
            self.assertEqual(summary["cases"]["read"]["status"], "fail")
