"""Advisory selection. Plans and comparisons never change acceptance evidence."""
from collections import Counter
import fnmatch
import hashlib
import json
from pathlib import Path
import stat

import storage


SPECIAL = {"must", "related", "candidate", "expand"}
PREFIX = "selection-v1:"


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def dirty_digest(repo, paths):
    """Distinguish different edits to the same filenames without saving their contents."""
    h = hashlib.sha256()
    for name in sorted(paths):
        path = Path(repo["path"]).expanduser() / name
        h.update(name.encode())
        try:
            mode = path.lstat().st_mode
            h.update(str(mode).encode())
            if stat.S_ISREG(mode):
                with path.open("rb") as f:
                    for part in iter(lambda: f.read(65536), b""):
                        h.update(part)
            elif stat.S_ISLNK(mode):
                h.update(str(path.readlink()).encode())
            else:
                raise ValueError("Unresolved working tree entry")
        except FileNotFoundError:
            h.update(b"deleted")
    return h.hexdigest()


def validate(cfg):
    """Policies are supplied by the project, never by a model response."""
    policy = cfg.get("impact", {})
    cases = cfg["cases"]
    def keys(values):
        return isinstance(values, list) and all(isinstance(k, str) and k in cases for k in values)

    def watches(patterns, known):
        return isinstance(patterns, dict) and all(
            repo in known and isinstance(globs, list) and globs and
            all(isinstance(p, str) and p for p in globs) for repo, globs in patterns.items())

    if (not isinstance(policy, dict) or set(policy) - {"direct", "boundaries", "edges", "routine", "risk"}
            or not keys(policy.get("routine", []))
            or not watches(policy.get("risk", {}), cfg.get("repos", {}))):
        raise ValueError("Invalid impact policy")
    for field in ("direct", "boundaries", "edges"):
        mapping = policy.get(field, {})
        if not isinstance(mapping, dict) or not set(mapping) <= cases.keys():
            raise ValueError("Invalid impact cases")
        for key, value in mapping.items():
            if not (keys(value) if field == "edges" else watches(value, cases[key]["watch"])):
                raise ValueError("Invalid impact dependencies")


def matches(paths, patterns):
    return any(fnmatch.fnmatchcase(path, repo + "/" + pattern)
               for repo, globs in patterns.items() for pattern in globs for path in paths)


def boundary_intact(last, paths, watch, configured):
    # A model cannot supply its own proof. Check the project's pre-existing
    # dependency boundary or the code anchors verified with the previous run.
    if configured:
        return (all(repo in watch and patterns for repo, patterns in configured.items())
                and not matches(paths, configured))
    links = last.get("links", [])
    return bool(links) and all(link.get("line") and link["repo"] in watch and
                               link["repo"]+"/"+link["path"] not in paths for link in links)


