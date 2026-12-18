"""Local evidence board. Only the trusted adapter runs the tests."""
import argparse
import copy
import datetime
import fnmatch
import hashlib
import json
import os
import sys
import re
import sqlite3
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


# launchd starts the viewer in isolated mode without the script directory.
if sys.flags.isolated:
    sys.path.insert(0, str(HERE))

import storage
import workflow
import selection
import recap
import triage as routing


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
                dirty.update(git(repo, "diff", "--cached", "--no-ext-diff", "--no-renames",
                                 "--name-only", "-z", "HEAD", "--").split("\0"))
                dirty.update(git(repo, "ls-files", "-o", "--exclude-standard", "-z").split("\0"))
                result["dirty"] = sorted(dirty - {""})
                if result["dirty"]:
                    result["index"] = signature(git(repo, "diff", "--cached", "--raw",
                                                    "--no-abbrev", "--no-ext-diff", "HEAD"))
                    result["worktree"] = selection.dirty_digest(repo, result["dirty"])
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


def rule_signature(cfg, case):
    pages = cfg.get("flow", [])
    if not pages:
        return None
    node = pages[case.get("node", 0)]

    def rules(n):
        return {k: ([rules(c) for c in v] if k in ("logic", "children") else v)
                for k, v in n.items() if k not in ("x", "y", "image", "imageLabel")}

    if node.get("review"):
        return signature(workflow.scope({"page":node},case))
    if not node.get("logic"):
        return None
    page = {k:v for k,v in node.items() if k not in ("module","previews","source","review","document")}
    return signature(rules(dict(page, id=node.get("id", str(case.get("node", 0))))))


def record(root, report, online=False, expected_revision=None):
    with storage.connect(root) as db:
        cfg = storage.project(db)
        revision = storage.latest(db)
    if not cfg:
        raise ValueError("Configure a project first")
    if expected_revision is not None and revision != expected_revision:
        raise ValueError("Project changed during this run")
    case = cfg["cases"][report["case"]]
    if report["status"] not in ("pass", "fail", "blocked"):
        raise ValueError("invalid verdict")
    checks = report.get("checks", [])
    if not isinstance(checks, list) or any(
        not isinstance(c, (tuple, list)) or len(c) != 3 or
        c[0] not in ("pass", "fail", "blocked", "warn") for c in checks
    ):
        raise ValueError("Invalid check")
    if report["status"] == "pass" and (
        not checks or not any(c[0] == "pass" for c in checks)
        or any(c[0] not in ("pass", "warn") for c in checks)
    ):
        raise ValueError("missing, blocked or failed checks")
    if report.get("contract", signature(case)) != signature(case):
        raise ValueError("criteria changed during this run")
    rules = rule_signature(cfg, case)
    if report.get("rules", rules) != rules:
        raise ValueError("logic changed during this run")
    for step, evidence in report.get("observations", {}).items():
        if (step not in case.get("steps", []) or not isinstance(evidence, list)
                or len(evidence) != 2 or evidence[0] not in ("pass", "fail", "blocked", "warn")
                or not isinstance(evidence[1], str) or not evidence[1].strip()
                or report["status"] == "pass" and evidence[0] != "pass"):
            raise ValueError("Invalid or contradictory step observation")
    report = dict(report)
    report["rules"] = rules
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
    with storage.connect(root, write=True) as db:
        workflow.check_report(db, cfg, envelope)
        storage.append_run(db, revision, envelope)
    return envelope


def run_case(root, key, versions, adapter, online=False):
    """Run a trusted project adapter. Never infer pass from exit status alone."""
    with storage.connect(root) as db:
        cfg = storage.project(db)
        revision = storage.latest(db)
    if not cfg:
        raise ValueError("Configure a project first")
    case = cfg["cases"][key]
    with storage.connect(root) as db:
        token = workflow.ticket(db, cfg["flow"][case["node"]]["id"])
        if revision != storage.latest(db):
            raise storage.LayoutConflict("Project changed")
        workflow.check_report(db,cfg,dict(case=key,ticket=token))
    rules = rule_signature(cfg, case)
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
    if token:
        result["ticket"] = token
    result.setdefault("at", at)
    result.setdefault("seconds", round(time.monotonic() - started, 3))
    record(root, result, online, revision)
    render(root, online)
    return code or (0 if result["status"] == "pass" else 1)


