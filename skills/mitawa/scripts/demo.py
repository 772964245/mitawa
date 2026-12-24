"""Offline demo. No Codex calls, Git writes, network calls or live account data."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:12]


def run(scenario, root):
    # All policies and agent responses in this demo are fixtures.
    scope = ["api/review"]
    decision = "Simulated approval: one final review per draft, no automatic publication"
    base = {"api": "base-1", "editor": "base-1"}
    latest = dict(base)
    candidate = {"api/review": {"deduplicate": False, "publish": False}}
    expected = {"reviews": 1, "published": False}
    task = {"id": "FLOW-DEMO", "decision": decision, "base": base,
            "allowed": scope, "case": "R01", "expected": expected,
            "max_repairs": 2, "repairs": 0}
    history = []

    def record(state, **details):
        event = {"state": state, "candidate": digest(candidate), **details}
        history.append(event)
        task.update(state=state, history=history)
        tmp = root / "task.tmp"
        tmp.write_text(json.dumps(task, indent=2, ensure_ascii=False) + "\n")
        tmp.replace(root / "task.json")
        print(state, details)
        return state

    def simulate_worker():
        if task["repairs"] and scenario != "stuck":
            candidate["api/review"]["deduplicate"] = True
        if scenario == "scope":
            candidate["tests/R01"] = "skip"
        return "PASS"  # Deliberately unreliable self-report.

    def local_ci():
        rules = candidate["api/review"]
        reviews = []
        for draft_id in ["draft-7", "draft-7"]:
            if rules["deduplicate"] and draft_id in reviews:
                continue
            reviews.append(draft_id)
        return {"reviews": len(reviews), "published": rules["publish"]}

    record("ASSIGNED", owner="api")
    while True:
        record("SUBMITTED", worker_claim=simulate_worker())
        outside = sorted(set(candidate) - set(scope))
        if outside:
            return record("BLOCKED_SCOPE", paths=outside)
        if scenario == "missing":
            return record("BLOCKED_NO_EVIDENCE", case="R01")
        actual = local_ci()
        evidence = {"case": "R01", "base": dict(base), "candidate": digest(candidate),
                    "actual": actual, "expected": expected}
        if actual != expected:
            record("FAILED", evidence=evidence)
            if task["repairs"] >= task["max_repairs"]:
                return record("BLOCKED_RETRY_LIMIT")
            task["repairs"] += 1
            record("REPAIR", owner="api", attempt=task["repairs"], case="R01",
                   expected=expected, actual=actual, allowed=scope)
            continue
        record("CHECK_PASSED", evidence=evidence)
        if scenario == "drift":
            latest["editor"] = "base-2"
        if latest != evidence["base"] or digest(candidate) != evidence["candidate"]:
            return record("STALE_REINTEGRATE", latest=latest)
        return record("AWAITING_HUMAN_ACCEPTANCE", case="R01")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["repair", "drift", "scope", "stuck", "missing"],
                        nargs="?", default="repair")
    args = parser.parse_args()
    directory = Path(tempfile.mkdtemp(prefix="mitawa-demo-"))
    print("DEMO", directory / "task.json")
    result = run(args.scenario, directory)
    raise SystemExit(0 if result == "AWAITING_HUMAN_ACCEPTANCE" else 1)
