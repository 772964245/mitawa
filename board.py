"""Local evidence board. Only the trusted adapter runs the tests."""
import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as f:
        f.write(text)
    os.replace(f.name, path)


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
                dirty.update(git(repo, "ls-files", "-o", "--exclude-standard", "-z").split("\0"))
                result["dirty"] = sorted(dirty - {""})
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


def signature(case):
    return hashlib.sha256(dump(case).encode()).hexdigest()


def record(root, report, online=False):
    cfg = read(root / "project.json")
    case = cfg["cases"][report["case"]]
    if report["status"] not in ("pass", "fail", "blocked"):
        raise ValueError("invalid verdict")
    checks = report.get("checks", [])
    if report["status"] == "pass" and (
        not checks or not any(c[0] == "pass" for c in checks)
        or any(c[0] not in ("pass", "warn") for c in checks)
    ):
        raise ValueError("missing, blocked or failed checks")
    if report.get("contract", signature(case)) != signature(case):
        raise ValueError("criteria changed during this run")
    report = dict(report)
    report.setdefault("photos", [])
    report.setdefault("checks", [])
    report.setdefault("at", now())
    report.setdefault("run", str(time.time_ns()))
    links = []
    for key in case["watch"]:
        rev = report["versions"][key]
        if not re.fullmatch(r"[a-f0-9]{40,64}", rev):
            raise ValueError("record the full tested SHA")
        for anchor in case.get("anchors", {}).get(key, []):
            links.append(dict(trace(cfg["repos"][key], rev, anchor, online), repo=key))
    envelope = dict(report, recorded=now(), links=links, criteria=case["expect"],
                    contract=signature(case))
    write(root / "runs" / f"{time.time_ns()}.json", dump(envelope))
    return envelope


def run_case(root, key, versions, adapter, online=False):
    """Run a trusted project adapter. Never infer pass from exit status alone."""
    case = read(root / "project.json")["cases"][key]
    contract = signature(case)
    started = time.monotonic()
    run = key + "-" + str(time.time_ns())
    at = now()
    try:
        code, result = adapter(key, run)
        if code != 0 and result["status"] == "pass":
            raise ValueError("runner failed")
        if result.get("versions", versions) != versions:
            raise ValueError("different source snapshot")
    except Exception as exc:
        result = dict(status="blocked", headline="执行受阻 · " + type(exc).__name__)
        code = 1
    result.update(case=key, run=run, versions=versions, contract=contract)
    result.setdefault("at", at)
    result.setdefault("seconds", round(time.monotonic() - started, 3))
    record(root, result, online)
    refresh(root, online)
    return code or (0 if result["status"] == "pass" else 1)


def collect(root, remote=False):
    cfg = read(root / "project.json")
    if not cfg.get("cases"):
        raise ValueError("empty project")
    board = {k: cfg[k] for k in ("title", "flow", "note") if k in cfg}
    board.update(cases={}, scans={}, online=remote)
    history = [read(f) for f in sorted((root / "runs").glob("*.json"), reverse=True)]
    covered = set()
    for key, case in cfg["cases"].items():
        rows = [r for r in history if r["case"] == key]
        item = board["cases"][key] = dict(name=case["name"], node=case.get("node", 0),
                                         expect=case["expect"], history=rows, hits=[], alerts=[])
        if not rows:
            continue
        last = rows[0]
        if last["contract"] != signature(case):
            item["alerts"].append("验收定义改变")
        for repo, patterns in case["watch"].items():
            rev = last["versions"].get(repo)
            if not rev:
                item["alerts"].append(repo + " 无基线")
                continue
            scope = repo + "@" + rev[:12]
            if scope not in board["scans"]:
                board["scans"][scope] = changed(cfg["repos"][repo], rev, remote)
            diff = board["scans"][scope]
            if diff.get("unknown"):
                item["alerts"].append(repo + " 比对不完整")
            for path in diff["files"]:
                if any(fnmatch.fnmatchcase(path, p) for p in patterns):
                    covered.add((scope, path))
                    item["hits"].append(repo + "/" + path)
    for node in board.get("flow", []):
        node["hits"] = []
        for scope, diff in board["scans"].items():
            repo = scope.split("@")[0]
            for path in diff["files"]:
                if any(fnmatch.fnmatchcase(path, p) for p in node.get("watch", {}).get(repo, [])):
                    covered.add((scope, path))
                    node["hits"].append(repo + "/" + path)
    board["unmapped"] = [s + "/" + p for s, d in board["scans"].items()
                         for p in d["files"] if (s, p) not in covered]
    return board