def propose(data, cfg, advice=None, frozen=None):
    scans = data["scans"]
    unknown = sorted({s.split("@", 1)[0] + "/" + s.split("/", 1)[1] for s in data["unmapped"]})
    policy = cfg.get("impact", {})
    items = {}
    boundaries = {}
    widen = set()
    if frozen:
        for key in frozen.get("comparison", {}).get("missedFailures", []):
            case = data["cases"].get(key)
            if case and case["status"] != "pass":
                widen.add(case["node"])
    for key, case in data["cases"].items():
        if case["lane"] == "trash":
            continue
        last = next(iter(case["history"]), {})
        base = last.get("versions", {})
        hits = list(case["hits"])
        reasons = list(case["alerts"])
        watch = cfg["cases"][key]["watch"]
        missing = not watch or not last
        paths = []
        targets = {}
        for repo in watch:
            scan = scans.get(repo + "@" + base.get(repo, "new")[:12], {})
            if not scan or scan.get("unknown") or scan.get("detached"):
                missing = True
            paths.extend(repo + "/" + f for f in scan.get("files", []))
            targets[repo] = scan.get("ref", "")
        page = cfg["flow"][case["node"]]
        for path in paths:
            if path not in hits and matches([path], page.get("watch", {})):
                hits.append(path)
        boundaries[key] = boundary_intact(last, paths, watch, policy.get("boundaries", {}).get(key))
        if hits:
            reasons.append("文件命中 · " + "、".join(hits))
        direct = matches(paths, policy.get("direct", {}).get(key, {}))
        if direct:
            reasons.append("直接依赖发生变化")
        if last.get("status") == "fail":
            reasons.append("上次失败，需复测")
        if case["alerts"]:
            reasons.append("基线或规则需要复核")
        mandatory = direct or last.get("status") == "fail" or bool(case["alerts"])
        if missing:
            reasons.append("缺少可比的仓库或基线")
        if unknown:
            reasons.append("存在未归类改动")
        risky = matches(paths, policy.get("risk", {}))
        if case["node"] in widen:
            risky = True
            reasons.append("同一流程出现漏选失败，暂停沿用")
        if risky:
            reasons.append("共享或高风险路径改动，必要时全量回归")
        if case["phase"] != "ready":
            action = "todo"
            reasons.append("尚未提交验证 · " + case["phase"])
        elif last.get("status") == "blocked":
            action = "blocked"
            reasons.append(last["headline"])
        elif mandatory:
            action = "must"
        elif not last or missing or unknown or risky or not last.get("checks") or any(
                check[0] != "pass" for check in last["checks"]):
            action = "expand"
            reasons.append("证据或范围不足，扩大复测")
        elif key in policy.get("routine", []):
            action = "routine"
            reasons.append("已登记常规检查")
        elif hits:
            action = "candidate"
            reasons.append("只有文件级命中，保留复测")
        else:
            action = "reuse"
            reasons.append("原证据通过，已登记依赖无命中")
        items[key] = dict(name=case["name"], action=action, local=action, reasons=reasons,
                          hits=hits, base=base, target=targets, previous=last.get("status","unverified"),
                          at=last.get("at",""), run=last.get("run",""), contract=case["contract"],
                          rules=case["rules"], phase=case["phase"], required=mandatory,
                          page=page["id"], document=digest(page.get("document")),
                          edition=page.get("reviewState", {}).get("ticket", {}).get("editionId"))
    snapshot = digest([data["workspace"], data["revision"], scans, items, policy, data["online"]])
    if advice is not None:
        if not isinstance(advice, dict) or not isinstance(advice.get("items"),dict):
            raise ValueError("Expected snapshot and items")
        if advice.get("snapshot") != snapshot:
            raise ValueError("Selection snapshot changed. Recompute the plan first")
        for key, note in advice["items"].items():
            if key not in items:
                raise ValueError("Unknown or archived case")
            item = items[key]
            if not isinstance(note, dict):
                raise ValueError("Invalid suggestion")
            action, reason = note.get("action"), note.get("reason")
            if action not in ("related","must","reuse","routine","expand") or not isinstance(reason,str) or not reason.strip():
                raise ValueError("Advice requires a supported action and a reason")
            item["advice"] = dict(action=action, reason=reason)
            current = item["local"]
            if current in ("must","todo","blocked","expand"):
                if action != current:
                    item["reasons"].append("保留本地约束")
            elif action == "reuse" and current != "reuse":
                # Require a registered boundary on the same baseline. A prose claim is insufficient.
                if current == "candidate" and boundaries[key]:
                    item["action"] = "reuse"
                    item["reasons"].append("原有定位文件或登记边界无改动，建议沿用，仍需抽查")
                else:
                    item["reasons"].append("没有可核对的隔离依据，不能降级")
            elif action == "routine" and current != "routine":
                item["reasons"].append("未登记为常规检查，保留本地建议")
            else:
                item["action"] = action
    # Propagate through explicit edges even when an intermediate case is blocked.
    queue = [k for k,v in items.items() if v["action"] in SPECIAL or v["required"] or v["hits"]]
    seen = set(queue)
    for source in queue:
        for target in policy.get("edges", {}).get(source, []):
            if target not in items:
                continue
            row = items[target]
            row["reasons"].append("关联入口 · " + source)
            if row["action"] in ("reuse","candidate","routine"):
                row["action"] = "related"
            if target not in seen:
                queue.append(target)
                seen.add(target)
    pool = sorted((k for k,v in items.items() if v["action"]=="reuse"),
                  key=lambda k: (items[k]["at"], digest([snapshot,k])))
    return dict(snapshot=snapshot, revision=data["revision"], workspace=data["workspace"],
                unknown=unknown, items=items, sample=pool[:1],
                counts=dict(Counter(v["action"] for v in items.values())),
                selected=sorted(k for k,v in items.items() if v["action"] in SPECIAL),
                dirty=any(s.get("dirty") or s.get("detached") or s.get("branch") or s.get("unknown")
                          or s.get("upstream", s.get("ref")) != s.get("ref") for s in scans.values()),
                remote=data["online"], assisted=bool(advice))


