"""Queue, freeze and compare verification plans."""
from pathlib import Path

from .. import storage, workflow
from ..snapshot import collect
from . import selection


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
