"""Assemble the current board and its compact handoff from stored evidence."""
import fnmatch
import re
import subprocess

from . import recap, storage, workflow
from .impact import selection, triage as routing
from .impact.sources import changed, git
from .project import rule_signature
from .serialization import signature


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
