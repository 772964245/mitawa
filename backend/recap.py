"""Read-only delivery history. Report links are hints, not merge receipts."""
import re
import subprocess
from collections import Counter
from functools import lru_cache

from . import storage

SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
SLUG = re.compile(r"[\w-]+/[\w-][\w.-]*")
PULL = re.compile(r"https://github\.com/([\w-]+/[\w.-]+)/pull/([1-9]\d{0,9})/?")
SUBJECT = re.compile(r"^Merge pull request #(\d+)\b|\(#(\d+)\)$")


def details(row):
    value = row.get("details")
    return value if isinstance(value, dict) else {}


def verdict(key, rows, judgment):
    human = next((r for r in rows if details(r).get("automated") is False), None)
    observed = next((r for r in rows if details(r).get("automated") is not False), None)
    chosen = observed or human
    if human and (not observed or observed["status"] == "blocked"
                  or (judgment and observed["status"] != "fail")):
        chosen = human
    state = chosen["status"] if chosen else "unverified"
    if chosen is human and human and not judgment and state == "pass":
        state = "waiting"
    if state == "pass" and (not chosen["checks"] or any(x[0] != "pass" for x in chosen["checks"])):
        state = "partial"
    return dict(case=key, state=state, run=chosen["run"] if chosen else None,
                manual=human["run"] if human else None)


def replays(db, history, latest):
    """Keep earlier comparisons available when a newer plan is frozen."""
    result = {}
    refs = {details(r).get("replay") for r in history
            if isinstance(details(r).get("replay"), str)}
    if latest:
        refs.discard(latest["id"])
    for key in refs:
        if not re.fullmatch(r"[a-f0-9]{64}", key):
            continue
        row = db.execute("SELECT id FROM scans WHERE fingerprint=? ORDER BY id DESC LIMIT 1",
                         ("selection-v1:" + key,)).fetchone()
        if row:
            plan = storage.extra(db, "scans", row[0]).get("plan")
            if plan and plan.get("comparison"):
                result[key] = plan
    return result


def validate(cfg):
    """Validate opt-in adapter metadata. Old projects need no new fields."""
    seen = set()
    if not isinstance(cfg.get("judgmentCases", []), list) or any(
            k not in cfg["cases"] for k in cfg.get("judgmentCases", [])):
        raise ValueError("Invalid manual judgments")
    for entry in cfg.get("deliveries", []):
        name, sha = entry.get("repo"), entry.get("sha")
        if (name not in cfg.get("repos", {}) or not SHA.fullmatch(str(sha))
                or (name, sha) in seen or type(entry.get("pr")) is not int or entry["pr"] <= 0):
            raise ValueError("Invalid delivery checkpoint")
        seen.add((name, sha))
        for change in entry.get("changes", []):
            case = cfg["cases"].get(change.get("case"))
            if (not case or name not in case["watch"] or change.get("kind") not in ("feature", "fix", "change")
                    or not isinstance(change.get("intent"), str) or not change["intent"].strip()):
                raise ValueError("Invalid delivery change")