def aggregate(states):
    """Only unanimous current passes give a green node."""
    values = set(states)
    if not values or values == {"unverified"}:
        return "unverified"
    for status in ("fail", "blocked", "stale"):
        if status in values:
            return status
    return "pass" if values == {"pass"} else "partial"


def case_status(case):
    if not case["history"]:
        return "unverified"
    latest = case["history"][0]
    if latest["status"] != "pass":
        return latest["status"]
    if case["hits"] or case["alerts"]:
        return "stale"
    checks = latest.get("checks", [])
    if not checks or any(row[0] != "pass" for row in checks):
        return "partial"
    return "pass"


def graph_ids(nodes):
    ids = {n["id"] for n in nodes}
    if len(ids) != len(nodes) or any(not isinstance(i, str) or not i for i in ids):
        raise ValueError("Nodes need unique string IDs")
    for node in nodes:
        for edge in node.get("next", []):
            if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in ids:
                raise ValueError("Expected [local target ID, label]")
    return ids


def steps_in(nodes):
    ids = graph_ids(nodes)
    for node in nodes:
        children = steps_in(node.get("children", []))
        if ids.intersection(children):
            raise ValueError("Duplicate logic step")
        ids.update(children)
    return ids


def configure(root, config, tickets=None):
    """Add an immutable project revision after validating all graph references."""
    cfg = copy.deepcopy(config)
    if not isinstance(cfg.get("cases"), dict) or not cfg["cases"] or not cfg.get("title"):
        raise ValueError("A title and at least one case are required")
    if not cfg.get("flow"):
        cfg["flow"] = [dict(name=cfg["title"])]
    with storage.connect(root, write=True) as db:
        # Match legacy, unnamed IDs by unique page name, never by a new array index.
        previous = {}
        reserved = {n["id"] for n in cfg["flow"] if "id" in n}
        used = set(reserved)
        for key, name in db.execute("SELECT page_key,name FROM pages ORDER BY revision DESC"):
            previous.setdefault(name, set()).add(key)
            reserved.add(key)
        next_id = 0
        for node in cfg["flow"]:
            if "id" in node:
                continue
            candidates = previous.get(node["name"], set()) - used
            if len(candidates) == 1:
                node["id"] = candidates.pop()
            else:
                while str(next_id) in reserved:
                    next_id += 1
                node["id"] = str(next_id)
                reserved.add(node["id"])
            used.add(node["id"])
        graph_ids(cfg["flow"])
        known = [steps_in(n.get("logic", [])) for n in cfg["flow"]]
        for key, case in cfg["cases"].items():
            idx = case.setdefault("node", 0)
            if type(idx) is not int or not 0 <= idx < len(known) or not set(case.get("steps", [])) <= known[idx]:
                raise ValueError("Unknown page or logic step for " + key)
            if not isinstance(case.get("watch"), dict) or not set(case["watch"]) <= set(cfg.get("repos", {})):
                raise ValueError("Unknown watched repository for " + key)
        previous = storage.latest(db)
        selection.validate(cfg)
        recap.validate(cfg)
        routing.validate(cfg)
        rev = storage.save_project(db, cfg, signature(cfg))
        workflow.sync(db, previous, rev, tickets or {})
        return rev


