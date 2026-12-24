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
