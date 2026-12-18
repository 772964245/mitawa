"""Advisory selection. Plans and comparisons never change acceptance evidence."""
from collections import Counter
import fnmatch
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import stat

from .. import storage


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

    if (not isinstance(policy, dict) or set(policy) - {"direct", "boundaries", "edges", "routine", "risk", "ignore", "triage"}
            or not keys(policy.get("routine", []))
            or not watches(policy.get("risk", {}), cfg.get("repos", {}))):
        raise ValueError("Invalid impact policy")
    ignored = policy.get("ignore", {})
    if not isinstance(ignored, dict) or any(
            repo not in cfg.get("repos", {}) or not isinstance(lines, list)
            or any(not isinstance(line, str) or "\n" in line or "\0" in line for line in lines)
            for repo, lines in ignored.items()):
        raise ValueError("Invalid impact.ignore")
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


def ignored_path(path, rules):
    """Match path components, without consulting the checkout or Git's own excludes."""
    parts = path.split("/")

    def applies(line):
        directory = line.endswith("/")
        pattern = line.rstrip("/")
        if "/" not in pattern:
            return any(fnmatch.fnmatchcase(part, pattern)
                       for part in (parts[:-1] if directory else parts))
        tokens = pattern.lstrip("/").split("/")

        @lru_cache(None)
        def walk(i, j):
            if i == len(tokens):
                return not directory or j < len(parts)
            if j == len(parts):
                return False
            if tokens[i] == "**":
                return walk(i+1, j) or walk(i, j+1)
            return fnmatch.fnmatchcase(parts[j], tokens[i]) and walk(i+1, j+1)

        return walk(0, 0)

    for line in reversed(rules):
        if line and not line.startswith("#") and applies(line[1:] if line.startswith("!") else line):
            return not line.startswith("!")
    return False


def filter_files(scan, repo, policy):
    rules = policy.get("ignore", {}).get(repo, [])
    if rules:
        skipped = [p for p in scan["files"] if ignored_path(p, rules)
                   and not matches([repo+"/"+p], policy.get("risk", {}))]
        scan["ignored"] = skipped
        scan["files"] = sorted(set(scan["files"]) - set(skipped))
    return scan


def boundary_intact(last, paths, watch, configured):
    # A model cannot supply its own proof. Check the project's pre-existing
    # dependency boundary or the code anchors verified with the previous run.
    if configured:
        return (all(repo in watch and patterns for repo, patterns in configured.items())
                and not matches(paths, configured))
    links = last.get("links", [])
    return bool(links) and all(link.get("line") and link["repo"] in watch and
                               link["repo"]+"/"+link["path"] not in paths for link in links)


