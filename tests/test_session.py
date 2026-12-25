"""Exercise the local handoff with simulated role replies and a real checker."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from test_live import ASSETS, Controller, SKILL, fake


class SessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "state"
        self.calls = []

    def start(self, scene="simple", code=False, connected=True):
        def agent(role, data, *args):
            self.calls.append((role, data))
            reply = fake(role, data, *args)
            if role == "lead":
                reply["scene"] = scene
                if code:
                    reply["assignments"] = [dict(role="backend", targets=["file:item.py"], goal="add")]
            if role == "backend":
                reply["changes"] = [dict(target="file:item.py", before="0",
                                         after="2" if scene == "bug" and not data["issues"] else "1")]
            return reply

        files = {}
        check = None
        if code:
            path = self.root / "item.py"
            path.write_text("0")
            files[path.name] = path
            check = self.root / "check"
            check.write_text("""#!/usr/bin/env python3
import sys, json
d = json.load(sys.stdin)
n = d["files"]["item.py"]
json.dump(dict(candidate=d["candidate"], results=[
 dict(id="R01",status="pass" if n == "1" else "fail", actual="value " + n),
 dict(id="R02",status="pass", actual="kept")]),sys.stdout)
""")
            check.chmod(0o700)
        self.c = Controller(ASSETS / "example.json", self.folder, files=files, check=check, agent=agent,
                            superpowers=connected)
        self.c.submit(dict(action="edit", serial=0, base=self.c.base,
                           notes=[dict(context="test", text="change")]))
        self.addCleanup(self.c.thread.join, 3)
        self.addCleanup(self.c.cancel.set)

    def cli(self, reply=None):
        cmd = [sys.executable, str(SKILL / "scripts/session.py"), "--state", str(self.folder)]
        if reply is not None:
            cmd.append("--reply")
        return subprocess.run(cmd, input=json.dumps(reply), text=True, capture_output=True, timeout=4)

    def waiting(self, skill):
        end = time.monotonic() + 4
        while time.monotonic() < end:
            v = self.c.view()
            if v["status"] == "session":
                result = self.cli()
                self.assertEqual(result.returncode, 0, result.stderr)
                req = json.loads(result.stdout)
                if req.get("skill") == skill and req["ticket"] != getattr(self, "previous", None):
                    self.previous = req["ticket"]
                    return req
            if not v["running"]:
                break
            time.sleep(.04)
        self.fail((skill, v["status"], v["events"][-1]))

    def respond(self, req, **evidence):
        result = self.cli(dict(ticket=req["ticket"], evidence=evidence))
        self.assertEqual(result.returncode, 0, result.stderr)

    def finish(self, status):
        self.c.thread.join(4)
        v = self.c.view()
        self.assertEqual(v["status"], status, v["events"][-1])
        return v

    def test_design_then_plan_before_writing(self):
        self.start("design")
        req = self.waiting("brainstorming")
        self.assertNotIn("ux", dict(self.calls))
        self.assertNotEqual(self.cli(dict(ticket=req["ticket"], evidence={"spec":"draft"})).returncode, 0)
        self.respond(req, spec="流程 A", decision="已确认 A")
        plan = self.waiting("writing-plans")
        self.assertIn("流程 A", str(plan))
        self.assertNotEqual(self.cli(dict(ticket=req["ticket"], evidence={})).returncode, 0)
        self.respond(plan, plan="分两步", checks="验收 A")
        view = self.finish("ready")
        self.assertIn("分两步", str(dict(self.calls)["ux"]))
        self.assertEqual(len(view["jobs"][-1]["sessions"]), 2)
        self.assertIn("验收 A", str(self.c.state["pending"]["handoff"]))
        self.assertTrue(all(r["state"] == "returned" for r in view["jobs"][-1]["sessions"]))

    def test_simple_work_needs_no_bridge(self):
        self.start()
        self.assertEqual(self.finish("ready")["jobs"][-1]["sessions"], [])

    def test_standalone_does_not_claim_plugin_usage(self):
        self.start("plan", connected=False)
        self.assertEqual(self.finish("ready")["jobs"][-1]["sessions"], [])

    def test_unknown_scene_is_blocked(self):
        self.start("command")
        self.finish("blocked")
        self.assertEqual(list(dict(self.calls)), ["lead"])

    def test_unexpected_red_blocks_writer(self):
        self.start(code=True)
        self.respond(self.waiting("test-driven-development"), case="R01", expected="timeout")
        self.finish("blocked")
        self.assertNotIn("backend", dict(self.calls))

    def test_bug_repair_and_versioned_evidence(self):
        self.start("bug", code=True)
        self.respond(self.waiting("systematic-debugging"), reproduction="value 0", cause="wrong constant")
        self.respond(self.waiting("test-driven-development"), case="R01", expected="value 0")
        req = self.waiting("systematic-debugging")
        self.assertIn("value 2", str(req))
        self.assertIn("failed_changes", req)
        self.assertEqual(req["failed_changes"][0]["after"], "2")
        self.assertNotIn("failed_changes", str(self.c.view()))
        self.assertEqual([r for r, _ in self.calls].count("backend"), 1)
        self.respond(req, reproduction="value 2", cause="wrong replacement")
        view = self.finish("ready")
        self.assertEqual(view["jobs"][0]["repairs"], 1)
        self.assertIn("wrong replacement", str(dict(self.calls)["backend"]))
        self.assertNotIn("failed_changes", str(dict(self.calls)["backend"]))
        self.assertEqual(view["jobs"][0]["red"]["actual"], "value 0")
        self.assertEqual(view["jobs"][0]["green"]["candidate"], view["pending"])
        self.assertEqual((self.root / "item.py").read_text(), "0")

    def test_cancel_during_handoff(self):
        self.start("plan")
        req = self.waiting("writing-plans")
        self.c.submit(dict(action="cancel", serial=self.c.view()["serial"], base=self.c.base))
        view = self.finish("cancelled")
        self.assertEqual(view["jobs"][-1]["sessions"][-1]["state"], "stopped")
        self.assertNotEqual(self.cli(dict(ticket=req["ticket"], evidence={})).returncode, 0)
        self.assertNotIn("ux", dict(self.calls))

    def test_dashboard_distinguishes_session_from_ci(self):
        from live import app
        self.start("plan")
        self.waiting("writing-plans")
        html = app(self.c.view())
        self.assertIn("主会话回执", html)
        self.assertIn("检查器实测", html)
        self.assertNotIn(self.previous, str(self.c.view()))

    def test_invalid_disk_receipt_never_reaches_writer(self):
        self.start("plan")
        req = self.waiting("writing-plans")
        path = self.folder / ("reply-" + req["ticket"] + ".json")
        path.write_text(json.dumps(dict(ticket=req["ticket"], evidence={"plan":"x","checks":"y","pass":"yes"})))
        self.finish("blocked")
        self.assertNotIn("ux", dict(self.calls))

    def test_changed_input_during_wait_invalidates_session(self):
        self.start(code=True)
        self.waiting("test-driven-development")
        (self.root / "item.py").write_text("new input")
        v = self.finish("blocked")
        self.assertEqual(v["jobs"][0]["sessions"][0]["state"], "stopped")
        self.assertNotIn("backend", dict(self.calls))

    def test_mode_cannot_be_downgraded_on_restart(self):
        self.start()
        self.finish("ready")
        with self.assertRaises(ValueError):
            Controller(ASSETS / "example.json", self.folder)

    def test_already_passing_case_cannot_be_red(self):
        self.start(code=True)
        self.respond(self.waiting("test-driven-development"), case="R02", expected="kept")
        self.finish("blocked")
        self.assertNotIn("backend", dict(self.calls))

    def test_prototype_request_cannot_be_accepted_as_text(self):
        self.start("prototype", connected=False)
        view = self.finish("blocked")
        self.assertIn("原型", view["events"][-1]["text"])
        self.assertIsNone(view["pending"])
        self.assertNotIn("ux", dict(self.calls))
