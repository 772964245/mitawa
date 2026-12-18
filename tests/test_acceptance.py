"""Code changes select tests. Only case evidence determines acceptance."""
import unittest

import board
from . import test_recap


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.env = env = test_recap.RecapTests()
        env.setUp()
        self.addCleanup(env.doCleanups)
        env.cfg["flow"] = [dict(id="read", name="Read", watch={"app": ["entry", "page"]})]
        env.cfg["cases"]["b"] = dict(name="Other", expect="ok", watch={"app": ["entry"]})
        env.cfg["impact"] = {"direct": {"a": {"app": ["entry"]}}}
        board.configure(env.root, env.cfg)

    def test_insight_groups_do_not_change_acceptance_or_test_scope(self):
        env = self.env
        env.record()
        scope = board.test_scope(env.cfg, "a")
        previous = env.data()["cases"]["a"]
        env.cfg["insightGroups"] = [dict(question="Read?", rules=[
            dict(name="Available offline", cases=["a"])])]
        board.configure(env.root, env.cfg)
        current = env.data()
        self.assertEqual(current["insightGroups"], env.cfg["insightGroups"])
        self.assertEqual(scope, board.test_scope(env.cfg, "a"))
        for field in ("status", "history", "reaccept", "contract"):
            self.assertEqual(previous[field], current["cases"]["a"][field])

    def test_selecting_tests_is_independent_of_acceptance(self):
        env = self.env
        env.record()
        board.record(env.root, dict(case="b", status="pass", versions={"app": env.tip},
                                   headline="OK", checks=[["pass", "read", "OK"]]))
        tip = env.commit("Another PR (#3)")
        data = env.data()
        self.assertIn("a", data["selection"]["selected"])
        self.assertEqual(data["cases"]["a"]["lane"], "accepted")
        self.assertEqual(data["flow"][0]["status"], "retained")
        self.assertEqual(board.brief(data)["reaccept"], [])
        env.record(sha=tip)
        data = env.data()
        self.assertEqual(data["cases"]["a"]["lane"], "accepted")
        self.assertEqual(data["cases"]["b"]["lane"], "accepted")
        self.assertEqual(board.brief(data)["missing_evidence"], ["b"])
        env.record("fail", sha=tip)
        self.assertEqual(board.brief(env.data())["reaccept"], ["a"])
        env.record(sha=tip)
        self.assertEqual(board.brief(env.data())["reaccept"], [])

    def test_page_only_hit_and_unknown_file_cannot_reopen_passing_case(self):
        env = self.env
        env.cfg["cases"].pop("b")
        board.configure(env.root, env.cfg)
        env.record()
        (env.repo / "page").write_text("new title")
        (env.repo / "outside").write_text("unknown")
        data = env.data()
        self.assertTrue(data["unmapped"])
        self.assertTrue(data["flow"][0]["hits"])
        self.assertEqual(data["flow"][0]["status"], "pass")
        self.assertEqual(data["cases"]["a"]["lane"], "accepted")

    def test_manual_acceptance_survives_drift_but_not_failure_or_rule_change(self):
        env = self.env
        env.record("blocked")
        env.record(automated=False, decision="accepted")
        tip = env.commit("Move files")
        data = env.data()
        self.assertEqual(data["cases"]["a"]["lane"], "accepted")
        self.assertEqual(data["cases"]["a"]["status"], "manual")
        self.assertEqual(board.brief(data)["cases"]["a"]["evidence_status"], "waiting")
        self.assertEqual(data["cases"]["a"]["history"][0]["versions"]["app"], env.tip)
        env.record("fail", sha=tip)
        env.record(sha=tip, automated=False, decision="accepted")
        data = env.data()
        self.assertEqual(data["cases"]["a"]["status"], "fail")
        self.assertEqual(data["flow"][0]["status"], "fail")
        self.assertEqual(board.brief(data)["reaccept"], ["a"])
        env.record(sha=tip)
        env.record(sha=tip, automated=False, decision="accepted")
        env.cfg["cases"]["a"]["expect"] = "new rule"
        board.configure(env.root, env.cfg)
        self.assertEqual(env.data()["cases"]["a"]["status"], "stale")
        self.assertEqual(board.brief(env.data())["reaccept"], ["a"])

    def test_selection_and_failed_sibling_do_not_override_corresponding_pass(self):
        env = self.env
        env.cfg["impact"]["edges"] = {"b": ["a"]}
        board.configure(env.root, env.cfg)
        env.record()
        board.record(env.root, dict(case="b", status="fail", versions={"app": env.tip},
                                   headline="failure", checks=[["fail", "read", "failed"]]))
        data = env.data()
        self.assertIn("a", data["selection"]["selected"])
        self.assertEqual(data["cases"]["a"]["lane"], "accepted")
        self.assertEqual(board.brief(data)["reaccept"], ["b"])

    def test_verified_worktree_is_bound_to_exact_edits(self):
        env = self.env
        path = env.repo / "entry"
        path.write_text("edit")
        def adapter(*args):
            return 0, dict(status="pass", headline="observed", checks=[["pass","check","OK"]])
        board.run_case(env.root, "a", {"app": env.tip}, adapter)
        self.assertEqual(env.data()["cases"]["a"]["lane"], "accepted")
        self.assertNotIn("a", board.plan(env.root)["selected"])
        path.write_text("different edit")
        self.assertEqual(env.data()["cases"]["a"]["status"], "retained")
        env.git("restore", "entry")
        self.assertEqual(env.data()["cases"]["a"]["status"], "retained")
        env.register()
        self.assertEqual(env.data()["recap"]["app"][-1]["changes"][0]["state"], "unverified")

    def test_mutation_during_adapter_cannot_generate_pass(self):
        env = self.env
        def adapter(*args):
            (env.repo / "entry").write_text("changed while running")
            return 0, dict(status="pass", headline="observed", checks=[["pass","check","OK"]])
        self.assertNotEqual(board.run_case(env.root, "a", {"app": env.tip}, adapter), 0)
        self.assertEqual(env.data()["cases"]["a"]["status"], "blocked")

    def test_wrong_checkout_never_runs_adapter(self):
        env = self.env
        calls = []
        code = board.run_case(env.root, "a", {"app": env.base}, lambda *args: calls.append(args))
        self.assertNotEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertEqual(env.data()["cases"]["a"]["status"], "blocked")

    def test_manual_acceptance_and_auto_evidence_are_distinct(self):
        env = self.env
        env.record(automated=False, decision="accepted")
        env.record()
        self.assertEqual(env.data()["cases"]["a"]["status"], "pass")
        env.commit("Unrelated edits in the same file")
        self.assertEqual(env.data()["cases"]["a"]["status"], "manual")
        env.record("fail", sha=env.git("rev-parse", "HEAD"))
        self.assertEqual(board.brief(env.data())["reaccept"], ["a"])

    def test_ci_receipt_does_not_replace_a_case_result(self):
        env = self.env
        env.record()
        sha = env.commit("Fix (#3)")
        env.cfg["deliveries"] = [dict(repo="app", pr=3, sha=sha,
                                      ci=dict(run=123, result="success", sha=sha))]
        board.configure(env.root, env.cfg)
        data = env.data()
        self.assertEqual(data["recap"]["app"][0]["ci"]["result"], "success")
        self.assertEqual(data["cases"]["a"]["lane"], "accepted")
        self.assertFalse(data["cases"]["a"]["reaccept"])
        self.assertEqual(data["cases"]["b"]["status"], "unverified")
        self.assertEqual(board.brief(data)["missing_evidence"], ["a", "b"])

    def test_bulk_change_keeps_acceptance_until_individual_failure(self):
        env = self.env
        keys = [f"case{i}" for i in range(64)]
        env.cfg["cases"] = {k: dict(name=k, expect="ok", watch={"app": ["entry"]}) for k in keys}
        env.cfg["impact"] = {"direct": {k: {"app": ["entry"]} for k in keys}}
        board.configure(env.root, env.cfg)
        for k in keys:
            board.record(env.root, dict(case=k, status="pass", versions={"app": env.tip},
                                       headline="before", checks=[["pass", "read", "OK"]]))
        tip = env.commit("Shared refactor (#3)")
        summary = board.brief(env.data())
        self.assertEqual(summary["reaccept"], [])
        self.assertEqual(summary["regression"], sorted(keys))
        self.assertTrue(all(c["lane"] == "accepted" and c["current_status"] == "retained"
                            and c["versions"]["app"] == env.tip for c in summary["cases"].values()))
        board.record(env.root, dict(case=keys[7], status="fail", versions={"app": tip},
                                   headline="failure", checks=[["fail", "read", "missing"]]))
        self.assertEqual(board.brief(env.data())["reaccept"], [keys[7]])

    def test_blocked_or_incomplete_rerun_cannot_reverse_a_conclusion(self):
        env = self.env
        env.record()
        env.record("blocked")
        a = env.data()["cases"]["a"]
        self.assertEqual(a["status"], "retained")
        self.assertEqual(a["retainedRun"], a["history"][1]["run"])
        self.assertIn("a", board.brief(env.data())["regression"])
        env.record("fail")
        env.record("blocked")
        self.assertEqual(board.brief(env.data())["reaccept"], ["a"])
        board.record(env.root, dict(case="a", status="pass", versions={"app": env.tip},
                     headline="partial", checks=[["pass","A","ok"],["warn","B","missing"]]))
        self.assertEqual(board.brief(env.data())["reaccept"], ["a"])

    def bind(self):
        env = self.env
        env.record()
        cfg = env.cfg
        cfg["impact"]["tests"] = {
            k: dict(scope=board.test_scope(cfg, k), tests=[k, "shared"]) for k in ("a", "b")}
        board.configure(env.root, cfg)
        env.commit("New PR (#3)")
        return env.data()["workspace"]

    def test_batch_binds_results_to_individual_cases_and_skips_missing_tests(self):
        env = self.env
        uid = self.bind()
        passed = ("pass", "read OK")
        outcomes = {"a": passed, "b": ("fail", "not found"), "shared": passed}
        self.assertEqual(board.run_regression(env.root, uid, lambda: outcomes), {"a":"pass","b":"fail"})
        data = env.data()
        self.assertEqual(board.brief(data)["reaccept"], ["b"])
        self.assertEqual(data["cases"]["a"]["history"][0]["versions"]["app"], env.git("rev-parse","HEAD"))
        outcomes["b"] = ("skip", "disabled")
        self.assertEqual(board.run_regression(env.root, uid, lambda: outcomes, keys=["b"]), {})
        self.assertEqual(board.brief(env.data())["reaccept"], ["b"])
        outcomes["b"] = passed
        self.assertEqual(board.run_regression(env.root, uid, lambda: outcomes), {"b":"pass"})
        self.assertEqual(board.brief(env.data())["reaccept"], [])

    def test_changed_rules_and_foreign_workspace_cannot_reuse_bindings(self):
        env = self.env
        uid = self.bind()
        env.cfg["cases"]["a"]["expect"] = "new requirement"
        board.configure(env.root, env.cfg)
        with self.assertRaises(ValueError):
            board.run_regression(env.root, "foreign", self.fail)
        self.assertEqual(board.run_regression(env.root, uid, self.fail, keys=["a"]), {})
        self.assertIn("a", board.brief(env.data())["regression_unmapped"])
        self.assertEqual(board.brief(env.data())["reaccept"], ["a"])

    def test_batch_rejects_late_evidence_and_changed_files(self):
        env = self.env
        uid = self.bind()
        def run():
            (env.repo / "entry").write_text("during test")
            return {"a": ("pass", "OK"), "shared": ("pass", "OK")}
        with self.assertRaises(ValueError):
            board.run_regression(env.root, uid, run)
        def late():
            env.record("fail")
            return run()
        with self.assertRaises(board.storage.LayoutConflict):
            board.run_regression(env.root, uid, late)
        self.assertEqual(board.brief(env.data())["reaccept"], ["a"])

    def test_edit_outside_bound_inputs_does_not_invalidate_local_results(self):
        env = self.env
        uid = self.bind()
        entry = env.repo / "entry"
        entry.write_text("original local change")
        outcomes = {k: ("pass", "read") for k in ["a", "shared"]}
        board.run_regression(env.root, uid, lambda: outcomes, keys=["a"])
        (env.repo / "page").write_text("only the title changed")
        data = env.data()
        case = data["cases"]["a"]
        self.assertTrue(case["unchangedInputs"])
        self.assertNotIn("testedWorktree", case)
        self.assertNotIn("a", board.brief(data)["regression"])
        self.assertEqual(case["status"], "pass")
        entry.write_text("new local change")
        data = env.data()
        self.assertEqual(data["cases"]["a"]["status"], "retained")
        self.assertIn("a", board.brief(data)["regression"])
        env.git("restore", "entry")
        self.assertEqual(env.data()["cases"]["a"]["status"], "retained")