def propose(data, cfg, advice=None, frozen=None, *, replay=False, serial=0, triage=False):
    scans = data["scans"]
    unknown = sorted({s.split("@", 1)[0] + "/" + s.split("/", 1)[1] for s in data["unmapped"]})
    policy = cfg.get("impact", {})
    ignored = sorted({scope.split("@")[0]+"/"+path for scope, scan in scans.items()
                      for path in scan.get("ignored", [])})
    items = {}
    uncertain = set()
    owners = Counter()
    for path in {p for case in data["cases"].values() for p in case["hits"]}:
        owners[path] = sum(matches([path], cfg["cases"][k]["watch"])
                           for k, c in data["cases"].items() if c["lane"] != "trash")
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
        missing = not last or (replay and not watch)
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
        boundaries[key] = boundary_intact(last, paths + hits, watch, policy.get("boundaries", {}).get(key))
        if hits:
            reasons.append("文件命中 · " + "、".join(hits))
        direct = matches(paths + hits, policy.get("direct", {}).get(key, {}))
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
        if (unknown and not missing and not risky and not mandatory and last.get("status") == "pass"
                and last.get("checks") and all(check[0] == "pass" for check in last["checks"])):
            uncertain.add(key)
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
    snapshot = digest([data["workspace"], data["revision"], scans, items, policy, data["online"], serial, triage,
                       [n.get("reviewState", {}).get("ticket") for n in data["flow"]]])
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
                if current == "candidate" and boundaries[key] and not triage:
                    item["action"] = "reuse"
                    item["reasons"].append("原有定位文件或登记边界无改动，建议沿用，仍需抽查")
                else:
                    item["reasons"].append("没有可核对的隔离依据，不能降级")
            elif action == "routine" and current != "routine":
                item["reasons"].append("未登记为常规检查，保留本地建议")
            else:
                item["action"] = action
    # Keep historical replay semantics. Daily selection follows one explicit edge only.
    deferred = set()
    if not replay:
        for key, row in items.items():
            case = data["cases"][key]
            if row["action"] != "candidate" and not (key in uncertain and row["action"] == "expand"):
                continue
            if row.get("advice", {}).get("action") in ("must", "related", "expand"):
                continue
            if case.get("assessment", {}).get("state") != "pass":
                continue
            observations = case["history"][0].get("observations") or {}
            if any(not observations.get(t) or observations[t][0] != "pass" for t in case["steps"]):
                continue
            if all(owners[p] > 1 for p in case["hits"]):
                deferred.add(key)
                row["reasons"].append("未定位到直接改动，核对影响后按需追加")
    queue = [k for k,v in items.items() if k not in deferred and
             (v["action"] in SPECIAL or v["required"] or v["hits"])]
    seen = set(queue)
    for source in queue:
        for target in policy.get("edges", {}).get(source, []):
            if target not in items:
                continue
            row = items[target]
            row["reasons"].append("关联入口 · " + source)
            deferred.discard(target)
            if row["action"] in ("reuse","candidate","routine"):
                row["action"] = "related"
            if replay and target not in seen:
                queue.append(target)
                seen.add(target)
    pool = sorted((k for k,v in items.items() if v["action"]=="reuse"),
                  key=lambda k: (items[k]["at"], digest([snapshot,k])))
    return dict(snapshot=snapshot, revision=data["revision"], workspace=data["workspace"],
                unknown=unknown, ignored=ignored, deferred=sorted(deferred), items=items, sample=pool[:1],
                counts=dict(Counter(v["action"] for v in items.values())),
                selected=sorted(k for k,v in items.items() if v["action"] in SPECIAL and k not in deferred),
                dirty=any(s.get("dirty") or s.get("detached") or s.get("branch") or s.get("unknown")
                          or s.get("upstream", s.get("ref")) != s.get("ref") for s in scans.values()),
                remote=data["online"], assisted=bool(advice))


def request_state(db):
    row = db.execute("SELECT id FROM scans WHERE fingerprint GLOB 'retest-v1:*' ORDER BY id DESC LIMIT 1").fetchone()
    return (row[0], storage.extra(db, "scans", row[0])["request"]) if row else (0, {})


def review_keys(board, targets):
    return {k: board["flow"][board["cases"][k]["node"]]["reviewState"]["ticket"]
            for k in targets if k in board["cases"] and
            "reviewState" in board["flow"][board["cases"][k]["node"]]}


def apply_scope(board, request, history):
    plan = board["selection"]
    selected = set(plan["selected"])
    for key in plan["deferred"]:
        case = board["cases"][key]
        if case["hits"]:
            case["lane"] = "impact"
    if request.get("scope"):
        targets = request["targets"]
        stale = (request["revision"] != plan["revision"] or plan["dirty"] or
                 request.get("reviews", {}) != review_keys(board, targets) or
                 any(plan["items"].get(k, {}).get("target") != v or
                     plan["items"][k]["phase"] != "ready" for k,v in targets.items()))
        pending = set(targets)
        if not stale:
            for run in history[:max(0, len(history)-request["runCount"])]:
                k = run["case"]
                if k not in pending or run["versions"] != targets[k]:
                    continue
                case = board["cases"][k]
                if (case["history"] and case["history"][0] is run
                        and run["revision"] == plan["revision"] and case["status"] in ("pass", "fail")):
                    pending.remove(k)
            selected.update(pending)
        plan["manual"] = dict(scope=request["scope"], stale=stale, pending=sorted(pending))
    for k in selected:
        case = board["cases"][k]
        case["lane"] = "verify"
        case["requested"] = not plan.get("manual", {}).get("stale") and k in plan.get("manual", {}).get("pending", [])
    plan["selected"] = sorted(selected)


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