def brief(board):
    """Provide a small machine-readable handoff. No screenshots or logs."""
    out = {"title": board["title"], "cases": {}, "unmapped": len(board["unmapped"])}
    for key, case in board["cases"].items():
        if not case["history"]:
            out["cases"][key] = {"status": "unverified"}
            continue
        last = case["history"][0]
        prs = {str(link.get("slug", link["repo"])) + "#" + str(n)
               for link in last["links"] for n in link["prs"]}
        out["cases"][key] = dict(
            at=last["at"], status=last["status"], headline=last["headline"],
            hits=case["hits"], alerts=case["alerts"], prs=sorted(prs),
            versions=last["versions"], run=last["run"])
    out["sources"] = {k: {field: value for field, value in s.items() if field != "files"}
                      for k, s in board["scans"].items()}
    return out


def refresh(root, remote=False, welcome=False):
    cfg = root / "project.json"
    if welcome and (not cfg.exists() or read(cfg).get("cases") == {}):
        board = dict(title="Mitawa", flow=[], cases={}, scans={}, unmapped=[], online=False)
        template = (HERE / "welcome.html").read_text(encoding="utf-8")
        template = template.replace("__CONFIG__", dump(str(cfg)).replace("<", "\\u003c"))
    else:
        board = collect(root, remote)
        template = (HERE / "template.html").read_text(encoding="utf-8")
    packed = dump(board)
    token = hashlib.sha256(packed.encode()).hexdigest()
    index = root / "index.html"
    raw = root / "board.json"
    previous = root / "version"
    token = hashlib.sha256((token + template).encode()).hexdigest()
    if previous.exists() and previous.read_text() == token and index.exists() and raw.exists() and (root / "summary.json").exists():
        return token
    if raw.exists():
        old = read(raw)
        for key in ("scans", "unmapped"):
            if old.get(key) != board[key]:
                write(root / "changes" / f"{time.time_ns()}.json",
                      dump(dict(at=now(), scans=board["scans"], unmapped=board["unmapped"])))
                break
    html = template.replace("__VERSION__", token).replace("__BOARD__", packed.replace("<", "\\u003c"))
    write(root / "summary.json", dump(brief(board)))
    write(raw, packed)
    write(index, html)
    write(previous, token)
    return token


def serve(root, port, remote=False, interval=20, welcome=False):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            route = self.path.split("?", 1)[0]
            paths = {"/": ("index.html", "text/html"), "/version": ("version", "text/plain"),
                     "/board.json": ("board.json", "application/json")}
            if route not in paths:
                return self.send_error(404)
            name, mime = paths[route]
            data = (root / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    refresh(root, remote, welcome)

    def poll():
        while True:
            time.sleep(interval)
            try:
                refresh(root, remote, welcome)
            except Exception as exc:
                print("Scan failed:", type(exc).__name__, flush=True)
                write(root / "version", "error")

    threading.Thread(target=poll, daemon=True).start()
    print(f"http://127.0.0.1:{http.server_port}/", flush=True)
    http.serve_forever()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", type=Path)
    cli.add_argument("action", choices=["serve", "scan", "record"])
    cli.add_argument("--report", type=Path)
    cli.add_argument("--online", action="store_true", help="opt in to gh read requests")
    cli.add_argument("--welcome", action="store_true", help="show setup page while waiting for cases")
    cli.add_argument("--port", type=int, default=0)
    args = cli.parse_args()
    if args.action == "serve":
        serve(args.project, args.port, args.online, 120 if args.online else 20, args.welcome)
    else:
        if args.action == "record":
            if not args.report:
                cli.error("--report required")
            record(args.project, read(args.report), args.online)
        print(refresh(args.project, args.online))