def collect(root, remote=False, welcome=False, *, targets=None, advice=None, triage=False):
    with storage.connect(root) as db:
        cfg = storage.project(db)
        revision = storage.latest(db)
        history = storage.runs(db)
        reviews = workflow.states(db, cfg, history) if cfg else {}
        workspace = workflow.identity(db)
        serial, request = selection.request_state(db) if not targets else (0, {})
        frozen = selection.latest(db)
        replays = recap.replays(db, history, frozen)
    if not cfg:
        if welcome:
            return dict(title="Mitawa", flow=[], cases={}, scans={}, unmapped=[], online=False)
        raise ValueError("Configure a project first")
    board = {k: cfg[k] for k in ("title", "flow", "note", "demo", "events") if k in cfg}
    board.update(workspace=workspace,cases={}, scans={}, online=remote, revision=revision)
    if targets is not None:
        if remote or not targets or set(targets) != set(cfg.get("repos", {})):
            raise ValueError("Pin every repository to a local full commit for replay")
        for name, sha in targets.items():
            repo = cfg["repos"][name]
            if not re.fullmatch(r"[a-f0-9]{40,64}", sha) or git(repo, "rev-parse", sha+"^{commit}") != sha:
                raise ValueError("Invalid target commit")
            repo.update(ref=sha, working=False)
    policy = cfg.get("impact", {})

    enabled = triage or (not targets and "triage" in policy)
    routes = {k: routing.paths(cfg, k) for k in cfg["cases"]} if enabled else {}

    def scan(repo, sha):
        return selection.filter_files(changed(cfg["repos"][repo], sha, remote), repo, policy)

    watches = {}
    for entry in [*cfg["flow"], *cfg["cases"].values()]:
        for repo, patterns in entry.get("watch", {}).items():
            watches.setdefault(repo, set()).update(patterns)
    for patterns in cfg.get("impact", {}).get("direct", {}).values():
        for repo, globs in patterns.items():
            watches.setdefault(repo, set()).update(globs)
    for paths in routes.values():
        for repo, names in paths.items():
            watches.setdefault(repo, set()).update(names)
    page_scans = [set() for _ in cfg["flow"]]
    grouped = {}
    for run in history:
        grouped.setdefault(run["case"], []).append(run)
    for key, case in cfg["cases"].items():
        rows = grouped.get(key, [])
        review = reviews.get(cfg["flow"][case["node"]]["id"])
        if review:
            number = review["ticket"]["editionId"]
            rows = [r for r in rows if r.get("ticket",{}).get("editionId") == number
                    and r.get("ticket",{}).get("page") == review["ticket"]["page"]]
        item = board["cases"][key] = dict(name=case["name"], node=case.get("node", 0),
                                         expect=case["expect"], history=rows, hits=[], alerts=[])
        item["contract"] = signature(case)
        item["rules"] = rule_signature(cfg, case)
        item["platform"] = case.get("platform","")
        item["steps"] = case.get("steps", [])
        item["input"] = case.get("input", "")
        item["layer"] = case.get("layer", "")
        if not rows:
            for repo in case["watch"]:
                scope = repo + "@new"
                page_scans[item["node"]].add(scope)
                if scope not in board["scans"]:
                    spec = cfg["repos"][repo]
                    try:
                        sha = git(spec, "rev-parse", "--verify", "--end-of-options",
                                  spec.get("ref", "HEAD") + "^{commit}")
                        board["scans"][scope] = scan(repo, sha)
                    except (KeyError, OSError, subprocess.SubprocessError):
                        board["scans"][scope] = dict(files=[], unknown=True, remote="未查询")
            continue
        last = rows[0]
        if review and key in review["outdatedDocuments"]:
            item["alerts"].append("规格原文改变")
        if last["contract"] != item["contract"]:
            item["alerts"].append("验收定义改变")
        if last.get("rules") != item["rules"]:
            item["alerts"].append("页面逻辑改变")
        for repo, patterns in case["watch"].items():
            rev = last["versions"].get(repo)
            if not rev:
                item["alerts"].append(repo + " 无基线")
                continue
            scope = repo + "@" + rev[:12]
            page_scans[item["node"]].add(scope)
            if scope not in board["scans"]:
                board["scans"][scope] = scan(repo, rev)
            diff = board["scans"][scope]
            if diff.get("unknown"):
                item["alerts"].append(repo + " 比对不完整")
            direct = cfg.get("impact", {}).get("direct", {}).get(key, {}).get(repo, [])
            for path in diff["files"] + diff.get("ignored", []):
                patterns_for_path = direct if path in diff.get("ignored", []) else patterns + direct
                if (path in routes.get(key, {}).get(repo, []) or
                        any(fnmatch.fnmatchcase(path, p) for p in patterns_for_path)):
                    item["hits"].append(repo + "/" + path)
    for k,case in board["cases"].items():
        case["status"] = case_status(case)
        review = reviews.get(cfg["flow"][case["node"]]["id"])
        phase = "ready"
        if review:
            phase = "review" if k in review["pending"] else review["phases"].get(k, "planned")
            if review["trashed"]:
                phase = "trash"
        case["phase"] = phase
        case["lane"] = ("trash" if phase == "trash" else "todo" if phase != "ready" else
                        "accepted" if case["status"] == "pass" else "verify")
    for idx, node in enumerate(board["flow"]):
        if node["id"] in reviews:
            node["reviewState"] = reviews[node["id"]]
        node["hits"] = []
        # A report on another page may use an older commit of the same repo.
        for scope in sorted(page_scans[idx]):
            diff = board["scans"][scope]
            repo = scope.split("@")[0]
            for path in diff["files"]:
                if any(fnmatch.fnmatchcase(path, p) for p in node.get("watch", {}).get(repo, [])):
                    node["hits"].append(repo + "/" + path)
        node["hits"] = sorted(set(node["hits"]))
        states = [c["status"] if c["phase"] == "ready" else "unverified"
                  for c in board["cases"].values() if c["node"] == idx]
        if node["hits"]:
            states.append("stale")
        node["status"] = aggregate(states)
    board["unmapped"] = [s + "/" + p for s, d in board["scans"].items() for p in d["files"]
                         if not any(fnmatch.fnmatchcase(p, w) for w in watches.get(s.split("@")[0], ()))]
    board["replays"] = replays
    recap.enrich(board, cfg, git)
    board["selection"] = selection.propose(board, cfg, advice, frozen if not targets else None,
                                            replay=bool(targets) and not triage, serial=serial, triage=enabled)
    board["selection"]["serial"] = serial
    selection.apply_scope(board, request, history)
    if enabled:
        routing.apply(board, cfg)
    board["selection"]["observedRuns"] = len(history)
    if frozen:
        board["frozen"] = frozen
    return board


