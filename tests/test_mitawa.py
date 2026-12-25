import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "mitawa"
sys.path.insert(0, str(SKILL / "scripts"))
import demo
import render


class TestWorkspace(unittest.TestCase):
    def test_outcomes(self):
        for name, result, retries in [
            ("repair", "AWAITING_HUMAN_ACCEPTANCE", 1),
            ("drift", "STALE_REINTEGRATE", 1),
            ("scope", "BLOCKED_SCOPE", 0),
            ("missing", "BLOCKED_NO_EVIDENCE", 0),
            ("stuck", "BLOCKED_RETRY_LIMIT", 2),
        ]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(demo.run(name, Path(tmp)), result)
                data = render.load(Path(tmp) / "task.json")
                self.assertEqual(data["repairs"], retries)
                self.assertEqual(data["state"], result)
                if name == "repair":
                    observations = [r["evidence"]["actual"]["reviews"]
                                    for r in data["history"] if "evidence" in r]
                    self.assertEqual(observations, [2, 1])

    def test_render_escapes_payload_and_keeps_checks_separate(self):
        project = render.load(SKILL / "assets/example.json")
        project["summary"] = "</script><script>unexpected()</script>"
        page = render.render(project, {"history": [{"state": "CHECK_PASSED"}]})
        self.assertNotIn(project["summary"], page)
        payload = json.loads(page.split('type="application/json">')[1].split("</script>")[0])
        self.assertEqual(payload["summary"], project["summary"])
        self.assertEqual(payload["checks"][0][3], "todo")
        self.assertNotIn("__ICONS__", page)

    def test_invalid_check_rejected(self):
        project = render.load(SKILL / "assets/example.json")
        project["checks"][0][3] = "unknown"
        with self.assertRaises(ValueError):
            render.render(project)

    def test_project_cannot_supply_executable_preview(self):
        project = render.load(SKILL / "assets/example.json")
        project["prototype"] = '<script>alert(1)</script>'
        project["prototypePath"] = "/missing.html"
        project["summary"] = "__PROTOTYPE__"
        page = render.render(project)
        self.assertNotIn("<iframe", page)
        self.assertNotIn(project["prototype"], page)
        self.assertIn("文案草稿", page)
        self.assertNotIn('class="phone"', page)
        self.assertNotIn("交互示意", page)
        self.assertIn("设计参考", page)

    def test_explicit_offline_prototype_is_isolated(self):
        import subprocess
        import html
        import re
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in.html", Path(tmp) / "out.html"
            code = """<!doctype html><html><body><button>试一下</button>
<script>document.querySelector('button').onclick=()=>document.title="__PAYLOAD__&";</script></body></html>"""
            src.write_text(code, encoding="utf-8")
            cmd = [sys.executable, str(SKILL / "scripts/render.py"),
                   str(SKILL / "assets/example.json"), str(dst), "--prototype", str(src)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            page = dst.read_text(encoding="utf-8")
            self.assertIn('sandbox="allow-scripts"', page)
            self.assertNotIn("allow-same-origin", page)
            self.assertNotIn(code, page)
            self.assertIn("frame-src 'none'", page)
            self.assertIn("#design", page)
            self.assertIn("宽屏查看", page)
            self.assertIn(code, html.unescape(re.search(r'srcdoc="([^"]*)"', page).group(1)))
            result = subprocess.run(cmd[:3] + [str(src)] + cmd[4:], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(src.read_text(encoding="utf-8"), code)

    def test_prototype_rejects_external_resources_and_navigation(self):
        project = render.load(SKILL / "assets/example.json")
        for remote in ['<script src="remote.js"></script>', '<img src="https://invalid.test/x">',
                       '<base href="/">', '<iframe srcdoc="test"></iframe>', '<a href="//invalid.test">',
                       '<meta http-equiv="refresh" content="0;url=elsewhere">', '<style>@import "x";</style>']:
            with self.subTest(remote=remote), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / "prototype.html"
                src.write_text('<!doctype html><html><body>' + remote + '</body></html>', encoding="utf-8")
                with self.assertRaises(ValueError):
                    render.render(project, prototype=src)

    def test_only_explicit_verified_report_gets_prototype_evidence(self):
        import base64
        import hashlib
        project = render.load(SKILL / "assets/example.json")
        raw = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        png = base64.b64decode(raw)
        digest = hashlib.sha256(png).hexdigest()
        project["images"] = ["data:image/png;base64," + raw]
        with tempfile.TemporaryDirectory() as tmp:
            src, report = Path(tmp) / "in.html", Path(tmp) / "result.json"
            src.write_bytes(b"<body><button>Test</button></body>")
            captures = []
            for view, width in enumerate((1200, 390), 1):
                for i, step in enumerate(("start", "branch-1", "branch-2")):
                    name = f"view-{view}-{step}.png"
                    (report.parent / name).write_bytes(png)
                    captures.append(dict(file=name, branch=i, width=width, height=800, sha256=digest))
            info = dict(captures=captures, automated="pass", visualReview="pending",
                        boxes=[dict(box=[0, 0, 1, 1], actual=[0, 0, 1, 1], selector="#area", tolerance=0)],
                        htmlSha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                        referenceSha256=digest, contractSha256="a"*64)
            project["prototypeReport"] = info
            report.write_text(json.dumps(info))
            self.assertIn("未附实测", render.render(project, prototype=src))
            page = render.render(project, prototype=src, prototype_report=report)
            self.assertIn("2 种宽度 · 2 条路径实测", page)
            self.assertIn("视觉待确认", page)
            with self.assertRaises(ValueError):
                render.render(project, prototype_report=report)
            for patch in (dict(boxes=[{}]), dict(boxes=[dict(info["boxes"][0], actual=[90, 0, 1, 1])]),
                          dict(automated="not-run"), dict(referenceSha256="a"*64),
                          dict(htmlSha256="a"*64), dict(captures=captures[:-1]),
                          dict(captures=[*captures[:-1], captures[0]]),
                          dict(captures=[*captures[:-1], dict(captures[-1], file="../other.png")])):
                report.write_text(json.dumps(dict(info, **patch)))
                with self.assertRaises(ValueError):
                    render.render(project, prototype=src, prototype_report=report)
            report.write_text(json.dumps(info))
            target = report.parent / captures[-1]["file"]
            target.write_bytes(png + b"changed")
            with self.assertRaises(ValueError):
                render.render(project, prototype=src, prototype_report=report)
            target.unlink()
            target.symlink_to(report.parent / captures[0]["file"])
            with self.assertRaises(ValueError):
                render.render(project, prototype=src, prototype_report=report)
