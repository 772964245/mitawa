import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import install
from backend import distribution


class InstallTests(unittest.TestCase):
    def test_distribution_covers_runtime_sources(self):
        root = distribution.SOURCE
        frontend = root / "frontend"
        assets = {path.relative_to(frontend).as_posix() for path in frontend.rglob("*")
                  if path.suffix in (".js", ".css")}
        template = (frontend / "template.html").read_text(encoding="utf-8")
        self.assertCountEqual(re.findall(r"__\(([^)]+)\)__", template), assets)
        self.assertCountEqual(distribution.ASSETS, assets)
        for folder in ("backend", "examples"):
            for path in (root / folder).rglob("*.py"):
                self.assertIn(path.relative_to(root).as_posix(), install.FILES)
        self.assertFalse(any(name.startswith("tests/") for name in install.FILES))

    def test_install_rejects_symlinked_asset_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            source = home / "source"
            (source / "frontend").mkdir(parents=True)
            (source / "frontend/canvas").symlink_to(distribution.SOURCE / "frontend/canvas")
            with patch.object(install, "SOURCE", source), patch.object(
                    install, "FILES", ("frontend/canvas/ui.js",)):
                with self.assertRaisesRegex(ValueError, "local distribution file"):
                    install.install(home)
            self.assertFalse((home / ".agents/skills" / install.NAME).exists())

    def test_installed_adapter_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = install.install(Path(tmp))
            subprocess.run([sys.executable, "-B", "-c",
                            "import board, storage, workflow; "
                            "assert storage.connect is board.storage.connect; "
                            "assert workflow.change is board.workflow.change"],
                           cwd=target, check=True)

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
