"""No network or Codex account needed. Use a test worker and the actual supervisor."""
import copy
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace

SKILL = Path(__file__).resolve().parents[1] / "skills" / "mitawa"
sys.path.insert(0, str(SKILL / "scripts"))
from harness import Controller, Stop, apply, check_results
from live import Handler, app
from render import ASSETS, load, render
from worker import execute


def fake(role, data, cancel, report):
    if role == "lead":
        return dict(ticket=data["ticket"], status="ready", summary="派发设计任务", architecture="no", scene="simple",
                    assignments=[dict(role="ux", targets=["designs/0/5"], goal="改按钮")])
    if role == "patrol":
        return dict(ticket=data["ticket"], status="ready", summary="巡检完毕", affected=[])
    if role == "architecture":
        return dict(ticket=data["ticket"], status="ready", summary="技术设计完毕",
                    contract="维持旧版输入", risks="回退风险")
    if role == "integration":
        return dict(ticket=data["ticket"], candidate=data["candidate"], status="pass",
                    contributors=data["contributors"], summary="已集成")
    if role == "testing":
        return dict(ticket=data["ticket"], candidate=data["candidate"], status="pass",
                    ids=[r["id"] for r in data["results"]], summary="已核对观察结果")
    if role == "investigate" and data.get("mode") == "ask":
        return dict(ticket=data["ticket"], summary="分析结果")
    if role == "investigate":
        return dict(ticket=data["ticket"], status="ready", summary="调查完毕",
                    evidence=[dict(ref="designs/0/5", quote="查看终审")])
    if role == "plan":
        return dict(ticket=data["ticket"], status="ready", summary="反例就绪", boundary="重复提交",
                    cases=[dict(id=r[0], scenario=r[1], expected=r[2]) for r in data["project"]["checks"]])
    if role == "review":
        return dict(ticket=data["ticket"], candidate=data["candidate"], status="pass", summary="已核对")
    return {"ticket": data["ticket"], "status": "ready", "summary": "已完成",
            "changes": [{"target": "designs/0/5", "before": "查看终审", "after": "查看审批进度"}]}


class LiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "example.json"
        shutil.copy(ASSETS / "example.json", self.project)
        self.folder = self.root / "state"
        self.check = SKILL / "scripts" / "example_check.py"

    def start(self, agent=fake, **kwargs):
        self.c = Controller(self.project, self.folder, agent=agent, **kwargs)

    def request(self, action="edit", **more):
        view = self.c.view()
        return dict(action=action, serial=view["serial"], base=view["base"],
                    notes=[dict(context="页面", text="改按钮")], **more)

    def run_job(self, action="edit"):
        self.c.submit(self.request(action))
        self.c.thread.join(6)
        self.assertFalse(self.c.thread.is_alive())
        return self.c.view()

    def test_edit_ci_review_reload_and_accept(self):
        self.start(check=self.check)
        v = self.run_job()
        self.assertEqual(v["status"], "ready")
        self.assertTrue(all(c[3] == "pass" for c in v["project"]["checks"]))
        self.assertEqual(v["project"]["designs"][0][5], "查看审批进度")
        self.assertEqual(v["changes"]["text"][0]["before"], "查看终审")
        self.assertEqual(v["changes"]["text"][0]["after"], "查看审批进度")
        self.start(check=self.check)
        with self.assertRaises(ValueError):
            self.c.submit(self.request("accept", candidate="stale"))
        self.c.submit(self.request("accept", candidate=v["pending"]))
        self.assertEqual(self.c.view()["status"], "accepted")
        self.assertEqual(load(self.folder / "accepted.json")["id"], v["pending"])
        self.assertEqual(load(self.project)["designs"][0][5], "查看终审")

    def test_no_project_ci_no_green_and_ask_is_readonly(self):
        self.start()
        v = self.run_job()
        self.assertTrue(all(r[3] == "todo" for r in v["project"]["checks"]))
        asked = self.run_job("ask")
        self.assertEqual(asked["status"], "answered")
        self.assertEqual(asked["project"], v["project"])
        self.assertEqual(asked["pending"], v["pending"])

    def test_ci_failure_then_repair(self):
        def corrected(role, data, *args):
            if role == "lead":
                return dict(ticket=data["ticket"], status="ready", summary="修订文档", architecture="no", scene="simple",
                            assignments=[dict(role="knowledge", targets=["docs/0/2"], goal="更新说明")])
            if role == "knowledge" and data["issues"]:
                return dict(ticket=data["ticket"], status="ready", summary="修正说明", changes=[
                    dict(target="docs/0/2", before="重复点击不重复创建任务", after="重复点击不重复创建任务，保留原记录")])
            if role == "knowledge" and not data["issues"]:
                return dict(ticket=data["ticket"], status="ready", summary="错误修改", changes=[
                    dict(target="docs/0/2", before="重复点击不重复创建任务", after="重复提交")])
            return fake(role, data, *args)
        self.start(corrected, check=self.check)
        v = self.run_job()
        self.assertEqual(v["status"], "ready")
        self.assertEqual(v["jobs"][0]["repairs"], 1)
        self.assertIn("failed", [x["status"] for x in v["events"]])

    def test_retry_limit(self):
        def reject(role, *args):
            if role == "review":
                return dict(ticket=args[0]["ticket"], candidate=args[0]["candidate"], status="repair", summary="需要修正")
            return fake(role, *args)
        self.start(reject)
        v = self.run_job()
        self.assertEqual(v["jobs"][0]["repairs"], 2)
        self.assertEqual(v["status"], "blocked")
        self.assertIsNone(v["pending"])

    def test_stale_baseline_and_replay(self):
        self.start()
        old = self.request()
        v = self.run_job()
        with self.assertRaises(ValueError):
            self.c.submit(old)
        self.project.write_text("{}")
        self.assertTrue(self.c.view()["stale"])
        with self.assertRaises(ValueError):
            self.c.submit(self.request("accept", candidate=v["pending"]))
        with self.assertRaises(ValueError):
            self.start()

    def test_stale_during_review(self):
        def drift(role, *args):
            if role == "review":
                self.project.write_text("{}")
            return fake(role, *args)
        self.start(drift)
        v = self.run_job()
        self.assertIsNone(v["pending"])
        self.assertEqual(v["status"], "blocked")

    def test_superseded_candidate_not_accepted(self):
        self.start()
        old = self.run_job()["pending"]
        self.c.agent = lambda r, d, *a: dict(ticket=d["ticket"], status="blocked", summary="不确定", changes=[])
        self.assertIsNone(self.run_job()["pending"])
        with self.assertRaises(ValueError):
            self.c.submit(self.request("accept", candidate=old))

    def test_concurrent_submission_and_cancel(self):
        entered = threading.Event()

        def hang(role, data, cancel, report):
            entered.set()
            cancel.wait(3)
            return fake(role, data, cancel, report)
        self.start(hang)
        self.c.submit(self.request())
        self.assertTrue(entered.wait(2))
        with self.assertRaises(ValueError):
            self.c.submit(self.request())
        self.c.submit(self.request("cancel"))
        self.c.thread.join(3)
        self.assertEqual(self.c.view()["status"], "cancelled")
        self.assertIsNone(self.c.view()["pending"])

    def test_ci_evidence_required(self):
        template = dict(candidate="a", results=[dict(id="R01", status="pass", actual="observed")])
        for mutation in [dict(candidate="b"), dict(results=[]),
                         dict(results=template["results"] * 2),
                         dict(results=[dict(id="R01", status="skip", actual="none")])]:
            with self.assertRaises(Stop):
                check_results(json.dumps({**template, **mutation}), "a", [["R01"]], 0)
        with self.assertRaises(Stop):
            check_results(json.dumps(template), "a", [["R01"]], 1)

    def test_scope_and_exact_match(self):
        project = load(self.project)
        for key in ["checks/0/3", "stages/0/1", "file:other", "designs/0/7", "../meta"]:
            with self.assertRaises(Stop):
                apply(project, {}, [dict(target=key, before="todo", after="pass")])
        with self.assertRaises(Stop):
            apply(project, {"x": "abc abc"}, [dict(target="file:x", before="abc", after="a")])

    def test_file_candidate_and_ci_mandatory(self):
        src = self.root / "item.txt"
        src.write_text("before")
        with self.assertRaises(ValueError):
            self.start(files={src.name: src})
        def edit_file(role, *args):
            if role == "lead":
                return dict(ticket=args[0]["ticket"], status="ready", summary="修改候选", architecture="no", scene="simple",
                            assignments=[dict(role="backend", targets=["file:item.txt"], goal="处理文本")])
            if role == "backend":
                return dict(ticket=args[0]["ticket"], status="ready", summary="ok", changes=[
                    dict(target="file:item.txt", before="before", after="after")])
            return fake(role, *args)
        self.start(edit_file, files={src.name: src}, check=self.check)
        view = self.run_job()
        self.assertEqual(view["status"], "ready")
        self.assertNotIn("files", view)
        self.assertEqual(self.c.state["pending"]["files"]["item.txt"], "after")
        self.assertEqual(src.read_text(), "before")

    def test_loopback_auth_and_origin(self):
        self.start()
        server = SimpleNamespace(control=self.c, host="127.0.0.1:8000", token="test")
        def route(host=server.host, origin="http://" + server.host, token="test"):
            data = json.dumps(self.request("ask")).encode()
            request = (f"POST /command HTTP/1.1\r\nHost: {host}\r\nOrigin: {origin}\r\n"
                       f"Authorization: Bearer {token}\r\nContent-Type: application/json\r\n"
                       f"Content-Length: {len(data)}\r\n\r\n").encode() + data
            response = io.BytesIO()
            sock = SimpleNamespace(makefile=lambda *_: io.BytesIO(request), sendall=response.write)
            Handler(sock, ("127.0.0.1", 0), server)
            return int(response.getvalue().split()[1])
        self.assertEqual(route(host="bad.test"), 403)
        self.assertEqual(route(origin="null"), 403)
        self.assertEqual(route(token="other"), 403)
        self.assertEqual(route(), 202)
        self.c.thread.join(2)

    def test_interrupt_recovery_and_timeout(self):
        self.start()
        state = copy.deepcopy(self.c.state)
        state["running"] = True
        self.c.store.write_text(json.dumps(state))
        self.start()
        self.assertEqual(self.c.view()["status"], "interrupted")
        with self.assertRaises(Stop):
            execute([sys.executable, "-c", "import time; time.sleep(3)"],
                    self.root, b"", threading.Event(), 0.1)

    def test_modes(self):
        self.start()
        online = app(self.c.view())
        self.assertIn("syncLive()", online)
        self.assertIn("connect-src 'self'", online)
        offline = render(self.c.view()["project"])
        self.assertNotIn("syncLive()", offline)
        self.assertIn("connect-src 'none'", offline)
