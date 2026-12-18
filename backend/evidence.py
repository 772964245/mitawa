"""Validate reports and record the results of trusted adapters."""
import datetime
import re
import time

from . import storage, workflow
from .impact import selection
from .impact.sources import changed, trace, worktree_id
from .project import rule_signature, test_scope
from .serialization import signature
from .web.render import render


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def record(root, report, online=False, expected_revision=None):
    with storage.connect(root) as db:
        cfg = storage.project(db)
        revision = storage.latest(db)
    if not cfg:
        raise ValueError("Configure a project first")
    if expected_revision is not None and revision != expected_revision:
        raise ValueError("Project changed during this run")
    case = cfg["cases"][report["case"]]
    if "worktrees" in report:
        local = report["worktrees"]
        if (not isinstance(local, dict) or not local or not local.keys() <= case["watch"].keys()
                or not all(isinstance(v, str) and re.fullmatch(r"[a-f0-9]{64}", v) for v in local.values())):
            raise ValueError("Invalid worktree evidence")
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


def worktrees(cfg, case, versions, *, scans=None):
    snapshots = {}
    for key in case["watch"]:
        repo = cfg["repos"][key]
        if not repo.get("working", True):
            continue
        scan = changed(repo, versions[key])
        if scan.get("unknown") or scan.get("head") != versions[key] or scan.get("detached"):
            raise ValueError("Cannot verify the tested checkout")
        if scans is not None:
            scans[key] = scan
        if scan.get("dirty"):
            snapshots[key] = worktree_id(scan)
    return snapshots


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
    before = {}
    try:
        scans = {}
        before = worktrees(cfg, case, versions, scans=scans)
        code, result = adapter(key, run)
        if code != 0 and result["status"] == "pass":
            raise ValueError("runner failed")
        if result.get("versions", versions) != versions or before != worktrees(cfg, case, versions):
            raise ValueError("different source snapshot")
    except Exception as exc:
        result = dict(status="blocked", headline="执行受阻 · " + type(exc).__name__)
        code = 1
    if before:
        result["worktrees"] = before
        result["inputs"] = {k: selection.input_digest(cfg, key, k, v) for k, v in scans.items()}
    result.update(case=key, run=run, versions=versions, contract=contract)
    if token:
        result["ticket"] = token
    result.setdefault("at", at)
    result.setdefault("seconds", round(time.monotonic() - started, 3))
    record(root, result, online, revision)
    render(root, online)
    return code or (0 if result["status"] == "pass" else 1)


def run_regression(root, workspace, runner, *, keys=None):
    """Run a trusted suite once. Bind only explicit test outcomes to ready cases."""
    from .snapshot import collect

    data = collect(root)
    if workspace != data["workspace"]:
        raise ValueError("Different workspace")
    plan = data["selection"]
    requested = set(plan["selected"] if keys is None else keys)
    with storage.connect(root) as db:
        cfg = storage.project(db)
        if storage.latest(db) != data["revision"] or workflow.identity(db) != workspace:
            raise storage.LayoutConflict("Project changed")
        bindings = cfg.get("impact", {}).get("tests", {})
        reports = {}
        for key in sorted(requested):
            case = data["cases"][key]
            binding = bindings.get(key)
            if (case["phase"] != "ready" or not binding or binding["scope"] != test_scope(cfg, key)
                    or key in cfg.get("judgmentCases", [])):
                continue
            item = plan["items"][key]
            report = dict(case=key, versions=item["target"], contract=item["contract"],
                          rules=item["rules"], input=case["input"])
            review = data["flow"][case["node"]].get("reviewState")
            if review:
                report["ticket"] = review["ticket"]
            workflow.check_report(db, cfg, report)
            reports[key] = report
    versions = {k: v for report in reports.values() for k, v in report["versions"].items()}
    if not reports:
        return {}
    if any(not v or not cfg["repos"][k].get("working", True) for k, v in versions.items()):
        raise ValueError("Expected a local checkout for regression")
    scans = {}
    before = worktrees(cfg, {"watch": versions}, versions, scans=scans)
    outcomes = runner()
    if before != worktrees(cfg, {"watch": versions}, versions):
        raise ValueError("Source changed during regression")
    if collect(root)["selection"]["snapshot"] != plan["snapshot"]:
        raise storage.LayoutConflict("Verification plan changed during regression")
    written = {}
    for key, report in reports.items():
        tests = bindings[key]["tests"]
        checks = []
        for name in tests:
            result = outcomes.get(name)
            if (isinstance(result, (tuple, list)) and len(result) == 2 and result[0] in ("pass", "fail")
                    and isinstance(result[1], str) and result[1].strip()):
                checks.append([result[0], name, result[1]])
        failed = [name for state, name, _ in checks if state == "fail"]
        if not failed and len(checks) != len(tests):
            continue
        local = {k: before[k] for k in report["versions"] if k in before}
        if local:
            report["worktrees"] = local
            report["inputs"] = {k: selection.input_digest(cfg, key, k, scans[k]) for k in report["versions"]}
        report.update(status="fail" if failed else "pass", checks=checks,
                      headline="回归失败 · " + "、".join(failed) if failed else f"关联测试 {len(checks)} 项通过",
                      details=dict(tests=tests, snapshot=plan["snapshot"]))
        if not failed:
            report["observations"] = {step: ["pass", "、".join(tests)] for step in data["cases"][key]["steps"]}
        written[key] = record(root, report, expected_revision=data["revision"])["status"]
    return written
