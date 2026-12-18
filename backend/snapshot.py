"""Assemble the current board and its compact handoff from stored evidence."""
import fnmatch
import re
import subprocess

from . import recap, storage, workflow
from .impact import selection, triage as routing
from .impact.sources import changed, git, worktree_id
from .project import rule_signature, test_scope
from .serialization import signature


def aggregate(states):
    """Only unanimous current passes give a green node."""
    values = set(states)
    if not values or values == {"unverified"}:
        return "unverified"
    for status in ("fail", "blocked", "stale"):
        if status in values:
            return status
    if "retained" in values and values <= {"pass", "manual", "retained"}:
        return "retained"
    if "manual" in values and values <= {"pass", "manual"}:
        return "manual"
    return "pass" if values == {"pass"} else "partial"


def case_status(case, *, obsolete=()):
    """Derive acceptance independently of which checks the planner selects."""
    if not case["history"]:
        return "unverified"
    latest = case["history"][0]
    if latest["status"] == "fail":
        return "fail"
    if case.get("criteriaChanged"):
        return "stale"
    unmatched = case["alerts"] or (case["hits"] and not (case.get("testedWorktree") or case.get("unchangedInputs")))
    # A blocked run or a warning is not a new verdict. Look back only within
    # the same edition (filtered by collect), contract and rules.
    observed = None
    for row in case["history"]:
        if row.get("revision") in obsolete or row.get("contract") != case.get("contract") or row.get("rules") != case.get("rules"):
            break
        if row["status"] == "fail":
            if not observed:
                case["failedRun"] = row["run"]
                return "fail"
            break
        if row["status"] != "pass" or not row.get("checks") or any(c[0] != "pass" for c in row["checks"]):
            continue
        if recap.details(row).get("automated") is False:
            case.setdefault("manualRun", row["run"])
        elif not observed:
            observations = row.get("observations") or {}
            if any(observations.get(s, [None])[0] != "pass" for s in case["steps"]):
                # Legacy case-level checks cannot establish per-step coverage
                # for a different version or supersede an earlier failure.
                if row is latest and not unmatched:
                    case["caseOnly"] = True
                continue
            observed = row
        if observed and case.get("manualRun"):
            break
    if case.get("manualRun") and (unmatched or observed is not latest):
        return "manual"
    if observed:
        if unmatched or observed is not latest:
            case["retainedRun"] = observed["run"]
            return "retained"
        return "pass"
    if case.get("caseOnly"):
        return "pass"
    return "blocked" if latest["status"] == "blocked" else "partial"


def collect(root, remote=False, welcome=False, *, targets=None, advice=None, triage=False):
    with storage.connect(root) as db:
        cfg = storage.project(db)
        revision = storage.latest(db)
        history = storage.runs(db)
        obsolete = {}
        reviews = workflow.states(db, cfg, history, obsolete=obsolete) if cfg else {}
        workspace = workflow.identity(db)
        serial, request = selection.request_state(db) if not targets else (0, {})
        frozen = selection.latest(db)
        replays = recap.replays(db, history, frozen)
    if not cfg:
        if welcome:
            return dict(title="Mitawa", flow=[], cases={}, scans={}, unmapped=[], online=False)
        raise ValueError("Configure a project first")
    board = {k: cfg[k] for k in ("title", "flow", "note", "demo", "events", "insightGroups") if k in cfg}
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
        binding = policy.get("tests", {}).get(key)
        if binding and binding["scope"] == test_scope(cfg, key) and key not in cfg.get("judgmentCases", []):
            item["tests"] = binding["tests"]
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
        item["criteriaChanged"] = bool(item["alerts"])
        local, inputs = {}, {}
        same_target = True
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
            if last.get("inputs") and cfg["repos"][repo].get("working", True):
                inputs[repo] = selection.input_digest(cfg, key, repo, diff)
            if (diff.get("ref") != rev or diff.get("upstream", rev) != rev
                    or diff.get("head", rev) != rev or diff.get("detached")):
                same_target = False
            if diff.get("unknown"):
                item["alerts"].append(repo + " 比对不完整")
            elif diff.get("dirty"):
                local[repo] = worktree_id(diff)
            direct = cfg.get("impact", {}).get("direct", {}).get(key, {}).get(repo, [])
            for path in diff["files"] + diff.get("ignored", []):
                patterns_for_path = direct if path in diff.get("ignored", []) else patterns + direct
                if (path in routes.get(key, {}).get(repo, []) or
                        any(fnmatch.fnmatchcase(path, p) for p in patterns_for_path)):
                    item["hits"].append(repo + "/" + path)
        if last.get("worktrees"):
            if same_target and local == last["worktrees"] and not item["alerts"]:
                item["testedWorktree"] = True
            elif same_target and inputs and inputs == last.get("inputs") and not item["alerts"]:
                item["unchangedInputs"] = True
            else:
                item["alerts"].append("实测工作区快照已变化")
    for k,case in board["cases"].items():
        case["status"] = case_status(case, obsolete=obsolete.get(cfg["flow"][case["node"]]["id"], ()))
        review = reviews.get(cfg["flow"][case["node"]]["id"])
        phase = "ready"
        if review:
            phase = "review" if k in review["pending"] else review["phases"].get(k, "planned")
            if review["trashed"]:
                phase = "trash"
        case["phase"] = phase
        case["reaccept"] = phase == "ready" and case["status"] in ("fail", "stale")
        case["lane"] = ("trash" if phase == "trash" else "todo" if phase != "ready" else
                        "accepted" if case["status"] in ("pass", "manual", "retained") else "verify")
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
        item.update(lane=case["lane"], phase=case["phase"])
        if case.get("tests"):
            item["tests"] = case["tests"]
        if case.get("manualRun"):
            item["manual_run"] = case["manualRun"]
        if case.get("retainedRun"):
            item["retained_run"] = case["retainedRun"]
        if case.get("failedRun"):
            item["failed_run"] = case["failedRun"]
        if case["history"] and case["history"][0].get("worktrees"):
            item["worktrees"] = case["history"][0]["worktrees"]
    out["reaccept"] = sorted(k for k, c in board["cases"].items() if c["reaccept"])
    out["missing_evidence"] = sorted(k for k, c in board["cases"].items()
                                     if c["phase"] == "ready" and c["status"] in ("retained", "partial", "unverified"))
    out["regression"] = sorted(set(board["selection"]["selected"]) | set(out["missing_evidence"]))
    out["regression_unmapped"] = [k for k in out["regression"] if not board["cases"][k].get("tests")]
    out["sources"] = {k: {field: value for field, value in s.items() if field not in ("files", "fileDigests")}
                      for k, s in board["scans"].items()}
    return out
