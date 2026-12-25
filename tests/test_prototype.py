"""Contract checks use Python and, when available, Node's built-ins only."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/mitawa/scripts/check_prototype.cjs"


class PrototypeTests(unittest.TestCase):
    def test_browser_isolation_and_evidence(self):
        self.assertTrue(SCRIPT.is_file(), "Missing prototype harness")
        source = SCRIPT.read_text()
        for guard in ("offline: true", "serviceWorkers: 'block'", "route.abort(", "default-src 'none'",
                      "context.route(", "page.screenshot(", "scrollWidth", "boundingBox(",
                      "visualReview", "sha256", "result.json"):
            self.assertIn(guard, source)
        for unsafe in ("eval(", "new Function(", "child_process", "file://", "bypassCSP"):
            self.assertNotIn(unsafe, source)

    def test_contract_rejects_missing_or_unsafe_evidence(self):
        self.assertTrue(SCRIPT.is_file(), "Missing prototype harness")
        if not shutil.which("node"):
            # Keep the Python-only CI usable without a browser toolchain.
            self.assertIn("validateContract(", SCRIPT.read_text())
            return
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            html, png, contract = [root / name for name in ("page.html", "ref.png", "contract.json")]
            html.write_text("<h1>Test</h1>")
            png.write_bytes(base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="))
            a = [{"click": "#a"}, {"visible": "#panel"}, {"absent": "#old"}]
            b = [{"click": "#b"}, {"text": "#title", "includes": "Demo"}, {"value": "#id", "equals": "1"}]
            base = dict(htmlSha256=hashlib.sha256(html.read_bytes()).hexdigest(),
                        referenceSha256=hashlib.sha256(png.read_bytes()).hexdigest(),
                        viewports=[[1200, 800], [390, 844]],
                        layout=[dict(selector="#title", box=[0, 0, 1, 1], tolerance=0)],
                        branches=[a, b])

            def run(**patch):
                contract.write_text(json.dumps(dict(base, **patch)))
                return subprocess.run(["node", SCRIPT, html, png, contract, "--validate"],
                                      capture_output=True, timeout=5)

            ok = run()
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertEqual(json.loads(ok.stdout)["automated"], "not-run")
            for patch in (dict(htmlSha256="0" * 64), dict(referenceSha256="0" * 64),
                          dict(viewports=[[1024, 800], [1200, 800]]), dict(layout=[]),
                          dict(layout=[dict(selector="img", box=[0, 0, 1, 1], tolerance=999)]),
                          dict(branches=[a, a]), dict(branches=[a, b[:1]]),
                          dict(branches=[a, [{"click": "#b"}, {"script": "1"}]]),
                          dict(url="https://invalid.invalid/"), dict(branches=[b, [{"click": "file:///x"}, a[1]]])):
                with self.subTest(patch=patch):
                    self.assertNotEqual(run(**patch).returncode, 0)
