"""Model-independent acceptance tests for the real handoff and release gates."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_live import fake
from harness import Controller
from render import ASSETS
from roles import SCHEMAS, Stop, instructions
from worker import codex


class RoleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.calls = []

    def drive(self, mutate=None, action="edit", team=True, files=None):
        def agent(role, data, *args):
            self.calls.append((role, data))
            reply = fake(role, data, *args)
            if mutate:
                mutate(role, data, reply)
            return reply

        self.c = Controller(ASSETS / "example.json", self.root / str(len(self.calls)),
                            agent=agent, files=files, check=ASSETS.parent / "scripts/example_check.py")
        self.c.submit(dict(action=action, team=team, base=self.c.base, serial=0,
                           notes=[dict(context="页面", text="改按钮")]))
        self.c.thread.join(6)
        self.assertFalse(self.c.thread.is_alive())
        return self.c.view()

    def refuse(self, role, update, action="edit"):
        def mutate(name, data, reply):
            if name == role:
                update(reply)
        view = self.drive(mutate, action)
        self.assertEqual(self.calls[-1][0], role)
        self.assertEqual(view["status"], "blocked")
        self.assertIsNone(view["pending"])
        self.assertFalse((self.c.folder / "accepted.json").exists())

    def test_team_handoffs(self):
        v = self.drive()
        self.assertEqual(v["status"], "ready")
        self.assertEqual([r for r, _ in self.calls], ["lead", "investigate", "plan", "ux", "testing", "review"])
        self.assertEqual(len({d["ticket"] for _, d in self.calls}), 6)
        _, _, plan, edit, _, review = [d for _, d in self.calls]
        self.assertEqual(plan["investigation"]["evidence"][0]["quote"], "查看终审")
        self.assertEqual(edit["plan"]["cases"], review["plan"]["cases"])
        self.assertNotIn("summary", review)
        self.assertEqual(review["candidate"], v["pending"])
        self.assertTrue(self.c.can_accept())
        self.assertFalse((self.c.folder / "accepted.json").exists())

    def test_no_scope_downgrade(self):
        path = self.root / "item"
        path.write_text("test")
        self.drive(team=False, files={"item": path})
        self.assertEqual(self.calls[1][0], "investigate")
        self.assertNotIn("file:item", self.calls[1][1]["references"])
        self.calls.clear()
        self.root = self.root / "short"
        self.drive(team=False)
        self.assertEqual([r for r, _ in self.calls], ["lead", "ux", "testing", "review"])

    def test_invented_or_missing_evidence(self):
        for evidence in [[], [dict(ref="absent", quote="真实")],
                         [dict(ref="designs/0/5", quote="不存在的文字")]]:
            self.refuse("investigate", lambda r: r.update(evidence=evidence))

    def test_cannot_drop_duplicate_or_replace_criteria(self):
        self.refuse("plan", lambda r: r["cases"].pop())
        self.refuse("plan", lambda r: r["cases"].append(r["cases"][0]))
        self.refuse("plan", lambda r: r["cases"][0].update(id="invented"))
        self.refuse("plan", lambda r: r.update(boundary=" "))

    def test_no_agent_can_attest_for_another(self):
        self.refuse("investigate", lambda r: r.update(changes=[]), "ask")
        self.refuse("investigate", lambda r: r.update(ticket="other"))
        self.refuse("plan", lambda r: r.update(changes=[]))
        self.refuse("ux", lambda r: r.update(status="pass"))
        self.refuse("ux", lambda r: r.update(results=[]))
        self.refuse("review", lambda r: r.update(candidate="yesterday"))
        self.refuse("review", lambda r: r.update(changes=[]))

    def test_blocked_role_stops_chain(self):
        self.refuse("investigate", lambda r: r.update(status="blocked"))
        self.refuse("review", lambda r: r.update(status="blocked"))

    def test_returned_evidence_must_be_in_original_input(self):
        def mutate(role, data, reply):
            if role == "investigate":
                data["references"]["fake"] = "假设"
                reply["evidence"] = [dict(ref="fake", quote="假设")]
        self.assertEqual(self.drive(mutate)["status"], "blocked")

    def test_review_always_tracks_new_attempt(self):
        def retry(role, data, reply):
            if role == "review" and len(self.calls) == 6:
                reply.update(status="repair")
        view = self.drive(retry)
        self.assertEqual(view["status"], "ready")
        self.assertEqual([r for r, _ in self.calls].count("review"), 2)
        self.assertNotEqual(self.calls[5][1]["candidate"], view["pending"])
        self.assertEqual(self.calls[-1][1]["candidate"], view["pending"])
        self.assertEqual(view["jobs"][0]["repairs"], 1)

    def test_changed_candidate_or_rules_void_acceptance(self):
        v = self.drive()
        req = dict(action="accept", base=self.c.base, serial=v["serial"], candidate=v["pending"])
        with patch.object(self.c, "role_version", return_value="new"):
            with self.assertRaises(ValueError):
                self.c.submit(req)
        self.c.state["pending"]["project"]["summary"] = "不同版本"
        with self.assertRaises(ValueError):
            self.c.submit(req)

    def test_worker_loads_only_own_role(self):
        for role in SCHEMAS:
            task = dict(ticket="one", candidate="this")
            def inspect(args, root, message, *_):
                self.assertEqual(args[args.index("-s")+1], "read-only")
                self.assertIn("shell_tool", args)
                self.assertIn("multi_agent", args)
                text = (root / "AGENTS.md").read_text()
                self.assertEqual(text, instructions(role))
                self.assertIn(text, message.decode())
                for other in SCHEMAS:
                    rule = (ASSETS / "roles" / other / "AGENTS.md").read_text().strip()
                    self.assertEqual(rule in text, other == role)
                (root / "reply.json").write_text(json.dumps({"summary": "ok"}))
                return 0, b""
            with patch("worker.execute", side_effect=inspect):
                codex(role, task, None, None)
        with self.assertRaises(Stop):
            instructions("../edit")
        with patch("roles.ASSETS", self.root), self.assertRaises(Stop):
            instructions("review")

    def test_outdated_candidate_quarantined_on_restart(self):
        self.drive()
        with patch.object(Controller, "role_version", return_value="new"):
            restarted = Controller(self.c.path, self.c.folder, agent=fake, check=self.c.check)
            view = restarted.view()
            self.assertEqual(view["status"], "blocked")
            self.assertIsNone(view["pending"])
            self.assertEqual(view["project"]["designs"][0][5], "查看终审")
