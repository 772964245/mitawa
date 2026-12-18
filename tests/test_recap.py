"""Exercise delivery attribution with real Git commits and SQLite history."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import board
from backend import storage


class RecapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.base = self.commit("First (#1)")
        self.tip = self.commit("Fix (#2)")
        self.cfg = dict(title="Review", repos={"app": {"path": str(self.repo), "github": "sample/app"}},
                        cases={"a": dict(name="Restore", expect="restored", watch={"app": ["entry"]})})
        board.configure(self.root, self.cfg)

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Demo", "-c",
            "user.email=demo@example.invalid", "-c", "commit.gpgsign=false",
            "-c", "core.hooksPath=/dev/null", *args], cwd=self.repo, text=True).strip()

    def commit(self, title):
        (self.repo / "entry").write_text(title)
        self.git("add", ".")
        self.git("commit", "-qm", title)
        return self.git("rev-parse", "HEAD")

    def record(self, status="pass", sha=None, **details):
        board.record(self.root, dict(case="a", versions={"app": sha or self.tip}, status=status,
            headline="result", checks=[[status, "check", "observed"]], details=details))

    def register(self):
        self.cfg["deliveries"] = [
            dict(repo="app", sha=self.base, pr=1),
            dict(repo="app", sha=self.tip, pr=2, changes=[dict(case="a", intent="restore", kind="fix")])]
        board.configure(self.root, self.cfg)

    def data(self):
        return board.collect(self.root)

    def test_report_without_code_anchor(self):
        self.record(pr="https://github.com/sample/app/pull/2")
        self.assertEqual(board.brief(self.data())["cases"]["a"]["prs"], ["sample/app#2"])
        self.assertEqual(self.data()["cases"]["a"]["pulls"][0]["role"], "tested")

    def test_mention_does_not_confirm_or_leak_cross_repo(self):
        self.record(pr="https://github.com/sample/app/pull/123")
        self.record(pr="https://github.com/elsewhere/app/pull/2")
        self.record(pr="javascript:alert(1)")
        self.record(pr={"number": 2})
        b = self.data()
        self.assertEqual(board.brief(b)["cases"]["a"]["prs"], [])
        self.assertEqual([x["role"] for x in b["cases"]["a"]["pulls"]], ["mention"])

    def test_history_and_matching_receipts_only(self):
        self.register()
        self.cfg["deliveries"][1].update(ci=dict(sha=self.base, result="success", run=10))
        board.configure(self.root, self.cfg)
        self.record(sha=self.base)
        b = self.data()
        point = b["recap"]["app"][1]
        self.assertNotIn("ci", point)
        self.assertEqual(point["changes"][0]["state"], "unverified")
        self.record("fail")
        b = self.data()
        self.assertEqual(b["recap"]["app"][1]["changes"][0]["state"], "fail")
        self.assertIn("fix", [p["role"] for p in b["cases"]["a"]["pulls"]])

    def test_human_acceptance_never_masks_failure(self):
        self.register()
        self.record(automated=False, decision="accepted")
        self.assertEqual(self.data()["recap"]["app"][1]["gaps"][0]["state"], "waiting")
        self.record("fail")
        self.record(automated=False, decision="accepted")
        point = self.data()["recap"]["app"][1]
        self.assertEqual(point["gaps"][0]["state"], "fail")
        self.assertTrue(point["gaps"][0]["manual"])
        self.record()
        self.assertFalse(self.data()["recap"]["app"][1]["gaps"])

    def test_ci_does_not_cover_up_behavior_drift(self):
        self.register()
        self.cfg["deliveries"][1].update(ci=dict(sha=self.tip, result="success", run=10))
        self.cfg["cases"]["a"]["expect"] = "Only the author can edit"
        board.configure(self.root, self.cfg)
        board.record(self.root, dict(case="a", versions={"app": self.tip}, status="fail",
                     headline="Another user can edit", checks=[["fail","permissions","editable"]]))
        data = self.data()
        point = data["recap"]["app"][1]
        self.assertEqual(point["ci"]["result"], "success")
        self.assertEqual(point["changes"][0]["state"], "fail")
        self.assertEqual(point["gaps"][0]["case"], "a")
        self.assertEqual(data["cases"]["a"]["history"][0]["criteria"], "Only the author can edit")
        self.record()
        self.commit("Follow-up (#3)")
        self.assertEqual(self.data()["cases"]["a"]["status"], "retained")

    def test_cold_start_and_local_change(self):
        self.assertFalse(self.data()["recap"]["app"])
        (self.repo / "untracked").write_text("new")
        b = self.data()
        self.assertTrue(b["unmapped"])
        self.assertEqual(b["cases"]["a"]["status"], "unverified")

    def test_wrong_pr_and_missing_commit_not_trusted(self):
        self.register()
        self.cfg["deliveries"][1]["pr"] = 99
        board.configure(self.root, self.cfg)
        self.assertEqual(len(self.data()["recap"]["app"]), 1)
        self.cfg["deliveries"][1]["sha"] = "0"*40
        board.configure(self.root, self.cfg)
        self.assertEqual(len(self.data()["recap"]["app"]), 1)

    def test_history_does_not_rewrite_old_report(self):
        self.register()
        self.record()
        self.cfg["cases"]["a"]["expect"] = "different"
        board.configure(self.root, self.cfg)
        b = self.data()
        self.assertEqual(b["cases"]["a"]["status"], "stale")
        self.assertEqual(b["recap"]["app"][1]["changes"][0]["state"], "pass")
        with storage.connect(self.root) as db:
            self.assertEqual(storage.runs(db)[0]["criteria"], "restored")


    def test_judgment_and_missing_evidence_are_distinct(self):
        self.register()
        self.assertEqual(self.data()["recap"]["app"][1]["gaps"][0]["state"], "unverified")
        self.cfg["judgmentCases"] = ["a"]
        board.configure(self.root, self.cfg)
        self.record(automated=False, decision="accepted")
        self.assertEqual(self.data()["recap"]["app"][1]["counts"], {"pass": 1, "manual": 1})

    def test_wrong_order_cannot_form_a_range(self):
        self.register()
        self.cfg["deliveries"].reverse()
        board.configure(self.root, self.cfg)
        b = self.data()
        self.assertEqual(len(b["recap"]["app"]), 1)
        self.assertTrue(b["recapWarnings"])

    def test_new_plan_keeps_previous_comparison_available(self):
        self.record()
        plan = board.plan(self.root, freeze=True)
        self.record("fail")
        comparison = board.compare_plan(self.root, dict(id=plan["id"], reference=["a"]))
        self.record(replay=plan["id"])
        board.plan(self.root, freeze=True, label="later")
        b = self.data()
        self.assertEqual(b["replays"][plan["id"]]["comparison"], comparison)

    def test_verified_receipts_and_unrelated_runs(self):
        self.register()
        self.cfg["deliveries"][1].update(ci=dict(sha=self.tip, result="success", run=10),
                                         installed=dict(sha=self.base, at="earlier"))
        board.configure(self.root, self.cfg)
        self.record("fail", sha=self.base)
        self.record()
        first, second = self.data()["recap"]["app"]
        self.assertEqual(first["gaps"][0]["state"], "fail")
        self.assertEqual(second["gaps"], [])
        self.assertEqual(second["ci"]["run"], 10)
        self.assertNotIn("installed", second)

    def test_invalid_policy_does_not_replace_project(self):
        self.register()
        self.cfg["deliveries"][0]["sha"] = "--help"
        with self.assertRaises(ValueError):
            board.configure(self.root, self.cfg)
        self.assertEqual(len(self.data()["recap"]["app"]), 2)


    def test_summary_separates_report_hints_and_delivery(self):
        self.register()
        self.record(pr="https://github.com/sample/app/pull/456")
        item = board.brief(self.data())["cases"]["a"]
        self.assertEqual(item["delivery_prs"], ["sample/app#2"])
        self.assertEqual(item["reported_prs"], ["sample/app#456"])

    def test_non_object_report_details_are_optional(self):
        board.record(self.root, dict(case="a", versions={"app": self.tip}, status="pass",
                     headline="ok", checks=[["pass", "case", "ok"]], details="legacy"))
        self.assertEqual(self.data()["cases"]["a"]["pulls"], [])

    def test_shared_path_with_prior_evidence_retains_acceptance(self):
        self.cfg["cases"]["b"] = dict(name="Other", expect="ok", watch={"app": ["entry"]})
        board.configure(self.root, self.cfg)
        self.record()
        (self.repo / "entry").write_text("shared change")
        b = self.data()
        self.assertEqual(b["cases"]["a"]["lane"], "accepted")
        self.assertEqual(b["cases"]["a"]["status"], "retained")
        self.assertEqual(board.brief(b)["cases"]["a"]["lane"], "accepted")
        self.assertEqual(b["cases"]["b"]["lane"], "verify")
        self.assertNotIn("a", b["selection"]["selected"])
        sha = self.commit("Shared change")
        replay = board.plan(self.root, targets={"app": sha})
        self.assertIn("a", replay["selected"])
        (self.repo / "outside").write_text("unknown")
        self.assertEqual(self.data()["selection"]["unknown"], ["app/outside"])
        self.assertEqual(self.data()["cases"]["a"]["lane"], "accepted")

    def test_shared_direct_risk_and_failure_cannot_be_deferred(self):
        self.cfg["cases"]["b"] = dict(name="Other", expect="ok", watch={"app": ["entry"]})
        board.configure(self.root, self.cfg)
        self.record()
        (self.repo / "entry").write_text("shared change")
        for policy in ({"direct": {"a": {"app": ["entry"]}}}, {"risk": {"app": ["entry"]}}):
            self.cfg["impact"] = policy
            board.configure(self.root, self.cfg)
            data = self.data()
            self.assertIn("a", data["selection"]["selected"])
            self.assertEqual(data["cases"]["a"]["lane"], "accepted")
        self.cfg["impact"] = {}
        board.configure(self.root, self.cfg)
        self.record("fail")
        self.assertEqual(self.data()["cases"]["a"]["lane"], "verify")
        self.record("blocked")
        self.assertEqual(self.data()["cases"]["a"]["lane"], "verify")
        self.record(automated=False, decision="accepted")
        self.assertEqual(self.data()["cases"]["a"]["lane"], "verify")

    def test_exclusive_path_selects_checks_but_only_changed_rules_reopen_acceptance(self):
        self.record()
        (self.repo / "entry").write_text("unique change")
        data = self.data()
        self.assertIn("a", data["selection"]["selected"])
        self.assertEqual(data["cases"]["a"]["lane"], "accepted")
        self.cfg["cases"]["b"] = dict(name="Other", expect="ok", watch={"app": ["entry"]})
        self.cfg["cases"]["a"]["expect"] = "new rule"
        board.configure(self.root, self.cfg)
        self.assertEqual(self.data()["cases"]["a"]["lane"], "verify")


    def test_page_only_checks_its_own_baselines(self):
        self.cfg["flow"] = [dict(id="entry", name="Install", watch={"app": ["entry"]}),
                            dict(id="other", name="Elsewhere")]
        self.cfg["cases"]["b"] = dict(name="Other", expect="ok", watch={"app": ["notes"]}, node=1)
        board.configure(self.root, self.cfg)
        self.record()
        board.record(self.root, dict(case="b", versions={"app": self.base}, status="pass",
                     headline="ok", checks=[["pass", "case", "ok"]]))
        self.assertEqual(self.data()["flow"][0]["hits"], [])
        (self.repo / "entry").write_text("real change")
        self.assertEqual(self.data()["flow"][0]["hits"], ["app/entry"])
