"""Persist presentation independently of project definitions and run history."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

import board
from backend import storage


class LayoutTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = dict(title="Library", flow=[
            dict(id="one", name="One", logic=[
                dict(id="first", name="First", children=[dict(id="nested", name="Nested")])]),
            dict(id="two", name="Two")],
            cases={"a": dict(name="Test", expect="yes", watch={})})
        board.configure(self.root, self.cfg)
        self.req = dict(workspace=self.read()["workspace"], scope=["product", "", ""],
                        generation=0, camera=[110.5, -81, 1.4], positions=[["one", -100, 40], ["two", 300, 10]])

    def read(self):
        with storage.connect(self.root) as db:
            return storage.layouts(db)

    def save(self, **kw):
        return storage.save_layout(self.root, dict(self.req, **kw))

    def test_roundtrip_reconfigure_reorder_and_reappear(self):
        original = board.collect(self.root)
        self.assertEqual(self.save(), 1)
        self.assertEqual(original, board.collect(self.root))
        stored = self.read()["views"][0]
        self.assertEqual(stored["camera"], self.req["camera"])
        self.assertEqual(stored["positions"], self.req["positions"])
        first, second = self.cfg["flow"]
        first.update(name="Changed", x=8, y=8)
        self.cfg.update(title="Revised", flow=[second, dict(id="new", name="New"), first])
        board.configure(self.root, self.cfg)
        self.assertEqual(self.read()["views"][0], stored)
        self.cfg["flow"].pop()
        board.configure(self.root, self.cfg)
        self.cfg["flow"].append(first)
        board.configure(self.root, self.cfg)
        self.assertEqual(self.read()["views"][0], stored)

    def test_separate_views_and_local_reset(self):
        self.save()
        self.save(scope=["system", "", ""], positions=[["one", 1, 2]])
        self.save(scope=["logic", "one", ""], positions=[["first", 3, 4]])
        self.save(scope=["logic", "one", "first"], positions=[["nested", 5, 6]])
        self.save(generation=1, positions=[], camera=None, reset=True)
        views = {tuple(v["scope"]): v for v in self.read()["views"]}
        self.assertEqual(len(views), 4)
        self.assertEqual(views[("product", "", "")]["positions"], [])
        self.assertIsNone(views[("product", "", "")]["camera"])
        self.assertEqual(views[("logic", "one", "first")]["positions"], [["nested", 5, 6]])
        self.assertEqual(views[("system", "", "")]["positions"], [["one", 1, 2]])

    def test_invalid_or_stale_writes_are_atomic(self):
        self.save()
        before = self.read()
        with self.assertRaises(storage.LayoutConflict):
            self.save()
        for bad in (dict(positions=[["one", 2, 1], ["unknown", 1, 1]]),
                    dict(camera=[5, 9, 0]), dict(positions=[["one", float("nan"), 2]]),
                    dict(positions=[["one", False, 2]]), dict(scope=["logic","one","unknown"]),
                    dict(workspace="another"), dict(positions=[["one", 1, 2], ["one", 3, 4]])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.save(generation=1, **bad)
        self.assertEqual(before, self.read())

    def test_implicit_ids_follow_unique_names(self):
        for n in self.cfg["flow"]:
            del n["id"]
        board.configure(self.root, self.cfg)
        old = {n["name"]:n["id"] for n in board.collect(self.root)["flow"]}
        self.cfg["flow"].reverse()
        self.cfg["flow"].insert(0, dict(name="New"))
        board.configure(self.root, self.cfg)
        updated = {n["name"]:n["id"] for n in board.collect(self.root)["flow"]}
        self.assertTrue(old.items() <= updated.items())

    def test_v2_upgrade(self):
        p = self.root / "v2"
        p.mkdir()
        with closing(sqlite3.connect(p / storage.NAME, isolation_level=None)) as db:
            storage.migrate(db, p / storage.NAME, target=2)
            storage.save_project(db, dict(self.cfg, cases={"a":dict(self.cfg["cases"]["a"], node=0)}), "legacy")
        self.assertEqual(board.collect(p)["title"], "Library")
        with storage.connect(p) as db:
            self.assertEqual(storage.layouts(db)["views"], [])
        self.assertEqual(len(list(p.glob("*.bak"))), 1)


    def test_http_writes_only_same_origin_and_does_not_reload_content(self):
        import http.client
        import json
        import threading
        server = board.make_server(self.root, 0)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, kwargs=dict(poll_interval=.02),
                         daemon=True).start()
        self.addCleanup(server.shutdown)
        host = f"127.0.0.1:{server.server_port}"

        def request(route, obj=None, origin=None):
            with closing(http.client.HTTPConnection(host, timeout=3)) as client:
                if obj is None:
                    client.request("GET", route)
                else:
                    client.request("POST", route, json.dumps(obj), headers={
                        "Content-Type":"application/json", "Origin":origin or "http://" + host})
                res = client.getresponse()
                return res.status, res.read().decode()

        version = request("/version")
        self.assertEqual(request("/layout", self.req, "https://example.org")[0], 403)
        self.assertEqual(request("/layout", self.req), (200, "1"))
        self.assertEqual(request("/layout", self.req)[0], 409)
        self.assertEqual(request("/version"), version)
        self.assertIn(board.dump(self.read()), request("/")[1])
        self.assertIn(board.dump(self.read()), board.render(self.root)[1])
