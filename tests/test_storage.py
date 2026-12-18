"""Data compatibility gates. Never change a released migration to update a test."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import board
from backend import storage


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / storage.NAME
        self.cfg = dict(title="Reader", cases={"one": dict(name="Save", expect="1", watch={})})
        self.report = dict(case="one", status="pass", run="unique", headline="Saved", versions={},
                           checks=[["pass", "Count", "1"]])

    def v1(self):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            storage.migrate(db, self.path, target=1)
            db.execute("INSERT INTO revisions VALUES(1,'yesterday','Archive','','v1')")
            db.execute("INSERT INTO pages VALUES(1,1,0,'page','Shelf')")
            db.execute("INSERT INTO cases VALUES(1,1,'one',0,'Save','1')")
            db.execute("INSERT INTO attributes(owner,owner_id,field,kind) VALUES('cases',1,'watch','dict')")
            db.execute("INSERT INTO runs VALUES(1,1,'one','first','yesterday','pass','OK','1',?)",
                       (board.signature(dict(name='Save', node=0, expect='1', watch={})),))
            db.execute("INSERT INTO checks VALUES(1,1,'pass','Count','1')")
            db.execute("INSERT INTO photos VALUES(1,1,'sample','data:image/png;base64,eA==')")
            db.execute("INSERT INTO versions VALUES(1,'app',?)", ("0"*40,))

    def test_locked_migrations(self):
        pinned = ["6171bb6d8d54dde08b7b1d3f5aee9fb478ed14e0a68dbe94a4aea3fd4cc61af0",
                  "4828a6bdac0f4f8437ea2c1d9d306fa757e2aa7a1005a6b7a1a8d02953fd2fc2",
                  "0af7a40bdd76321d1f994d633abee6b39a31b1f3956e4f30735dcec061ead45c",
                  "a192e17371cd7dab38296587e8cb0467032f6dc26fa939f8d2dc7d3fd2045240"]
        self.assertEqual([storage.digest(m) for m in storage.MIGRATIONS], pinned)

    def test_upgrade_v1_and_reopen(self):
        self.v1()
        b = board.collect(self.root)
        self.assertEqual(b["title"], "Archive")
        self.assertEqual(b["cases"]["one"]["status"], "pass")
        r = b["cases"]["one"]["history"][0]
        self.assertEqual(r["photos"][0]["label"], "sample")
        self.assertEqual(r["checks"], [["pass", "Count", "1"]])
        self.assertEqual(r["versions"]["app"], "0"*40)
        backups = list(self.root.glob("*.bak"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as db:
            self.assertEqual(storage.schema_version(db), 1)
            self.assertEqual(db.execute("SELECT headline FROM runs").fetchone()[0], "OK")
        with storage.connect(self.root) as db:
            self.assertEqual(storage.schema_version(db), storage.SCHEMA)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertIsNone(db.execute("PRAGMA foreign_key_check").fetchone())
        self.assertEqual(board.collect(self.root), b)
        self.assertEqual(list(self.root.glob("*.bak")), backups)

    def test_upgrade_rollback(self):
        self.v1()
        broken = (storage.MIGRATIONS[0], ("CREATE TABLE scratch(a INT)", "INVALID SQL"))
        with patch.object(storage, "MIGRATIONS", broken):
            with self.assertRaises(sqlite3.OperationalError):
                board.collect(self.root)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(storage.schema_version(db), 1)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='scratch'").fetchone())
            self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0], 1)

    def test_newer_unknown_and_modified_database_are_unchanged(self):
        board.configure(self.root, self.cfg)
        for sql in ("PRAGMA user_version=999", "PRAGMA application_id=23",
                    "UPDATE migrations SET digest='other'"):
            with self.subTest(sql=sql):
                with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
                    db.execute(f"PRAGMA user_version={storage.SCHEMA}")
                    db.execute(f"PRAGMA application_id={storage.APP_ID}")
                    db.execute(sql)
                before = self.path.read_bytes()
                for fn in (lambda: board.render(self.root, welcome=True),
                           lambda: board.configure(self.root, self.cfg),
                           lambda: board.record(self.root, self.report)):
                    with self.assertRaises(ValueError):
                        fn()
                self.assertEqual(before, self.path.read_bytes())

    def test_sqlite_only_and_roundtrip(self):
        board.configure(self.root, self.cfg)
        details = {"objects":[True, False, None, 1, 1.5, 2**64, "", "你好", [], {}]}
        board.record(self.root, dict(self.report, details=details))
        self.assertEqual(board.collect(self.root)["cases"]["one"]["history"][0]["details"], details)
        self.assertEqual(board.render(self.root), board.render(self.root))
        self.assertEqual(list(self.root.iterdir()), [self.path])
        with storage.connect(self.root) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM scans").fetchone()[0], 1)

    def test_duplicate_run_and_bad_attachment_are_atomic(self):
        board.configure(self.root, self.cfg)
        board.record(self.root, self.report)
        with self.assertRaises(sqlite3.IntegrityError):
            board.record(self.root, self.report)
        with self.assertRaises(KeyError):
            board.record(self.root, dict(self.report, run="other", photos=[{"label":"broken"}]))
        with storage.connect(self.root) as db:
            self.assertEqual(len(storage.runs(db)), 1)
            self.assertEqual(db.execute("SELECT count(*) FROM checks").fetchone()[0], 1)

    def test_revisions_and_stale_status(self):
        self.assertEqual(board.configure(self.root, self.cfg), 1)
        self.assertEqual(board.configure(self.root, self.cfg), 1)
        board.record(self.root, self.report)
        self.cfg["cases"]["one"]["expect"] = "2"
        self.assertEqual(board.configure(self.root, self.cfg), 2)
        with storage.connect(self.root) as db:
            self.assertEqual(storage.project(db, 1)["cases"]["one"]["expect"], "1")
            self.assertEqual(storage.project(db, 2)["cases"]["one"]["expect"], "2")
            self.assertEqual(storage.runs(db)[0]["revision"], 1)
        item = board.brief(board.collect(self.root))["cases"]["one"]
        self.assertEqual(item["status"], "pass")
        self.assertEqual(item["current_status"], "stale")

    def test_legacy_files_are_never_used_or_modified(self):
        old = self.root / "project.json"
        old.write_text("invalid retired data", encoding="utf-8")
        board.configure(self.root, self.cfg)
        self.assertEqual(board.collect(self.root)["title"], "Reader")
        self.assertEqual(old.read_text(), "invalid retired data")
        self.assertEqual(list(self.root.rglob("*.json")), [old])