def retest(root, payload):
    """Persist an explicit queue, not an execution or a change to any receipt."""
    current = collect(root)
    plan = current["selection"]
    scope = payload["scope"]
    if (payload["workspace"] != plan["workspace"] or payload["snapshot"] != plan["snapshot"]
            or (scope and plan["dirty"])):
        raise storage.LayoutConflict()
    targets = {k: row["target"] for k, row in plan["items"].items()
               if row["phase"] == "ready" and (scope == "*" or row["page"] == scope)}
    if scope != "" and not targets:
        raise ValueError("No ready cases in scope")
    request = dict(scope=scope, targets=targets, revision=plan["revision"], runCount=plan["observedRuns"],
                   reviews=selection.review_keys(current, targets))
    with storage.connect(root, write=True) as db:
        if (workflow.identity(db) != plan["workspace"] or storage.latest(db) != plan["revision"]
                or any(workflow.ticket(db, t["page"]) != t for t in request["reviews"].values())
                or selection.request_state(db)[0] != plan["serial"]
                or db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] != plan["observedRuns"]):
            raise storage.LayoutConflict()
        storage.insert(db, "scans", dict(at=storage.timestamp(), fingerprint="retest-v1:"+plan["snapshot"]),
                       {"request": request})
        return selection.request_state(db)[0]


def plan(root, *, baseline=None, targets=None, advice=None, freeze=False, label="", online=False, triage=False):
    """Pin a replay to a trusted prior workspace copy, never to the current checkout."""
    if baseline is not None and (not targets or not (Path(baseline) / storage.NAME).is_file()):
        raise ValueError("Replay requires an existing workspace copy and pinned targets")
    data = collect(baseline or root, online, targets=targets, advice=advice, triage=triage)
    result = dict(data["selection"], label=label, replay=bool(targets))
    with storage.connect(root, write=freeze) as db:
        if workflow.identity(db) != result["workspace"]:
            raise ValueError("Different workspace")
        if not baseline and (storage.latest(db) != result["revision"] or
                             db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] != result["observedRuns"]):
            raise ValueError("Selection changed")
        if freeze:
            return selection.freeze(db, result)
    return result


def compare_plan(root, request):
    with storage.connect(root, write=True) as db:
        result = selection.compare(db, request)
        frozen = selection.latest(db)
        storage.insert(db, "scans", dict(at=storage.timestamp(), fingerprint=selection.PREFIX+frozen["id"]),
                       {"plan": dict(frozen, comparison=result)})
    return result


