import contextlib
import io
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

import board
import install
import service


class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Board with spaces ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.app = service.Service(self.home, 501)
        self.running = False

        def ctl(action, *args, **kwargs):
            if action == "print":
                return service.subprocess.CompletedProcess([], int(not self.running))
            if action == "bootstrap":
                self.assertEqual(args, ("gui/501", str(self.app.session)))
                self.assertFalse(self.running)
                self.running = True
            elif action == "bootout":
                self.assertEqual(args, (self.app.job,))
                self.running = False
            else:
                self.fail(action)

        for mock in (patch("service.launchctl", side_effect=ctl),
                     patch("service.socket.socket"), patch.object(self.app, "ready", return_value=True)):
            mock.start()
            self.addCleanup(mock.stop)

    def manage(self, action):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.app.manage(action)

    def test_login_and_session_are_independent(self):
        self.assertEqual(self.manage("status"), "stopped")
        self.assertFalse(self.app.base.exists())
        self.manage("start")
        self.assertFalse(self.app.enabled())
        self.manage("enable")
        self.manage("enable")
        self.assertTrue(self.app.enabled())
        cfg = plistlib.loads(self.app.login.read_bytes())
        self.assertTrue(cfg["KeepAlive"])
        self.assertIn(str(self.app.state), cfg["ProgramArguments"])
        self.assertNotIn("--online", cfg["ProgramArguments"])
        self.assertEqual(self.app.login.read_bytes(), self.app.session.read_bytes())
        note = self.app.state / "evidence"
        note.write_text("keep")
        self.assertEqual(self.manage("stop"), "stopped")
        self.assertTrue(self.app.enabled())
        self.manage("stop")
        self.manage("start")
        self.assertEqual(self.manage("disable"), "running")
        self.manage("disable")
        self.assertFalse(self.app.enabled())
        self.assertEqual(note.read_text(), "keep")

    def test_port_collision_and_failed_start(self):
        with patch("service.socket.socket") as sock:
            sock.return_value.__enter__.return_value.bind.side_effect = OSError("busy")
            with self.assertRaisesRegex(RuntimeError, "Cannot bind"):
                self.manage("enable")
        self.assertFalse(self.running)
        with patch("service.time.monotonic", side_effect=[0, 31]):
            with self.assertRaisesRegex(RuntimeError, "not ready"):
                self.manage("enable")
        self.assertFalse(self.running)
        self.assertFalse(self.app.enabled())

    def test_unrelated_login_file(self):
        service.atomic(self.app.login, plistlib.dumps({"Label": "other"}))
        for action in ("enable", "disable"):
            with self.assertRaisesRegex(ValueError, "Unrecognized"):
                self.manage(action)
        self.assertTrue(self.app.login.exists())
        self.assertFalse(self.running)

    def test_installed_runtime_and_welcome(self):
        with patch("service.SOURCE", install.install(self.home)):
            self.manage("enable")
        for name in ("board.py", "template.html", "welcome.html"):
            self.assertEqual((self.app.runtime / name).read_bytes(),
                             (service.SOURCE / name).read_bytes())
        root = self.app.state
        first = board.refresh(root, welcome=True)
        page = (root / "index.html").read_text()
        self.assertIn(str(root / "project.json"), page)
        self.assertIn(first, page)
        self.assertFalse((root / "runs").exists())
        board.write(root / "project.json", '{"cases":{}}')
        self.assertEqual(first, board.refresh(root, welcome=True))
        with self.assertRaises(ValueError):
            board.refresh(root)
        board.write(root / "project.json", board.dump(dict(
            title="Demo", flow=[dict(name="Save")],
            cases=dict(save=dict(name="Save article", expect="saved", watch={})))))
        self.assertNotEqual(first, board.refresh(root, welcome=True))
        self.assertEqual(board.read(root / "summary.json")["cases"]["save"]["status"],
                         "unverified")
