import contextlib
import io
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import board
import install
from backend import service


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

        for mock in (patch("backend.service.launchctl", side_effect=ctl),
                     patch("backend.service.socket.socket"), patch.object(self.app, "ready", return_value=True)):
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

    def test_stop_waits_for_asynchronous_removal(self):
        self.manage("enable")
        with patch.object(self.app, "loaded", side_effect=[True, True, True, False, False]), \
                patch.object(self.app, "ready", return_value=False):
            self.assertEqual(self.manage("stop"), "stopped")
        self.assertTrue(self.app.enabled())

    def test_stop_reports_timeout_if_job_remains_loaded(self):
        self.manage("enable")
        with patch.object(self.app, "loaded", return_value=True), \
                patch("backend.service.time.monotonic", side_effect=[0, 60]):
            with self.assertRaisesRegex(RuntimeError, "still loaded"):
                self.manage("stop")
        self.assertTrue(self.app.enabled())

    def test_port_collision_and_failed_start(self):
        with patch("backend.service.socket.socket") as sock:
            sock.return_value.__enter__.return_value.bind.side_effect = OSError("busy")
            with self.assertRaisesRegex(RuntimeError, "Cannot bind"):
                self.manage("enable")
        self.assertFalse(self.running)
        with patch("backend.service.time.monotonic", side_effect=[0, 31, 31]):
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
        with patch("backend.service.SOURCE", install.install(self.home)):
            self.manage("enable")
        for name in service.RUNTIME_FILES:
            self.assertEqual((self.app.runtime / name).read_bytes(),
                             (service.SOURCE / name).read_bytes())
        self.assertEqual({p.relative_to(self.app.runtime).as_posix()
                          for p in self.app.runtime.rglob("*") if p.is_file()}, set(service.RUNTIME_FILES))
        root = self.app.state
        first = board.refresh(root, welcome=True)
        page = (root / "index.html").read_text()
        self.assertIn(str(root), page)
        self.assertIn(first, page)
        self.assertFalse((root / "runs").exists())
        self.assertTrue((root / "mitawa.sqlite3").is_file())
        self.assertEqual(first, board.refresh(root, welcome=True))
        with self.assertRaises(ValueError):
            board.refresh(root)
        board.configure(root, dict(
            title="Demo", flow=[dict(name="Save")],
            cases=dict(save=dict(name="Save article", expect="saved", watch={}))))
        # Run the copied viewer in the same isolated Python mode as launchd.
        command = [sys.executable, "-I", "-B", str(self.app.runtime / "board.py"), str(root), "export"]
        exported = subprocess.check_output(command, cwd=self.home, text=True).strip()
        self.assertNotEqual(first, exported)
        self.assertEqual(exported, board.refresh(root, welcome=True))
        self.assertEqual(board.brief(board.collect(root))["cases"]["save"]["status"],
                         "unverified")


class StartupTests(unittest.TestCase):
    def test_slow_initial_render_and_invalid_version(self):
        with tempfile.TemporaryDirectory() as tmp, patch("backend.service.http.client.HTTPConnection") as factory:
            app = service.Service(Path(tmp), 42)
            app.state.mkdir(parents=True)
            (app.state / "mitawa.sqlite3").touch()
            response = factory.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"f" * 64
            self.assertTrue(app.ready())
            self.assertGreaterEqual(factory.call_args.kwargs["timeout"], 5)
            response.read.return_value = b"loading"
            self.assertFalse(app.ready())
