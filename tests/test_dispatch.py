"""Policy, role isolation and full-team delivery using deterministic model responses."""
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from test_live import fake
import dispatch
from harness import Controller
from render import ASSETS
from roles import DEVELOPERS, ROLES, SCHEMAS, Stop, WRITERS


class DispatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.trace = []
        self.head = "a" * 40
        self.files = {}
        for role, name in zip(DEVELOPERS, ["server.go", "desktop.tsx", "mobile.tsx", "App.swift"]):
            path = self.root / name
            path.write_text("before " + role)
            self.files[name] = path

    def start(self, change=None):
        def respond(role, task, *args):
            self.trace.append((role, task))
            reply = fake(role, task, *args)
            if role == "lead":
                reply["assignments"] = [
                    dict(role=owner, goal="交付 " + owner, targets=keys[:1])
                    for owner, keys in task["inventory"].items()]
            if role in WRITERS:
                key, value = next(iter(task["targets"].items()))
                reply["changes"] = [dict(target=key, before=value, after=value + " updated")]
            if change:
                change(role, task, reply)
            return reply

        for method, effect in [("heads", lambda paths: [self.head]),
                               ("recent", lambda paths, revisions: [dict(id=self.head)])]:
            mocked = patch.object(dispatch, method, side_effect=effect)
            mocked.start()
            self.addCleanup(mocked.stop)
        self.c = Controller(ASSETS / "example.json", self.root / "state", agent=respond,
                            files=self.files, watch=[self.root], owners={"mobile.tsx": "h5"},
                            check=ASSETS.parent / "scripts/example_check.py")

    def launch(self, action="edit"):
        self.c.submit(dict(action=action, serial=0, base=self.c.base, team=False,
                           notes=[dict(context="全端", text="统一文案")]))

    def finish(self):
        self.c.thread.join(8)
        self.assertFalse(self.c.thread.is_alive())
        return self.c.view()

    def test_all_roles_really_participate(self):
        self.assertEqual(len(ROLES), 15)
        self.assertEqual(set(ROLES), set(SCHEMAS))
        self.assertEqual(set(ROLES), {p.parent.name for p in (ASSETS / "roles").glob("*/AGENTS.md")})
        self.start()
        self.launch()
        view = self.finish()
        self.assertEqual(view["status"], "ready")
        self.assertEqual(set(dict(self.trace)), set(ROLES))
        self.assertEqual(len(self.trace), 15)
        flow = view["jobs"][-1]["flow"]
        self.assertTrue(all(n["state"] == "done" for n in flow))
        self.assertEqual(set(next(n["needs"] for n in flow if n["role"] == "integration")), set(WRITERS))
        calls = dict(self.trace)
        self.assertIn("investigation", calls["architecture"])
        self.assertIn("architecture", calls["plan"])
        self.assertIn("patrol", calls["review"])
        for role in DEVELOPERS:
            targets = calls[role]["targets"]
            self.assertEqual(list(targets.values()), ["before " + role])
        self.assertEqual(calls["testing"]["candidate"], view["pending"])
        self.assertEqual(calls["testing"]["required_ids"], ["R01", "R02"])
        self.assertNotIn("before backend", str(view))
        self.assertNotIn("updated", self.files["server.go"].read_text())

    def test_ui_can_follow_dependencies_mid_run(self):
        entered, release = threading.Event(), threading.Event()

        def pause(role, task, reply):
            if role == "web":
                entered.set()
                release.wait(5)
        self.start(pause)
        self.launch()
        try:
            self.assertTrue(entered.wait(4))
            nodes = {n["role"]: n for n in self.c.view()["jobs"][-1]["flow"]}
            self.assertEqual(nodes["web"]["state"], "running")
            self.assertEqual(nodes["lead"]["state"], "done")
            self.assertEqual(nodes["integration"]["state"], "waiting")
            self.assertIn("web", nodes["integration"]["needs"])
        finally:
            release.set()
            self.finish()

    def fail_at(self, who, fault):
        def mutate(role, task, reply):
            if role == who:
                fault(reply)
        self.start(mutate)
        self.launch()
        view = self.finish()
        self.assertEqual(view["status"], "blocked")
        self.assertIsNone(view["pending"])
        self.assertEqual(self.trace[-1][0], who)
        flow = view["jobs"][-1]["flow"]
        self.assertEqual(next(n["state"] for n in flow if n["role"] == who), "blocked")
        if who != "lead":
            self.assertEqual(flow[-1]["state"], "held")

    def test_lead_cannot_reassign_another_roles_file(self):
        self.fail_at("lead", lambda r: r["assignments"][0].update(targets=["file:server.go"]))

    def test_duplicate_assignment_refused(self):
        self.fail_at("lead", lambda r: r["assignments"].append(r["assignments"][0]))

    def test_lead_cannot_appoint_itself_as_reviewer(self):
        self.fail_at("lead", lambda r: r["assignments"][0].update(role="review"))

    def test_developer_cannot_write_sibling_target(self):
        self.fail_at("h5", lambda r: r["changes"][0].update(target="file:desktop.tsx"))

    def test_incomplete_integration(self):
        self.fail_at("integration", lambda r: r["contributors"].remove("ios"))

    def test_testing_cannot_omit_failed_observations(self):
        self.fail_at("testing", lambda r: r["ids"].pop())

    def test_patrol_cannot_invent_commit(self):
        self.fail_at("patrol", lambda r: r.update(affected=["invented"]))

    def test_watch_drift_after_review(self):
        self.start()
        self.launch()
        view = self.finish()
        self.assertIsNotNone(view["pending"])
        self.head = "b" * 40
        self.assertTrue(self.c.view()["watch_changed"])
        self.assertIsNone(self.c.view()["pending"])
        with self.assertRaises(ValueError):
            self.c.submit(dict(action="accept", base=self.c.base, serial=view["serial"],
                               candidate=view["pending"]))

    def test_read_only_patrol(self):
        self.start()
        self.launch("patrol")
        self.assertEqual(self.finish()["status"], "answered")
        self.assertEqual([r for r, _ in self.trace], ["patrol"])
        self.assertIsNone(self.c.state["pending"])

    def test_gate_requires_upstream_receipt(self):
        job = dict(flow=[dispatch.node("lead"), dispatch.node("review", ["lead"])], repairs=0)
        with self.assertRaises(Stop):
            dispatch.begin(job, "review")

    def test_file_owners_cannot_expand_scope(self):
        with self.assertRaises(ValueError):
            dispatch.file_owners({}, {"other": "ios"})
        with self.assertRaises(ValueError):
            dispatch.file_owners(self.files, {"server.go": "review"})
