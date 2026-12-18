"""Shared file triage using isolated Git history and real workspace tickets."""
import unittest

import board
from backend import storage, workflow
from . import test_scope


class TriageTests(unittest.TestCase):
    def setUp(self):
        suite = test_scope.ScopeTests()
        suite.setUp()
        self.addCleanup(suite.doCleanups)
        self.env = env = suite.env
        self.path = env.repo / "entry"
        self.path.write_text("first\nold\nsecond\nconstant\nend\n")
        env.git("commit", "-qam", "base")
        self.base = env.git("rev-parse", "HEAD")
        for key in ("a", "b"):
            self.result(key, self.base)
        self.edit()
        self.groups = dict(view=dict(cases=["a"], reason="first action",
                                     paths={"app": [["entry", "first", "second"]]}),
                           other=dict(cases=["b"], reason="second action",
                                      paths={"app": [["entry", "second", "end"]]}))

    def edit(self, text="first\nchanged\nsecond\nconstant\nend\n"):
        self.path.write_text(text)
        self.env.git("commit", "-qam", "change")
        self.head = self.env.git("rev-parse", "HEAD")

    def result(self, key, sha, status="pass"):
        board.record(self.env.root, dict(case=key, versions={"app": sha}, status=status,
                     headline="observed", checks=[[status, key, "checked"]]))

    def configure(self, **kw):
        self.env.cfg["impact"] = dict(triage=self.groups, **kw)
        board.configure(self.env.root, self.env.cfg)

    def test_partition_and_pinned_plan(self):
        self.configure()
        p = board.plan(self.env.root, targets={"app": self.head}, triage=True, freeze=True)
        self.assertEqual(p["selected"], ["a"])
        self.assertEqual(p["triage"]["reuse"], ["b"])
        self.assertEqual(p["sample"], ["b"])
        self.assertIn("entry", str(p["items"]["b"]["proof"]))
        self.assertEqual(self.env.data()["cases"]["b"]["status"], "retained")
        self.assertEqual(board.plan(self.env.root, targets={"app": self.head})["selected"], ["a","b"])
        self.edit("first\nchanged\nsecond\nchanged\nend\n")
        self.assertEqual(board.plan(self.env.root)["selected"], ["a","b"])
        self.assertEqual(self.env.data()["frozen"]["selected"], ["a"])

    def test_no_proof_or_ambiguous_marker_escalates(self):
        self.groups.pop("view")
        self.configure()
        self.edit("first\nchanged\nsecond\nconstant\nend\nsecond\n")
        self.assertEqual(board.plan(self.env.root)["selected"], ["a","b"])
        self.groups["other"]["paths"]["app"] = ["missing"]
        self.configure()
        self.assertEqual(board.plan(self.env.root)["selected"], ["a","b"])

    def test_risk_unknown_failure_and_direct_win(self):
        self.configure(direct={"b": {"app":["entry"]}})
        self.assertIn("b", board.plan(self.env.root)["selected"])
        self.configure(risk={"app":["entry"]})
        self.assertIn("b", board.plan(self.env.root)["selected"])
        self.configure()
        (self.env.repo / "unknown").write_text("new path")
        self.assertIn("b", board.plan(self.env.root)["selected"])
        self.result("b", self.head, "fail")
        self.assertIn("b", board.plan(self.env.root)["selected"])

    def test_sample_failure_widens_group_across_pages(self):
        self.groups = {"group":dict(self.groups["other"], cases=["a","b"])}
        self.configure()
        p = board.plan(self.env.root, freeze=True)
        self.assertEqual(p["selected"], [])
        key = p["sample"][0]
        self.result(key, self.head, "fail")
        self.assertEqual(board.plan(self.env.root)["selected"], ["a","b"])
        self.result(key, self.head)
        self.assertNotEqual(board.plan(self.env.root)["sample"], [key])

    def test_policy_gates_and_scope_override(self):
        self.groups = dict(stage=dict(cases=["a"], reason="main CI", when="merge"),
                           process=dict(cases=["b"], reason="check review", when="process"))
        self.configure()
        p = board.plan(self.env.root)
        self.assertEqual(p["triage"]["merge"], ["a"])
        self.assertEqual(p["triage"]["process"], ["b"])
        board.retest(self.env.root, dict(workspace=p["workspace"],snapshot=p["snapshot"],scope="*"))
        self.assertEqual(board.plan(self.env.root)["selected"], ["a","b"])
        self.groups["process"]["cases"].append("a")
        with self.assertRaises(ValueError):
            self.configure()

    def test_restore_cannot_resume_old_queue(self):
        env = self.env
        env.cfg["flow"][0]["review"] = True
        board.configure(env.root, env.cfg)

        def change(action, **kw):
            with storage.connect(env.root) as db:
                ticket = workflow.ticket(db, "one")
            workflow.change(env.root, dict(ticket, action=action, **kw))
        change("approve", edition=1)
        change("ready", keys=["a"])
        p = board.plan(env.root)
        board.retest(env.root, dict(workspace=p["workspace"], snapshot=p["snapshot"],scope="one"))
        change("trash")
        self.assertNotIn("a", board.plan(env.root)["selected"])
        change("restore")
        self.assertEqual(env.data()["cases"]["a"]["lane"], "todo")
        self.assertTrue(board.plan(env.root)["manual"]["stale"])
        change("approve", edition=1)
        self.assertTrue(board.plan(env.root)["manual"]["stale"])


    def test_incomplete_step_and_failed_result_never_hidden(self):
        env = self.env
        env.cfg["flow"][1]["logic"] = [dict(id="read", name="Read")]
        env.cfg["cases"]["b"]["steps"] = ["read"]
        self.configure()
        self.result("b", self.base)
        b = env.data()
        self.assertEqual(b["cases"]["b"]["lane"], "verify")
        self.assertEqual(b["cases"]["b"]["status"], "partial")
        self.assertIn("b", b["selection"]["selected"])
        self.assertNotIn("b", b["selection"]["triage"]["reuse"])
        self.result("b", self.base, "fail")
        b = env.data()
        self.assertEqual(b["cases"]["b"]["status"], "fail")
        self.assertEqual(b["flow"][1]["status"], "fail")
        self.assertIn("b", b["selection"]["selected"])

    def test_separate_platform_results_and_cancel(self):
        env = self.env
        for key, platform in (("a","web"), ("b","h5")):
            env.cfg["cases"][key].update(node=0, platform=platform)
        self.configure()
        self.result("a", self.base)
        self.result("b", self.base)
        board.retest(env.root, self.request("one"))
        self.result("a", self.head)
        self.assertEqual(board.plan(env.root)["manual"]["pending"], ["b"])
        self.assertEqual(env.data()["cases"]["a"]["lane"], "accepted")
        self.assertEqual(env.data()["cases"]["b"]["lane"], "verify")
        board.retest(env.root, self.request(""))
        self.assertEqual(env.data()["cases"]["b"]["lane"], "accepted")

    def request(self, scope):
        p = board.plan(self.env.root)
        return dict(workspace=p["workspace"], snapshot=p["snapshot"], scope=scope)

    def test_move_to_another_edition_invalidates_manual_plan(self):
        env = self.env
        env.cfg["flow"][0]["review"] = True
        board.configure(env.root, env.cfg)

        def change(action, **kw):
            with storage.connect(env.root) as db:
                ticket = workflow.ticket(db, "one")
            workflow.change(env.root, dict(ticket, action=action, **kw))
            return ticket
        change("approve", edition=1)
        change("ready", keys=["a"])
        board.retest(env.root, self.request("one"))
        old = change("fork")
        change("approve", edition=2)
        with self.assertRaises(storage.LayoutConflict):
            workflow.change(env.root, dict(old, action="approve", edition=1))
        with self.assertRaises(storage.LayoutConflict):
            board.record(env.root, dict(case="a", ticket=old, status="pass", versions={"app": self.head},
                                       checks=[["pass", "old", "late"]], headline="late"))
        self.assertTrue(board.plan(env.root)["manual"]["stale"])
        self.assertNotEqual(env.data()["cases"]["a"]["lane"], "accepted")

    def test_no_approval_no_adapter(self):
        env = self.env
        env.cfg["flow"][0]["review"] = True
        board.configure(env.root, env.cfg)
        started = []
        with self.assertRaises(ValueError):
            board.run_case(env.root, "a", {"app":self.head}, lambda *_: started.append(True))
        self.assertFalse(started)
        self.assertEqual(env.data()["cases"]["a"]["lane"], "todo")

    def test_changed_route_outside_ordinary_watch(self):
        self.groups["other"]["paths"] = {"app":["new-file"]}
        self.configure()
        (self.env.repo / "new-file").write_text("new path")
        self.assertIn("b", board.plan(self.env.root)["selected"])
