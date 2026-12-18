"""Trace tested code and compare working trees with recorded commits."""
import json
from pathlib import Path
import re
import subprocess

from ..serialization import signature
from . import selection


def git(repo, *args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-C", str(Path(repo["path"]).expanduser()), *args],
        stderr=subprocess.DEVNULL, timeout=15
    ).decode(errors="replace").rstrip("\n")


def github(repo, endpoint):
    slug = repo["github"]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug):
        raise ValueError("Invalid repository")
    return json.loads(subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", "--method", "GET",
         "repos/" + slug + "/" + endpoint], timeout=10, stderr=subprocess.DEVNULL
    ))


def trace(repo, rev, anchor, online=False):
    """Anchor a code line to its integrating commit, not just a similarly named PR."""
    path, needle = anchor
    link = {"path": path, "sha": rev, "source": "unknown", "prs": []}
    try:
        lines = git(repo, "show", rev + ":" + path).splitlines()
        hits = [n for n, line in enumerate(lines, 1) if needle in line]
        if len(hits) != 1:
            return link
        line = hits[0]
        commit = git(repo, "blame", "--first-parent", "--porcelain", "-L",
                     f"{line},{line}", rev, "--", path).split()[0]
        subject = git(repo, "show", "-s", "--format=%s", commit)
        link.update(line=line, commit=commit, subject=subject,
                    at=git(repo, "show", "-s", "--format=%cI", commit))
        match = re.search(r"^Merge pull request #(\d+)\b|\(#(\d+)\)$", subject)
        if match:
            link.update(source="git", prs=[int(match[1] or match[2])])
        if "github" in repo:
            link.update(slug=repo["github"])
            if online:
                rows = github(repo, f"commits/{commit}/pulls")
                link.update(source="github", prs=[p["number"] for p in rows])
    except (OSError, ValueError, subprocess.SubprocessError, IndexError):
        link["incomplete"] = True
    return link


def worktree_id(scan):
    """Bind local evidence to the exact checkout, staged changes and file contents."""
    if scan.get("dirty"):
        return signature([scan["head"], scan["index"], scan["worktree"]])


def changed(repo, base, remote=False):
    """Compare the exact tested tree with local ref, optional checkout and GitHub."""
    result = {"base": base, "files": [], "remote": "未查询"}
    paths = set()
    try:
        target = git(repo, "rev-parse", "--verify", "--end-of-options",
                     repo.get("ref", "HEAD") + "^{commit}")
        result["ref"] = target
        if base != target:
            paths.update(git(repo, "diff", "--no-ext-diff", "--no-renames", "--name-only",
                             "-z", base, target, "--").split("\0"))
        if repo.get("working", True):
            head = git(repo, "rev-parse", "HEAD")
            result["head"] = head
            if head != target and not repo.get("include_branch"):
                result["detached"] = True
            else:
                if head != target:
                    result["branch"] = git(repo, "rev-parse", "--abbrev-ref", "HEAD")
                    result["latest"] = git(repo, "show", "-s", "--format=%cI %s", head)
                    paths.update(git(repo, "diff", "--no-ext-diff", "--no-renames", "--name-only",
                                     "-z", base, head, "--").split("\0"))

                dirty = set(git(repo, "diff", "--no-ext-diff", "--no-renames", "--name-only",
                                "-z", "HEAD", "--").split("\0"))
                dirty.update(git(repo, "diff", "--cached", "--no-ext-diff", "--no-renames",
                                 "--name-only", "-z", "HEAD", "--").split("\0"))
                dirty.update(git(repo, "ls-files", "-o", "--exclude-standard", "-z").split("\0"))
                result["dirty"] = sorted(dirty - {""})
                if result["dirty"]:
                    result["index"] = signature(git(repo, "diff", "--cached", "--raw",
                                                    "--no-abbrev", "--no-ext-diff", "HEAD"))
                    result["worktree"] = selection.dirty_digest(repo, result["dirty"])
                    result["fileDigests"] = {p: selection.dirty_digest(repo, [p]) for p in result["dirty"]}
                paths.update(dirty)
        if remote and repo.get("github"):
            result["remote"] = "查询失败"
            if "branch" in result:
                result["branch_prs"] = [p["number"] for p in github(repo, "commits/" + result["head"] + "/pulls")]
            branch = repo.get("branch", "main")
            if not re.fullmatch(r"[\w./-]+", branch):
                raise ValueError("Invalid branch")
            head = github(repo, "commits/" + branch)["sha"]
            result["upstream"] = head
            if head != base:
                row = github(repo, f"compare/{base}...{head}")
                files = row.get("files", [])
                if row["status"] != "ahead" or len(files) >= 300 or not files:
                    result["unknown"] = True
                for item in files:
                    paths.update([item["filename"], item.get("previous_filename", "")])
            result["remote"] = "已查询"
    except (ValueError, KeyError, OSError, subprocess.SubprocessError):
        result["unknown"] = True
    result["files"] = sorted(paths - {""})
    return result
