import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import board


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "sample"
        self.repo.mkdir()
        self.spec = {"path": str(self.repo), "github": "example/demo"}

        def run(*args):
            subprocess.run(["git", "-c", "user.name=Demo", "-c", "user.email=demo@example.invalid",
                            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                           cwd=self.repo, check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE)

        self.run_git = run
        run("init", "-q")
        (self.repo / "main.txt").write_text("alpha\n")
        run("add", "main.txt")
        run("commit", "-m", "demo (#42)")
        self.base = board.git(self.spec, "rev-parse", "HEAD")
        self.config = dict(title="Example", repos={"web": self.spec}, cases={
            "one": dict(name="Read", expect="show alpha", watch={"web": ["main.txt"]},
                        anchors={"web": [["main.txt", "alpha"]]})})
        self.save()
        self.report = dict(case="one", status="pass", versions={"web": self.base},
                           checks=[["pass", "label", "value"]], headline="alpha")
        board.record(self.root, self.report)

    def save(self):
        board.configure(self.root, self.config)

    def test_external_change(self):
        first = board.refresh(self.root)
        self.assertEqual(first, board.refresh(self.root))
        (self.repo / "main.txt").write_text("beta\n")
        (self.repo / "about.txt").write_text("extra\n")
        self.assertNotEqual(first, board.refresh(self.root))
        b = board.collect(self.root)
        self.assertEqual(b["cases"]["one"]["hits"], ["web/main.txt"])
        self.assertTrue(b["unmapped"][0].endswith("about.txt"))
        self.run_git("commit", "-am", "another change")
        self.assertEqual(board.collect(self.root)["cases"]["one"]["hits"], ["web/main.txt"])

    def test_git_pr_and_brief(self):
        b = board.collect(self.root)
        self.assertEqual(board.brief(b)["cases"]["one"]["prs"], ["example/demo#42"])
        self.assertNotIn("photos", board.dump(board.brief(b)))

    def test_remote_failure(self):
        with patch("backend.impact.sources.github", side_effect=OSError):
            d = board.changed(self.spec, self.base, True)
            self.assertTrue(d["unknown"])

    def test_remote_diff_and_rename(self):
        with patch("backend.impact.sources.github", side_effect=[{"sha": "a"*40}, dict(status="ahead",files=[
                dict(filename="next.txt", previous_filename="main.txt")])]):
            self.assertEqual(board.changed(self.spec, self.base, True)["files"],
                             ["main.txt", "next.txt"])

    def test_change_expectation(self):
        self.config["cases"]["one"]["expect"] = "show beta"
        self.save()
        item = board.collect(self.root)["cases"]["one"]
        self.assertTrue(item["alerts"])
        self.assertEqual(item["history"][0]["criteria"], "show alpha")

    def test_block_false_positive(self):
        self.assertRaises(ValueError, board.record, self.root,
                          dict(self.report, checks=[["fail", "label", "value"]]))
        code = board.run_case(self.root, "one", {"web": self.base},
                              lambda key, run: (2, self.report))
        self.assertNotEqual(code, 0)
        self.assertEqual(board.collect(self.root)["cases"]["one"]["history"][0]["status"], "blocked")

    def test_script_escape(self):
        self.config["title"] = "</script><script>alert('example')</script>"
        self.save()
        board.refresh(self.root)
        self.assertNotIn(self.config["title"], (self.root / "index.html").read_text())


if __name__ == "__main__":
    unittest.main()
