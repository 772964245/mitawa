"""Default triage, trusted ignore rules and explicitly requested retests."""
import unittest

import board
from backend import storage
from . import test_recap


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.env = env = test_recap.RecapTests()
        env.setUp()
        self.addCleanup(env.doCleanups)
        env.cfg["flow"] = [dict(id="one", name="One"), dict(id="two", name="Two")]
        env.cfg["cases"]["b"] = dict(name="Other", expect="ok", watch={"app": ["entry"]}, node=1)
        self.configure()
        env.record()
        board.record(env.root, dict(case="b", versions={"app": env.tip}, status="pass",
                     headline="ok", checks=[["pass", "case", "ok"]]))

    def configure(self, **policy):
        self.env.cfg["impact"] = policy
        board.configure(self.env.root, self.env.cfg)

    def plan(self):
        return board.plan(self.env.root)

    def request(self, scope):
        p = self.plan()
        return dict(workspace=p["workspace"], snapshot=p["snapshot"], scope=scope)

    def test_daily_only_direct_and_advice(self):
        env = self.env
        (env.repo / "entry").write_text("new")
        self.assertEqual(self.plan()["selected"], [])
        self.configure(direct={"a": {"app": ["entry"]}})
        p = self.plan()
        self.assertEqual(p["selected"], ["a"])
        self.assertEqual(p["items"]["b"]["action"], "candidate")
        self.assertEqual(board.plan(env.root, advice=dict(snapshot=p["snapshot"],
            items={"b":dict(action="related",reason="direct caller")}))["selected"], ["a","b"])

    def test_ignore_rules_and_exceptions(self):
        env = self.env
        self.configure(ignore={"app":["# comment", "*.md", "/docs/", "!docs/run.md"]})
        (env.repo / "docs").mkdir()
        for path in ["README.md", "docs/note.txt"]:
            (env.repo / path).write_text("doc")
        p = self.plan()
        self.assertFalse(p["unknown"])
        self.assertEqual(p["ignored"], ["app/README.md", "app/docs/note.txt"])
        self.assertFalse(p["selected"])
        (env.repo / "docs/run.md").write_text("exception")
        self.assertEqual(self.plan()["unknown"], ["app/docs/run.md"])

    def test_rule_cannot_hide_failure_or_explicit_dependency(self):
        env = self.env
        self.configure(ignore={"app":["/entry"]}, direct={"b":{"app":["entry"]}})
        (env.repo / "entry").write_text("changed")
        self.assertEqual(self.plan()["selected"], ["b"])
        self.assertEqual(env.data()["cases"]["a"]["status"], "pass")
        env.record("fail")
        self.assertEqual(self.plan()["selected"], ["a","b"])

    def test_scope_is_local_persistent_and_consumed_only_by_fresh_evidence(self):
        env = self.env
        req = self.request("one")
        board.retest(env.root,req)
        p = self.plan()
        self.assertEqual(p["selected"], ["a"])
        self.assertEqual(env.data()["cases"]["b"]["lane"], "accepted")
        self.assertEqual(env.data()["cases"]["a"]["lane"], "verify")
        with self.assertRaises(storage.LayoutConflict):
            board.retest(env.root,req)
        env.record(sha=env.base)
        self.assertEqual(self.plan()["manual"]["pending"], ["a"])
        env.record()
        self.assertFalse(self.plan()["selected"])
        board.retest(env.root,self.request("*"))
        self.assertEqual(self.plan()["selected"], ["a","b"])
        board.retest(env.root,self.request(""))
        self.assertFalse(self.plan()["selected"])
        with storage.connect(env.root) as db:
            self.assertEqual(len(storage.runs(db)), 4)

    def test_cross_workspace_and_changed_tree_rejected(self):
        req = self.request("*")
        with self.assertRaises(storage.LayoutConflict):
            board.retest(self.env.root,dict(req,workspace="other"))
        (self.env.repo / "entry").write_text("changed")
        with self.assertRaises(storage.LayoutConflict):
            board.retest(self.env.root,req)


    def test_one_hop_only_and_no_project_wide_unknown(self):
        env = self.env
        env.cfg["cases"]["c"] = dict(name="Third", expect="ok", watch={"app": ["other"]})
        self.configure(direct={"a": {"app": ["entry"]}}, edges={"a": ["b"], "b": ["c"]})
        board.record(env.root, dict(case="c", versions={"app": env.tip}, status="pass",
                     headline="ok", checks=[["pass", "case", "ok"]]))
        (env.repo / "entry").write_text("new")
        self.assertEqual(self.plan()["selected"], ["a", "b"])
        (env.repo / "new").write_text("unknown")
        self.assertEqual(self.plan()["selected"], ["a", "b"])
        self.assertEqual(self.plan()["unknown"], ["app/new"])

    def test_path_rules_are_project_local_and_risk_wins(self):
        env = self.env
        self.configure(ignore={"app": ["", "/entry", "docs/**/draft?.md"]}, risk={"app": ["entry"]})
        (env.repo / "entry").write_text("risk")
        (env.repo / "docs" / "v1").mkdir(parents=True)
        for f in ("docs/draft1.md", "docs/v1/draft2.md", "docs/entry"):
            (env.repo / f).write_text("note")
        p = self.plan()
        self.assertEqual(p["ignored"], ["app/docs/draft1.md", "app/docs/v1/draft2.md"])
        self.assertEqual(p["unknown"], ["app/docs/entry"])
        self.assertEqual(p["selected"], ["a", "b"])
        with self.assertRaises(ValueError):
            self.configure(ignore={"other": ["entry"]})
        self.configure()
        self.assertFalse(self.plan()["ignored"])

    def test_manual_snapshot_stops_on_new_commit(self):
        env = self.env
        board.retest(env.root, self.request("*"))
        env.commit("New scope")
        p = self.plan()
        self.assertTrue(p["manual"]["stale"])
        self.assertEqual(p["selected"], [])
        board.retest(env.root, self.request(""))
        self.assertNotIn("manual", self.plan())