def split_shared_hits(board, cfg):
    """Separate triage from verification without changing evidence or skipping tests."""
    items = board["selection"]["items"]
    owners = Counter()

    def shared(path):
        if path not in owners:
            owners[path] = sum(matches([path], cfg["cases"][k]["watch"]) for k in items)
        return owners[path] > 1

    for key, item in items.items():
        case = board["cases"][key]
        if (case["lane"] != "verify" or item["action"] != "candidate"
                or item["previous"] != "pass" or case["assessment"]["state"] != "pass"
                or not case["hits"] or not all(map(shared, item["hits"]))):
            continue
        observations = case["history"][0].get("observations") or {}
        if any(not observations.get(step) or observations[step][0] != "pass" for step in case["steps"]):
            continue
        case["lane"] = "impact"


def latest(db):
    row = db.execute("SELECT id FROM scans WHERE fingerprint GLOB ? ORDER BY id DESC LIMIT 1",
                     (PREFIX+"*",)).fetchone()
    return storage.extra(db, "scans", row[0])["plan"] if row else None


def freeze(db, plan):
    data = dict(plan, at=storage.timestamp(), runCount=db.execute("SELECT count(*) FROM runs").fetchone()[0])
    data["id"] = digest(data)
    storage.insert(db, "scans", dict(at=data["at"], fingerprint=PREFIX+data["id"]), {"plan":data})
    return data


def compare(db, request):
    plan = latest(db)
    if not plan or plan["id"] != request["id"]:
        raise ValueError("Expected the latest frozen plan ID")
    if not isinstance(request.get("reference"), list):
        raise ValueError("Reference must be a list of case IDs")
    reference = set(request["reference"])
    items = plan["items"]
    if not reference <= items.keys():
        raise ValueError("Unknown reference case")
    selected = set(plan["selected"])
    outcomes = {}
    failures = set()
    rows = storage.runs(db)
    cutoff = plan["observedRuns"] if plan["replay"] else plan["runCount"]
    rows = rows[:max(0, len(rows)-cutoff)]
    documents = {}
    for run in rows:
        k = run["case"]
        if k not in items or not items[k]["target"] or plan["dirty"]:
            continue
        item = items[k]
        if (run["versions"] != item["target"] or run["contract"] != item["contract"]
                or run.get("rules") != item["rules"] or run["run"] == item["run"]):
            continue
        if run["revision"] < plan["revision"]:
            continue
        if item["edition"] is not None:
            token = run.get("ticket", {})
            if token.get("page") != item["page"] or token.get("editionId") != item["edition"]:
                continue
            rev = run["revision"]
            if rev not in documents:
                documents[rev] = {n["id"]:digest(n.get("document"))
                                  for n in storage.project(db, rev)["flow"]}
            if documents[rev].get(item["page"]) != item["document"]:
                continue
        if run["status"] == "fail":
            failures.add(k)
        outcomes.setdefault(k, run["status"] if run["status"]!="pass" or (
            run["checks"] and all(c[0]=="pass" for c in run["checks"])) else "partial")
    result = dict(missed=sorted(reference-selected), extra=sorted(selected-reference),
                  matched=sorted(selected & reference), missedFailures=sorted(failures-selected),
                  failures=sorted(failures), outcomes=outcomes,
                  unresolved=sorted(k for k in items if outcomes.get(k) not in ("pass","fail")))
    return result