def brief(board):
    """Provide a small machine-readable handoff. No screenshots or logs."""
    out = {"title": board["title"], "cases": {}, "unmapped": len(board["unmapped"]),
           "revision": board.get("revision"), "schema": storage.SCHEMA}
    out["workspace"] = board.get("workspace")
    if "selection" in board:
        out["selection"] = board["selection"]["counts"]
        out["retest"] = {k: board["selection"].get(k) for k in ("selected", "manual", "ignored", "deferred", "triage", "sample")}
    out["reviews"] = {p["id"]:{k:v for k,v in p["reviewState"].items() if k!="log"}
                      for p in board["flow"] if "reviewState" in p}
    for key, case in board["cases"].items():
        if case["lane"] == "trash":
            continue
        if not case["history"]:
            out["cases"][key] = {"status": "unverified", "current_status": "unverified"}
            continue
        last = case["history"][0]
        prs = {str(link.get("slug", link["repo"])) + "#" + str(n)
               for link in last["links"] for n in link["prs"]}
        out["cases"][key] = dict(
            at=last["at"], status=last["status"], current_status=case["status"], headline=last["headline"],
            hits=case["hits"], alerts=case["alerts"], prs=sorted(prs),
            versions=last["versions"], run=last["run"])
    for key, item in out["cases"].items():
        case = board["cases"][key]
        pulls = case.get("pulls", [])
        if pulls:
            def references(roles):
                return sorted({p["slug"]+"#"+str(p["pr"]) for p in pulls if p["role"] in roles})

            item["delivery_prs"] = references(("feature", "fix", "change"))
            item["reported_prs"] = references(("mention",))
            item["prs"] = sorted(set(item.get("prs", []) + item["delivery_prs"] + references(("tested",))))
        if case.get("assessment", {}).get("state") in ("waiting", "fail"):
            item["evidence_status"] = case["assessment"]["state"]
        item.update(lane=board["cases"][key]["lane"], phase=board["cases"][key]["phase"])
    out["sources"] = {k: {field: value for field, value in s.items() if field != "files"}
                      for k, s in board["scans"].items()}
    return out


def with_layout(root, html):
    if "__LAYOUT__" not in html:
        return html
    with storage.connect(root) as db:
        layout = storage.layouts(db)
        nav = workflow.navigation(db)
    html = html.replace("__NAV__",dump(nav).replace("<","\\u003c"),1)
    return html.replace("__LAYOUT__", dump(layout).replace("<", "\\u003c"), 1)


def render(root, remote=False, welcome=False, live=False):
    board = collect(root, remote, welcome)
    if not board["cases"]:
        template = (HERE / "welcome.html").read_text(encoding="utf-8")
        template = template.replace("__CONFIG__", dump(str(root)).replace("<", "\\u003c"))
    else:
        changes = dict(scans=board["scans"], unmapped=board["unmapped"])
        storage.remember_scan(root, board["revision"], signature(changes), changes)
        template = (HERE / "template.html").read_text(encoding="utf-8")
        for name in ("canvas.css", "canvas.js", "workspace.js", "workspace.css", "recap.js", "recap.css"):
            template = template.replace("__(" + name + ")__", (HERE / name).read_text(encoding="utf-8"))
    packed = dump(board)
    token = hashlib.sha256((packed + template).encode()).hexdigest()
    html = template.replace("__VERSION__", token).replace("__BOARD__", packed.replace("<", "\\u003c"))
    return token, html if live else with_layout(root, html), packed


def refresh(root, remote=False, welcome=False):
    """Export a portable HTML snapshot. The live server renders directly from SQLite."""
    token, html, _ = render(root, remote, welcome)
    write(root / "index.html", html)
    return token


