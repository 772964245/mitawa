"""Verify declared behavior boundaries against Git. Never change a run verdict."""
from functools import lru_cache
import hashlib
from pathlib import Path
import re
import subprocess


def validate(cfg):
    groups = cfg.get("impact", {}).get("triage", {})
    if not isinstance(groups, dict):
        raise ValueError("Invalid triage groups")
    seen = set()
    for name, group in groups.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(group, dict):
            raise ValueError("Expected a named triage group")
        keys, paths = group.get("cases"), group.get("paths", {})
        when = group.get("when", "change")
        if (set(group) - {"cases", "paths", "reason", "when", "priority"}
                or not isinstance(keys, list) or not keys
                or not isinstance(group.get("reason"), str) or not group["reason"].strip()
                or when not in ("change", "merge", "process")
                or type(group.get("priority", 0)) is not int
                or not isinstance(paths, dict) or bool(paths) != (when == "change")):
            raise ValueError("Invalid triage boundary")
        for key in keys:
            if (not isinstance(key, str) or key in seen or key not in cfg["cases"]
                    or (paths and paths.keys() != cfg["cases"][key]["watch"].keys())):
                raise ValueError("Each case needs one group covering its watched repositories")
            seen.add(key)
        for entries in paths.values():
            if not isinstance(entries, list) or not entries:
                raise ValueError("Missing paths")
            for entry in entries:
                fields = [entry] if isinstance(entry, str) else entry
                if (not isinstance(fields, list) or len(fields) != (1 if isinstance(entry, str) else 3)
                        or not all(isinstance(s, str) and s.strip() and "\0" not in s for s in fields)
                        or any(s in ("", ".", "..") for s in fields[0].split("/"))):
                    raise ValueError("Expected a literal path or [path, start, end]")


def paths(cfg, key):
    for group in cfg.get("impact", {}).get("triage", {}).values():
        if key in group["cases"]:
            return {repo: [e if isinstance(e, str) else e[0] for e in entries]
                    for repo, entries in group.get("paths", {}).items()}
    return {}


def reader(cfg):
    @lru_cache(maxsize=32)
    def contents(repo, sha, path):
        if not re.fullmatch("[0-9a-f]{40,64}", sha):
            raise ValueError("Unknown version")
        cmd = ["git", "--no-optional-locks", "-C", str(Path(cfg["repos"][repo]["path"]).expanduser()),
               "cat-file", "blob", sha+":"+path]
        return subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=10)

    @lru_cache(maxsize=128)
    def blob(repo, sha, path, markers):
        data = contents(repo, sha, path)
        if markers:
            start, end = [m.encode() for m in markers]
            if data.count(start) != 1 or data.count(end) != 1:
                raise ValueError("Ambiguous anchors")
            left = data.index(start)
            right = data.index(end, left+len(start))
            data = data[left:right]
        return hashlib.sha256(data).hexdigest()

    def compare(group, item):
        proof = []
        same = True
        for repo, entries in group["paths"].items():
            for spec in entries:
                path, *markers = [spec] if isinstance(spec, str) else spec
                label = repo+"/"+path+(" · "+markers[0]+" → "+markers[1] if markers else "")
                try:
                    a, b = [blob(repo, item[field][repo], path, tuple(markers))
                            for field in ("base", "target")]
                except (KeyError, ValueError, OSError, subprocess.SubprocessError):
                    proof.append(label+" · 缺少文件或定位不唯一")
                    same = False
                else:
                    proof.append(label+" · "+a[:12]+(" 未变" if a == b else " → "+b[:12]))
                    same = same and a == b
        return same, proof
    return compare


def apply(board, cfg):
    plan = board["selection"]
    groups = cfg.get("impact", {}).get("triage", {})
    routes = {key: name for name, group in groups.items() for key in group["cases"]}
    cases = board["cases"]
    items = plan["items"]
    failed = {routes[k] for k, item in items.items() if k in routes and item["previous"] == "fail"}
    compare = reader(cfg)
    selected, deferred = set(plan["selected"]), set(plan["deferred"])
    result = {k: [] for k in ("retest", "reuse", "merge", "process")}
    for key in sorted(items):
        case, item = cases[key], items[key]
        name = routes.get(key)
        if case["phase"] != "ready":
            continue
        if key not in deferred or not case["hits"]:
            if (name not in failed or item["action"] in ("todo", "blocked")
                    or item["previous"] != "pass"):
                continue
        group = groups.get(name)
        action = "retest"
        if key in selected:
            proof = ["手动清单优先"]
        elif name in failed:
            proof = ["同组存在失败，暂停沿用"]
        elif not group:
            proof = ["尚无可验证的依赖边界，交由 Codex 补查"]
        elif plan["dirty"] or plan["unknown"]:
            proof = ["有未固定版本或未归类路径，无法确认隔离"]
        elif group.get("when") in ("merge","process"):
            action = group["when"]
            proof = ["等待实际主线证据" if action == "merge" else "独立追踪流程偏差"]
        else:
            same, proof = compare(group, item)
            if same:
                action = "reuse"
        if group:
            proof.insert(0, name+" · "+group["reason"])
        item.update(triage=action, proof=proof)
        case["triage"] = action
        result[action].append(key)
        if action == "retest":
            case["lane"] = "verify"
            selected.add(key)
            deferred.discard(key)
    plan.update(triage=result, selected=sorted(selected), deferred=sorted(deferred))
    plan["sample"] = sorted(result["reuse"], key=lambda k: (
        -groups[routes[k]].get("priority", 0), items[k]["at"], k))[:1] or plan["sample"]
