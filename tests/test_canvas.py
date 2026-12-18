"""Canvas integrity and migration tests."""
import tempfile
import unittest
from pathlib import Path
import board


class CanvasTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = dict(title="Demo", flow=[
            dict(name="Save", logic=[dict(id="click", name="Click", next=[["disk", "yes"]]),
                                     dict(id="disk", name="Persist")]),
            dict(name="Empty")],
            cases={"a": dict(name="A", node=0, expect="A", watch={}, steps=["disk"]),
                   "b": dict(name="B", node=0, expect="B", watch={})})
        self.save()

    def save(self):
        board.configure(self.root, self.cfg)

    def submit(self, key, status="pass", check="pass"):
        board.record(self.root, dict(case=key, status=status, headline="Example",
                                     versions={}, checks=[[check, "Read", "Result"]]))

    def data(self):
        return board.collect(self.root)

    def test_partial_and_failure(self):
        self.submit("a")
        b = self.data()
        self.assertEqual(b["flow"][0]["status"], "partial")
        self.assertEqual(b["flow"][1]["status"], "unverified")
        self.assertEqual(b["cases"]["a"]["steps"], ["disk"])
        self.submit("b", "fail", "fail")
        self.assertEqual(self.data()["flow"][0]["status"], "fail")
        self.submit("b")
        self.assertEqual(self.data()["flow"][0]["status"], "pass")
        self.assertEqual(len(self.data()["cases"]["b"]["history"]), 2)

    def test_stale_and_warning(self):
        self.submit("a")
        self.submit("b")
        self.cfg["cases"]["a"]["expect"] = "new"
        self.save()
        b = self.data()
        self.assertEqual(b["flow"][0]["status"], "stale")
        self.assertEqual(board.brief(b)["cases"]["a"]["current_status"], "stale")
        self.assertEqual(b["cases"]["a"]["history"][0]["status"], "pass")
        self.submit("a", "blocked", "blocked")
        self.assertEqual(self.data()["flow"][0]["status"], "blocked")

    def test_mixed_checks(self):
        board.record(self.root, dict(case="a", status="pass", headline="Check",
                     versions={}, checks=[["pass", "Read", "OK"], ["warn", "Write", "Unknown"]]))
        self.assertEqual(self.data()["cases"]["a"]["status"], "partial")

    def test_dangling_reference(self):
        self.cfg["cases"]["a"]["steps"] = ["unknown"]
        with self.assertRaises(ValueError):
            self.save()

    def test_legacy_and_no_runs(self):
        self.cfg.pop("flow")
        self.cfg["cases"]["a"].pop("steps")
        self.save()
        self.assertEqual(self.data()["flow"][0]["status"], "unverified")

    def test_logic_changes_invalidate_earlier_evidence(self):
        self.submit("a")
        self.cfg["flow"][0]["logic"][0]["x"] = 2
        self.save()
        self.assertEqual(self.data()["cases"]["a"]["status"], "pass")
        self.cfg["flow"][0]["logic"][0]["desc"] = "New rule"
        self.save()
        self.assertEqual(self.data()["cases"]["a"]["status"], "stale")

    def test_conflicting_observation(self):
        with self.assertRaises(ValueError):
            board.record(self.root, dict(case="a", status="pass", versions={}, headline="OK",
                         checks=[["pass", "Read", "Result"]], observations={"disk": ["fail", "IO"]}))
