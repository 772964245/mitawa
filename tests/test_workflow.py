"""Behaviour contracts for project and requirement isolation."""
from pathlib import Path
import tempfile
import unittest

import board
from backend import storage, workflow


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = dict(title="Reading", flow=[dict(id="p", name="Save", review=True)],
                        cases={k: dict(watch={}, name=k, expect=k, node=0) for k in ("a","b","c")})
        board.configure(self.root, self.cfg)

    def state(self):
        return board.collect(self.root)["flow"][0]["reviewState"]

    def change(self, action, **kw):
        workflow.change(self.root, dict(self.state()["ticket"], action=action, **kw))

    def edit(self, key, expect):
        self.cfg["cases"][key]["expect"] = expect
        board.configure(self.root, self.cfg, tickets={"p": self.state()["ticket"]})

    def run_a(self, **extra):
        board.record(self.root, dict(case="a", headline="saved", status="pass", versions={},
                                     checks=[["pass","saved","yes"]], **extra))

    def test_typo_then_rule_change(self):
        self.change("approve", edition=1)
        self.change("ready", keys=["a"])
        page = self.cfg["flow"][0]
        for name in ("Saev", "Save"):
            page["name"] = name
            self.edit("a", "a")
            self.assertFalse(self.state()["pending"])
        self.assertIn("Saev → Save", board.render(self.root)[1])
        self.edit("a", "Save only when signed in")
        self.assertEqual(self.state()["pending"], ["a"])
        with self.assertRaises(ValueError):
            board.run_case(self.root, "a", {}, self.fail)

    def test_draft_history_and_scope(self):
        self.change("fork")
        page = self.cfg["flow"][0]
        page.update(name="Notes", desc="Select text to add a note", decisions="Keep drafts?",
                    policy="Private", document="On timeout keep the editor open", source="Spec §4")
        self.cfg["cases"]["a"]["input"] = "Timeout"
        for text in ("Web", "Web and H5", "Save private note"):
            self.edit("a", text)
        state = self.state()
        self.assertEqual(state["versions"], [1, 2])
        self.assertEqual(len([v for v in state["log"] if v["action"] == "edit" and v["at"]]), 3)
        html = board.render(self.root)[1]
        for field in ("desc", "decisions", "document", "source", "policy"):
            self.assertIn(page[field], html)
        self.assertTrue(all(c["phase"] == "review" for c in board.collect(self.root)["cases"].values()))
        self.assertIsNone(state["selected"])
        self.assertNotIn("document", workflow.preview(self.root, "p", 1)["page"])
        self.change("approve", edition=2)
        self.change("ready", keys=["a"])
        self.change("building", keys=["c"])
        old = self.state()["ticket"]
        page["name"] = "Corrected title"
        self.edit("a", "Save private note")
        self.assertFalse(self.state()["pending"])
        self.edit("a", "Save shared note")
        self.assertEqual(self.state()["pending"], ["a"])
        self.assertEqual(self.state()["phases"]["c"], "building")
        with self.assertRaises(storage.LayoutConflict):
            self.run_a(ticket=old)
        self.change("fork")
        self.edit("a", "Share with team")
        self.assertEqual(self.state()["versions"], [1, 2, 3])
        self.assertIsNone(self.state()["selected"])
        self.assertEqual(workflow.preview(self.root, "p", 2)["cases"]["a"]["expect"], "Save shared note")

    def test_approval_does_not_hide_loss_and_late_report_stays_local(self):
        other = self.root / "other"
        board.configure(other, self.cfg)
        self.change("approve", edition=1)
        self.change("ready", keys=["a","b"])
        ticket = self.state()["ticket"]
        before = board.collect(other)
        report = dict(case="a", status="fail", versions={}, ticket=ticket,
                      headline="Note lost after refresh", checks=[["fail","restore","empty"]])
        with self.assertRaises(storage.LayoutConflict):
            board.record(other, report)
        board.record(self.root, report)
        self.assertEqual(before, board.collect(other))
        data = board.collect(self.root)
        self.assertEqual(self.state()["selected"], 1)
        self.assertEqual(board.brief(data)["reaccept"], ["a"])
        self.assertEqual(data["cases"]["b"]["status"], "unverified")
        self.assertEqual(data["cases"]["a"]["history"][0]["headline"], report["headline"])
        self.change("trash")
        self.assertFalse(board.brief(board.collect(self.root))["cases"])
        self.change("restore")
        self.assertEqual(self.state()["pending"], ["a", "b", "c"])
        self.assertEqual(board.collect(self.root)["cases"]["a"]["status"], "fail")

    def test_approve_older_and_preserve_versions(self):
        self.change("fork")
        self.edit("a", "new")
        self.edit("a", "newer")
        self.assertEqual(self.state()["versions"], [1,2])
        self.change("approve", edition=1)
        self.assertEqual(board.collect(self.root)["cases"]["a"]["expect"], "a")
        self.assertEqual(workflow.preview(self.root, "p", 2)["cases"]["a"]["expect"], "newer")
        self.assertEqual(self.state()["selected"], 1)
        self.assertEqual(board.brief(board.collect(self.root))["reviews"]["p"]["selected"], 1)

    def test_approval_and_case_status(self):
        with self.assertRaises(ValueError):
            self.run_a(ticket=self.state()["ticket"])
        self.change("approve", edition=1)
        with self.assertRaises(ValueError):
            self.run_a()
        self.change("ready", keys=["a","b"])
        self.run_a(ticket=self.state()["ticket"])
        self.assertEqual([c["lane"] for c in board.collect(self.root)["cases"].values()],
                         ["accepted","verify","todo"])
        self.edit("b","changed")
        self.assertEqual(self.state()["pending"], ["b"])
        self.assertEqual(board.collect(self.root)["cases"]["a"]["lane"], "accepted")
        with self.assertRaises(ValueError):
            self.change("ready", keys=["b"])

    def test_document_edit_blocks_work_and_rejects_old_evidence(self):
        page = self.cfg["flow"][0]
        page["document"] = "Only the author can edit"
        self.edit("a", "save")
        self.change("approve", edition=1)
        self.change("ready", keys=["a", "b"])
        old = self.state()["ticket"]
        self.run_a(ticket=old)
        page["document"] = "Anyone can edit"
        self.edit("a", "save")
        state = self.state()
        self.assertEqual(set(state["pending"]), {"a", "b", "c"})
        self.assertEqual(state["phases"], {})
        self.assertEqual(state["versions"], [1])
        for action in ("building", "ready"):
            with self.assertRaises(ValueError):
                self.change(action, keys=["a"])
        for ticket in (old, state["ticket"]):
            with self.assertRaises(storage.LayoutConflict):
                self.run_a(ticket=ticket)
        calls = []
        with self.assertRaises(storage.LayoutConflict):
            board.run_case(self.root, "a", {}, lambda *args: calls.append(args))
        self.assertFalse(calls)
        case = board.collect(self.root)["cases"]["a"]
        self.assertEqual((case["phase"], case["status"]), ("review", "stale"))
        self.assertIn("规格原文改变", case["alerts"])
        self.assertEqual(case["history"][0]["status"], "pass")
        self.change("approve", edition=1)
        self.change("ready", keys=["a"])
        self.assertEqual(board.collect(self.root)["cases"]["a"]["lane"], "verify")
        self.run_a(ticket=self.state()["ticket"])
        case = board.collect(self.root)["cases"]["a"]
        self.assertEqual((case["lane"], len(case["history"])), ("accepted", 2))
        page["document"] = "Editors only"
        self.edit("a", "save")
        self.change("approve", edition=1)
        self.change("ready", keys=["a"])
        board.record(self.root, dict(case="a", status="blocked", headline="offline",
                                     versions={}, ticket=self.state()["ticket"]))
        self.assertEqual(board.collect(self.root)["cases"]["a"]["status"], "blocked")

    def test_document_add_remove_and_unrelated_page(self):
        self.cfg["flow"].append(dict(id="other", name="Other", review=True))
        self.cfg["cases"]["c"]["node"] = 1
        self.edit("a", "save")
        other = board.collect(self.root)["flow"][1]["reviewState"]["ticket"]
        workflow.change(self.root, dict(other, action="approve", edition=1))
        self.change("approve", edition=1)
        self.change("ready", keys=["a"])
        self.run_a(ticket=self.state()["ticket"])
        page = self.cfg["flow"][0]
        page.update(x=14, name="Save note")
        self.edit("a", "save")
        self.assertEqual(board.collect(self.root)["cases"]["a"]["lane"], "accepted")
        page["document"] = "Private"
        self.edit("a", "save")
        self.assertEqual(set(self.state()["pending"]), {"a", "b"})
        self.change("approve", edition=1)
        del page["document"]
        self.edit("a", "save")
        self.assertEqual(set(self.state()["pending"]), {"a", "b"})
        self.assertFalse(board.collect(self.root)["flow"][1]["reviewState"]["pending"])


    def test_restore_requires_review(self):
        self.change("approve", edition=1)
        old = self.state()["ticket"]
        self.change("trash")
        self.assertTrue(self.state()["trashed"])
        with self.assertRaises(ValueError):
            self.run_a(ticket=old)
        self.change("restore")
        self.assertFalse(self.state()["trashed"])
        self.assertIsNone(self.state()["selected"])
        with self.assertRaises(ValueError):
            self.change("restore")
        with self.assertRaises(ValueError):
            workflow.change(self.root, dict(old, action="approve",edition=1))
        self.assertEqual(len(board.collect(self.root)["flow"]), 1)


    def test_ticket_and_partial_approval(self):
        old = self.state()["ticket"]
        self.change("approve", edition=1)
        self.change("ready", keys=["a"])
        self.run_a(ticket=self.state()["ticket"])
        self.edit("b", "do not share")
        with self.assertRaises(storage.LayoutConflict):
            workflow.change(self.root, dict(old, action="approve", edition=1))
        self.assertIn("b → do not share", str(self.state()["log"]))
        self.change("fork")
        self.assertIsNone(self.state()["selected"])
        self.assertEqual(board.collect(self.root)["cases"]["a"]["history"], [])
        self.change("approve",edition=1)
        self.assertEqual(board.collect(self.root)["cases"]["a"]["lane"], "accepted")

    def test_cross_project_and_conflicting_updates(self):
        other = self.root / "other"
        board.configure(other, self.cfg)
        foreign = board.collect(other)["flow"][0]["reviewState"]["ticket"]
        with self.assertRaises(storage.LayoutConflict):
            workflow.change(self.root,dict(foreign,action="approve",edition=1))
        old = self.state()["ticket"]
        self.edit("a","private")
        with self.assertRaises(storage.LayoutConflict):
            board.configure(self.root,self.cfg,tickets={"p":old})
        self.assertEqual(board.collect(other)["cases"]["a"]["expect"],"a")
        self.assertEqual(self.state()["versions"],[1])

    def test_prevent_writes_after_trash(self):
        self.change("approve",edition=1)
        self.change("ready",keys=["a"])
        saved = self.state()["ticket"]
        self.run_a(ticket=saved)
        self.change("trash")
        self.assertFalse(board.brief(board.collect(self.root))["cases"])
        with self.assertRaises(ValueError):
            self.edit("b","must not persist")
        with self.assertRaises(ValueError):
            self.run_a(ticket=saved)
        self.change("restore")
        self.assertEqual(board.collect(self.root)["cases"]["b"]["expect"],"b")
        self.assertEqual(len(board.collect(self.root)["cases"]["a"]["history"]),1)
        self.assertEqual(board.collect(self.root)["cases"]["a"]["lane"],"todo")

    def test_restore_positions_per_platform(self):
        uid = self.state()["ticket"]["workspace"]
        for mode, x in [("web",20),("h5",50)]:
            storage.save_layout(self.root,dict(workspace=uid,scope=[mode,"",""],generation=0,
                                                positions=[["p",x,0]],camera=[x,0,1]))
        state = dict(platform="h5",scope=["h5","",""],tab=0,expanded=["reading"])
        req = dict(workspace=uid,serial=0,state=state)
        self.assertEqual(workflow.save_navigation(self.root,req),1)
        with self.assertRaises(storage.LayoutConflict):
            workflow.save_navigation(self.root,req)
        with storage.connect(self.root) as db:
            self.assertEqual(workflow.navigation(db),dict(state,serial=1))
            self.assertEqual([v["positions"][0][1] for v in storage.layouts(db)["views"]],[20,50])

    def test_registry_and_http_isolation(self):
        import http.client
        import threading
        import json
        other = self.root / "other"
        board.configure(other,dict(self.cfg,title="Other board"))
        uid = workflow.register(self.root,other)
        server = board.make_server(self.root,0)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,args=(.01,),daemon=True).start()
        self.addCleanup(server.shutdown)
        host = f"127.0.0.1:{server.server_port}"

        def request(route,obj=None,origin=None):
            client = http.client.HTTPConnection(host,timeout=4)
            self.addCleanup(client.close)
            if obj:
                client.request("POST",route,json.dumps(obj),
                               {"Origin":origin or "http://"+host,"Content-Type":"application/json"})
            else:
                client.request("GET",route)
            r = client.getresponse()
            return r.status,r.read().decode()

        path = "/p/"+uid+"/"
        self.assertEqual(len(json.loads(request("/projects")[1])),2)
        self.assertEqual(json.loads(request(path+"board.json")[1])["title"],"Other board")
        old = dict(self.state()["ticket"],action="trash")
        self.assertEqual(request(path+"review",old)[0],409)
        self.assertEqual(request("/review",old,"https://outside.invalid")[0],403)
        self.assertEqual(request("/review",old)[0],200)
        self.assertEqual(request("/review",old)[0],409)
        self.assertFalse(board.collect(other)["flow"][0]["reviewState"]["trashed"])
        other.rename(self.root/"moved")
        self.assertEqual(request(path)[0],503)
        self.assertFalse(other.exists())
        self.assertEqual(request("/")[0],200)

    def test_upgrade_v3_backups_and_recovery(self):
        import sqlite3
        from contextlib import closing
        from unittest.mock import patch
        d = self.root/"old"
        d.mkdir()
        path = d/storage.NAME
        with closing(sqlite3.connect(path,isolation_level=None)) as db:
            storage.migrate(db,path,3)
            storage.save_project(db,self.cfg,"legacy")
            uid = workflow.identity(db)
        broken = storage.MIGRATIONS[:3]+(storage.MIGRATIONS[3]+("BAD SQL",),)
        with patch.object(storage,"MIGRATIONS",broken), self.assertRaises(sqlite3.OperationalError):
            board.collect(d)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(storage.schema_version(db),3)
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='reviews'").fetchone())
        with storage.connect(d) as db:
            self.assertEqual(workflow.identity(db),uid)
            self.assertEqual(storage.latest(db),1)
        for bak in d.glob("*.bak"):
            with closing(sqlite3.connect(bak)) as db:
                self.assertEqual(storage.schema_version(db),3)
                self.assertEqual(storage.project(db)["title"],"Reading")


    def test_platform_evidence_and_selective_rule_change(self):
        node = self.cfg["flow"][0]
        node["logic"] = [dict(id="web",name="Desktop"),dict(id="h5",name="Mobile")]
        for k,platform in (("a","web"),("b","h5")):
            self.cfg["cases"][k].update(steps=[platform],platform=platform)
        self.edit("b","mobile copy")
        self.change("approve",edition=1)
        self.change("ready",keys=["a","b"])
        self.run_a(ticket=self.state()["ticket"])
        before = board.collect(self.root)
        self.assertEqual(before["cases"]["b"]["lane"],"verify")
        self.assertNotEqual(before["flow"][0]["status"],"pass")
        node["logic"][1]["desc"] = "New mobile action"
        self.edit("b","mobile copy")
        self.assertEqual(self.state()["pending"],["b"])
        self.assertEqual(board.collect(self.root)["cases"]["a"]["lane"],"accepted")

    def test_trash_during_execution_cannot_record(self):
        self.change("approve",edition=1)
        self.change("ready",keys=["a"])

        def adapter(key, run):
            self.change("trash")
            return 0,dict(headline="late",status="pass",checks=[["pass","saved","yes"]])

        with self.assertRaises(storage.LayoutConflict):
            board.run_case(self.root,"a",{},adapter)
        with storage.connect(self.root) as db:
            self.assertFalse(storage.runs(db))

    def test_pre_review_runner_never_starts(self):
        attempts = []
        with self.assertRaises(storage.LayoutConflict):
            board.run_case(self.root,"a",{},lambda *args: attempts.append(args))
        self.assertFalse(attempts)