def enrich(board, cfg, git):
    repos = cfg.get("repos", {})
    active = {k: c for k, c in board["cases"].items() if c["lane"] != "trash"}
    points = board["recap"] = {name: [] for name in repos}
    board["recapWarnings"] = []
    for case in active.values():
        case["pulls"] = []

    @lru_cache(None)
    def commit(name, sha):
        if not isinstance(sha, str) or not SHA.fullmatch(sha):
            return None
        try:
            row = git(repos[name], "show", "-s", "--format=%T%x00%P%x00%s", sha, "--")
            tree, parents, title = row.split("\0", 2)
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        match = SUBJECT.search(title)
        return tree, parents.split(), int(match[1] or match[2]) if match else None

    def link(case, name, number, role, sha):
        slug = repos[name].get("github", "")
        if not isinstance(slug, str) or not SLUG.fullmatch(slug):
            return
        item = dict(slug=slug, pr=number, role=role, sha=sha)
        if item not in case["pulls"]:
            case["pulls"].append(item)

    # A head can supply its own test results, never a main CI/deploy receipt.
    tested = {}
    for entry in cfg.get("deliveries", []):
        name, sha, number = entry["repo"], entry["sha"], entry["pr"]
        info = commit(name, sha)
        if not info or info[2] != number:
            board["recapWarnings"].append(f"{name} #{number} · 无法核实合并提交")
            continue
        if points[name]:
            try:
                git(repos[name], "merge-base", "--is-ancestor", points[name][-1]["sha"], sha)
            except (OSError, subprocess.SubprocessError):
                board["recapWarnings"].append(f"{name} #{number} · 交付顺序不连续")
                continue
        tree, parents, _ = info
        point = dict(repo=name, sha=sha, pr=number, slug=repos[name].get("github", ""),
                     changes=[], gaps=[], counts={})
        for field in ("ci", "installed"):
            proof = entry.get(field)
            if isinstance(proof, dict) and proof.get("sha") == sha:
                if field == "ci" and type(proof.get("run")) is int and proof.get("result") in ("success", "failure"):
                    point[field] = dict(run=proof["run"], result=proof["result"])
                if field == "installed" and proof.get("at"):
                    point[field] = str(proof["at"])
        tested[name, sha] = number
        head = None
        if len(parents) == 2:
            tested[name, parents[1]] = number
            head_info = commit(name, parents[1])
            if head_info and head_info[0] == tree:
                head = parents[1]
        counts = Counter()
        outcomes = {}
        for key, case in active.items():
            if name not in cfg["cases"][key]["watch"]:
                continue
            rows = [r for r in case["history"] if not r.get("worktrees") and r["versions"].get(name) == sha]
            if not rows and head:
                rows = [r for r in case["history"] if not r.get("worktrees") and r["versions"].get(name) == head]
            if not rows:
                continue
            # A change in the contract or another participating repository
            # starts a different evidence set, even at the same local SHA.
            last = rows[0]
            rows = [r for r in rows if r["versions"] == last["versions"]
                    and r.get("contract") == last.get("contract") and r.get("rules") == last.get("rules")]
            link(case, name, number, "tested", last["versions"][name])
            item = verdict(key, rows, key in cfg.get("judgmentCases", []))
            outcomes[key] = item
            counts[item["state"]] += 1
            if item["manual"]:
                counts["manual"] += 1
            if item["state"] != "pass":
                point["gaps"].append(item)
        point["counts"] = dict(counts)
        point["results"] = {k: item["run"] for k, item in outcomes.items()}
        for change in entry.get("changes", []):
            key = change["case"]
            if key not in active:
                continue
            item = outcomes.get(key) or verdict(key, [], False)
            point["changes"].append(dict(item, intent=change["intent"], kind=change["kind"]))
            if key not in outcomes:
                point["gaps"].append(item)
            link(active[key], name, number, change["kind"], sha)
        points[name].append(point)

    for key, case in active.items():
        case["repos"] = list(cfg["cases"][key]["watch"])
        for row in case["history"]:
            url = details(row).get("pr")
            match = PULL.fullmatch(url) if isinstance(url, str) else None
            if not match:
                continue
            slug, number = match[1], int(match[2])
            for name in cfg["cases"][key]["watch"]:
                if repos[name].get("github") != slug:
                    continue
                sha = row["versions"].get(name)
                known = tested.get((name, sha))
                if not known:
                    info = commit(name, sha)
                    known = info[2] if info else None
                link(case, name, number, "tested" if known == number and not row.get("worktrees") else "mention", sha)
        if case["history"]:
            case["assessment"] = verdict(key, [r for r in case["history"]
                if r["versions"] == case["history"][0]["versions"] and
                r.get("contract") == case["history"][0].get("contract") and
                r.get("rules") == case["history"][0].get("rules")], key in cfg.get("judgmentCases", []))
