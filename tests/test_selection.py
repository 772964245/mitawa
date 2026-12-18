"""Incremental verification uses real Git histories and isolated SQLite databases."""
from pathlib import Path
import tempfile
import subprocess
import unittest

import board
from backend import storage, workflow


class SelectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "app"
        self.repo.mkdir()
        self.git("init", "-q")
        for f in ("a", "b", "shared"):
            (self.repo / f).write_text("v1")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.cfg = dict(title="sample", repos={"app": {"path": str(self.repo)}},
                        cases={k: dict(name=k, expect="ok", watch={"app": [k, "shared"]})
                               for k in ("a", "b")})
        board.configure(self.root, self.cfg)
        for k in ("a", "b"):
            self.record(k)

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Demo", "-c",
            "user.email=demo@example.invalid", "-c", "commit.gpgsign=false",
            "-c", "core.hooksPath=/dev/null", *args], cwd=self.repo, text=True).strip()

    def record(self, key, status="pass"):
        board.record(self.root, dict(case=key, status=status, headline=status,
                     versions={"app": self.git("rev-parse", "HEAD")}, checks=[[status, key, status]]))

    def plan(self, **kw):
        return board.plan(self.root, **kw)

    def advice(self, k, action):
        return dict(snapshot=self.plan()["snapshot"], items={k: dict(action=action, reason="trace")})

    def test_scoped_ownership_does_not_depend_on_baseline(self):
        (self.repo / "a").write_text("v2")
        self.git("commit", "-qam", "edit")
        self.record("a")
        self.assertEqual(board.collect(self.root)["unmapped"], [])
        self.assertEqual(self.plan()["items"]["b"]["action"], "reuse")
        (self.repo / "new").write_text("external")
        p = self.plan()
        self.assertEqual(p["unknown"], ["app/new"])
        self.assertEqual(p["items"]["b"]["action"], "expand")

    def test_cold_missing_and_blocked(self):
        self.cfg["cases"]["new"] = dict(name="new", expect="ok", watch={"app": ["new"]})
        board.configure(self.root, self.cfg)
        self.record("a", "blocked")
        self.assertEqual(self.plan()["items"]["new"]["action"], "expand")
        self.assertEqual(self.plan()["items"]["a"]["action"], "blocked")

    def test_conflict_and_rejected_stale_advice(self):
        self.record("a", "fail")
        p = self.plan(advice=self.advice("a", "reuse"))
        self.assertEqual(p["items"]["a"]["action"], "must")
        self.assertIn("trace", str(p["items"]["a"]))
        self.record("a")
        (self.repo / "a").write_text("v2")
        self.git("add", "a")
        (self.repo / "a").write_text("v1")
        self.assertEqual(self.plan()["items"]["a"]["action"], "candidate")
        suggestion = self.advice("a", "reuse")
        (self.repo / "a").write_text("v3")
        with self.assertRaises(ValueError):
            self.plan(advice=suggestion)

    def test_agent_adds_edge_but_cannot_clear_a_hit_without_proof(self):
        (self.repo / "a").write_text("v2")
        p = self.plan(advice=self.advice("b", "related"))
        self.assertEqual(p["items"]["b"]["action"], "related")
        p = self.plan(advice=self.advice("a", "reuse"))
        self.assertEqual(p["items"]["a"]["action"], "candidate")
        self.assertEqual(board.collect(self.root)["cases"]["a"]["status"], "retained")

    def test_changed_rules_and_direct_dependencies_win(self):
        self.cfg["impact"] = {"direct": {"a": {"app": ["shared"]}}, "edges": {"a": ["b"]}}
        board.configure(self.root, self.cfg)
        (self.repo / "shared").write_text("edit")
        p = self.plan(advice=self.advice("a", "reuse"))
        self.assertEqual(p["items"]["a"]["action"], "must")
        self.assertEqual(p["items"]["b"]["action"], "related")
        self.cfg["cases"]["b"]["expect"] = "new"
        board.configure(self.root, self.cfg)
        self.assertEqual(self.plan()["items"]["b"]["action"], "must")

    def test_frozen_plan_before_failure_is_not_rewritten(self):
        p = self.plan(freeze=True)
        self.record("b", "fail")
        result = board.compare_plan(self.root, dict(id=p["id"], reference=["b"]))
        self.assertEqual(result["missedFailures"], ["b"])
        self.assertEqual(result["missed"], ["b"])
        self.assertEqual(board.collect(self.root)["frozen"]["items"]["b"]["action"], "reuse")
        self.assertNotEqual(self.plan()["items"]["b"]["action"], "reuse")
        with storage.connect(self.root) as db:
            self.assertEqual(len(storage.runs(db)), 3)

    def test_replay_is_pinned_and_rejects_foreign_workspace(self):
        backup = self.root / "before"
        backup.mkdir()
        with storage.connect(self.root) as db:
            storage.backup(db, backup / storage.NAME).rename(backup / storage.NAME)
        (self.repo / "a").write_text("later")
        p = self.plan(baseline=backup, targets={"app": self.base})
        self.assertFalse(p["items"]["a"]["hits"])
        other = self.root / "other"
        board.configure(other, self.cfg)
        with self.assertRaises(ValueError):
            self.plan(baseline=other, targets={"app": self.base})

    def test_verified_boundary_is_required_to_recommend_reuse(self):
        self.cfg["cases"]["a"]["anchors"] = {"app": [["a", "v1"]]}
        board.configure(self.root, self.cfg)
        self.record("a")
        (self.repo / "shared").write_text("new")
        p = self.plan(advice=self.advice("a", "reuse"))
        self.assertEqual(p["items"]["a"]["action"], "reuse")
        self.assertEqual(p["items"]["a"]["local"], "candidate")
        (self.repo / "a").write_text("new")
        self.assertEqual(self.plan(advice=self.advice("a","reuse"))["items"]["a"]["action"], "candidate")

    def test_unknown_risk_and_indirect_edges(self):
        self.cfg["impact"] = {"risk": {"app":["a"]}}
        board.configure(self.root, self.cfg)
        (self.repo / "a").write_text("new")
        self.assertEqual(self.plan(advice=self.advice("b","reuse"))["items"]["b"]["action"], "expand")

    def test_sample_and_feedback_are_separate_from_original_plan(self):
        p = self.plan(freeze=True)
        self.assertEqual(len(p["sample"]), 1)
        self.record("a", "fail")
        board.compare_plan(self.root, dict(id=p["id"], reference=[]))
        self.assertEqual(self.plan()["items"]["b"]["action"], "expand")
        self.record("a")
        self.assertEqual(self.plan()["items"]["b"]["action"], "reuse")

    def test_preexisting_results_do_not_count_as_new_verification(self):
        p = self.plan(freeze=True)
        result = board.compare_plan(self.root, dict(id=p["id"], reference=[]))
        self.assertEqual(set(result["unresolved"]), {"a","b"})
        with self.assertRaises(ValueError):
            board.compare_plan(self.root, dict(id="not-the-plan", reference=[]))

    def test_shared_node_missing_case_watch_and_unrelated_paths(self):
        self.cfg["flow"] = [dict(id="read", name="Read", watch={"app": ["page"]})]
        board.configure(self.root, self.cfg)
        (self.repo / "page").write_text("change")
        self.assertEqual(self.plan()["items"]["b"]["action"], "candidate")

    def test_explicit_dependency_owns_path_and_triggers_retest(self):
        self.cfg["impact"] = {"direct": {"a": {"app":["outside"]}}}
        board.configure(self.root, self.cfg)
        (self.repo / "outside").write_text("new path")
        p = self.plan()
        self.assertEqual(p["unknown"], [])
        self.assertEqual(p["items"]["a"]["action"], "must")
        self.assertEqual(p["items"]["b"]["action"], "reuse")

    def test_invalid_policy_cannot_hide_work(self):
        self.cfg["impact"] = {"edges": {"a":["absent"]}}
        with self.assertRaises(ValueError):
            board.configure(self.root, self.cfg)

    def test_frozen_plan_rejects_an_old_evidence_snapshot(self):
        advice = self.advice("b", "related")
        self.record("a")
        with self.assertRaises(ValueError):
            self.plan(advice=advice)
        self.assertIsNone(self.plan().get("id"))

    def test_no_downgrade_on_bad_advice_or_unknown_target(self):
        self.cfg["impact"] = {"routine": ["a"]}
        board.configure(self.root, self.cfg)
        self.assertEqual(self.plan(advice=self.advice("a","reuse"))["items"]["a"]["action"], "routine")
        with self.assertRaises(ValueError):
            self.plan(targets={"app":"HEAD"})

    def test_pinned_replay_accepts_only_same_target_results(self):
        bak = self.root / "backup"
        bak.mkdir()
        with storage.connect(self.root) as db:
            storage.backup(db, bak / storage.NAME).rename(bak / storage.NAME)
        (self.repo / "a").write_text("v2")
        self.git("commit", "-qam", "v2")
        sha = self.git("rev-parse","HEAD")
        self.cfg["note"] = "run"
        board.configure(self.root, self.cfg)
        self.record("b", "fail")
        (self.repo / "a").write_text("v3")
        self.git("commit", "-qam", "v3")
        self.record("a")
        p = self.plan(baseline=bak, targets={"app":sha}, freeze=True)
        diff = board.compare_plan(self.root, dict(id=p["id"], reference=["a","b"]))
        self.assertEqual(diff["missedFailures"], ["b"])
        self.assertEqual(diff["unresolved"], ["a"])
        self.assertEqual(diff["matched"], ["a"])

    def test_compare_new_criteria_and_cold_case(self):
        self.cfg["cases"]["a"]["expect"] = "changed"
        self.cfg["cases"]["c"] = dict(name="new", expect="start", watch={"app":["a"]})
        board.configure(self.root, self.cfg)
        p = self.plan(freeze=True)
        self.record("a")
        self.record("c", "fail")
        d = board.compare_plan(self.root, dict(id=p["id"], reference=["a","c"]))
        self.assertEqual(d["outcomes"], {"a":"pass","c":"fail"})

    def test_document_edited_since_freeze_cannot_satisfy_old_plan(self):
        self.cfg["flow"] = [dict(id="read", name="Read", review=True, document="old")]
        board.configure(self.root, self.cfg)
        def change(action, **kw):
            ticket = board.collect(self.root)["flow"][0]["reviewState"]["ticket"]
            workflow.change(self.root, dict(ticket, action=action, **kw))
        def ready():
            change("approve", edition=1)
            change("ready", keys=["a"])
            ticket = board.collect(self.root)["flow"][0]["reviewState"]["ticket"]
            board.record(self.root,dict(case="a",headline="ok",status="pass",ticket=ticket,
                         versions={"app": self.base},checks=[["pass","saved","yes"]]))
        ready()
        p = self.plan(freeze=True)
        ticket = board.collect(self.root)["flow"][0]["reviewState"]["ticket"]
        self.cfg["flow"][0]["document"] = "new"
        board.configure(self.root, self.cfg, tickets={"read":ticket})
        ready()
        d = board.compare_plan(self.root, dict(id=p["id"], reference=[]))
        self.assertNotIn("a", d["outcomes"])