def make_server(root, port, remote=False, welcome=False, interval=20):
    home = next(iter(workflow.registry(root)))
    cache = {}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def target(self):
            path = self.path.partition("?")[0]
            match = re.fullmatch(r"/p/([a-f0-9]{32})(/.*)", path)
            uid, route = match.groups() if match else (home, path)
            entries = workflow.registry(root)
            if uid not in entries:
                raise ValueError("Not registered")
            directory = entries[uid][0]
            if uid != home and (directory.resolve() != directory or workflow.inspect_project(directory)[0] != uid):
                raise ValueError("Project identity changed")
            return uid, directory, route

        def reply(self, data, mime="text/plain"):
            data = str(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            host = f"127.0.0.1:{self.server.server_port}"
            if (self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host
                    or self.headers.get_content_type() != "application/json"
                    or self.headers.get("Transfer-Encoding")):
                return self.send_error(403)
            try:
                uid, directory, route = self.target()
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1_048_576:
                    return self.send_error(413)
                self.connection.settimeout(8)
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload,dict):
                    raise ValueError()
                if route == "/layout":
                    generation = storage.save_layout(directory, payload)
                elif route == "/navigation":
                    generation = workflow.save_navigation(directory, payload)
                elif route == "/retest":
                    with lock:
                        generation = retest(directory, payload)
                        cache.pop(uid,None)
                elif route == "/review" and payload.get("action") in ("approve","trash","restore","fork"):
                    with lock:
                        generation = workflow.change(directory,payload)
                        cache.pop(uid,None)
                else:
                    return self.send_error(404)
            except storage.LayoutConflict:
                return self.send_error(409)
            except (KeyError, TypeError, ValueError, RecursionError, OverflowError):
                return self.send_error(400)
            except (sqlite3.Error, OSError):
                return self.send_error(503)
            self.reply(generation)

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            try:
                uid, directory, route = self.target()
                if route == "/projects":
                    items = [dict(id=k,title=t,url="/" if k==home else f"/p/{k}/")
                             for k,(_,t) in workflow.registry(root).items()]
                    return self.reply(dump(items),"application/json")
                if route == "/preview":
                    from urllib.parse import parse_qs
                    q = parse_qs(self.path.partition("?")[2])
                    obj = workflow.preview(directory,q["page"][0],int(q["edition"][0]))
                    return self.reply(dump(obj),"application/json")
                paths = {"/": (1, "text/html"), "/version": (0, "text/plain"),
                         "/board.json": (2, "application/json")}
                if route not in paths:
                    return self.send_error(404)
                pos, mime = paths[route]
                with lock:
                    stamp, current = cache.get(uid, (0,None))
                    if not current or time.monotonic()-stamp >= interval or route == "/":
                        current = render(directory, remote if uid==home else False, welcome and uid==home, live=True)
                        cache[uid] = (time.monotonic(),current)
                    item = current[pos]
                if pos == 1:
                    item = with_layout(directory, item)
            except (KeyError, IndexError, ValueError, OSError, sqlite3.Error):
                return self.send_error(503)
            self.reply(item,mime)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(root, port, remote=False, interval=20, welcome=False):
    http = make_server(root, port, remote, welcome, interval)
    print(f"http://127.0.0.1:{http.server_port}/", flush=True)
    http.serve_forever()



if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", type=Path)
    cli.add_argument("action", choices=["serve", "scan", "configure", "record", "summary", "backup", "export", "register", "progress", "plan", "compare"])
    cli.add_argument("--directory",type=Path)
    cli.add_argument("--baseline", type=Path, help="Trusted earlier workspace copy")
    cli.add_argument("--target", action="append", metavar="REPO=FULL_SHA")
    cli.add_argument("--triage", action="store_true", help="Apply daily evidence triage even to a pinned replay")
    cli.add_argument("--advice", action="store_true", help="Read snapshot-bound suggestions on stdin")
    cli.add_argument("--freeze", action="store_true", help="Save a plan in the current SQLite workspace")
    cli.add_argument("--label", default="")
    cli.add_argument("--online", action="store_true", help="opt in to gh read requests")
    cli.add_argument("--welcome", action="store_true", help="show setup page while waiting for cases")
    cli.add_argument("--port", type=int, default=0)
    args = cli.parse_args()
    if args.action == "plan":
        print(dump(plan(args.project, baseline=args.baseline, online=args.online, freeze=args.freeze, triage=args.triage,
                        targets=dict(x.split("=", 1) for x in args.target) if args.target else None,
                        advice=json.load(sys.stdin) if args.advice else None, label=args.label)))
    elif args.action == "compare":
        print(dump(compare_plan(args.project, json.load(sys.stdin))))
    elif args.action == "serve":
        serve(args.project, args.port, args.online, 120 if args.online else 20, args.welcome)
    elif args.action == "backup":
        with storage.connect(args.project) as db:
            print(storage.backup(db, args.project / storage.NAME))
    elif args.action == "export":
        print(refresh(args.project, args.online))
    else:
        if args.action == "configure":
            obj = json.load(sys.stdin)
            configure(args.project, obj, obj.pop("_tickets",{}))
        elif args.action == "register":
            if not args.directory:
                cli.error("register requires --directory")
            workflow.register(args.project,args.directory)
        elif args.action == "progress":
            action = json.load(sys.stdin)
            if action.get("action") not in ("building","ready"):
                cli.error("progress requires building or ready")
            workflow.change(args.project,action)
        elif args.action == "record":
            record(args.project, json.load(sys.stdin), args.online)
        if args.action == "scan":
            print(render(args.project, args.online)[0])
        else:
            print(dump(brief(collect(args.project, args.online))))
