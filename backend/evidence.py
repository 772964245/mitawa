"""Validate reports and record the results of trusted adapters."""
import datetime
import re
import time

from . import storage, workflow
from .impact.sources import trace
from .project import rule_signature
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
