"""Project revisions, graph validation and case rule fingerprints."""
import copy

from . import recap, storage, workflow
from .impact import selection, triage as routing
from .serialization import signature


def rule_signature(cfg, case):
    pages = cfg.get("flow", [])
    if not pages:
        return None
    node = pages[case.get("node", 0)]

    def rules(n):
        return {k: ([rules(c) for c in v] if k in ("logic", "children") else v)
                for k, v in n.items() if k not in ("x", "y", "image", "imageLabel")}

    if node.get("review"):
        return signature(workflow.scope({"page":node},case))
    if not node.get("logic"):
        return None
    page = {k:v for k,v in node.items() if k not in ("module","previews","source","review","document")}
    return signature(rules(dict(page, id=node.get("id", str(case.get("node", 0))))))


def graph_ids(nodes):
    ids = {n["id"] for n in nodes}
    if len(ids) != len(nodes) or any(not isinstance(i, str) or not i for i in ids):
        raise ValueError("Nodes need unique string IDs")
    for node in nodes:
        for edge in node.get("next", []):
            if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in ids:
                raise ValueError("Expected [local target ID, label]")
    return ids


def steps_in(nodes):
    ids = graph_ids(nodes)
    for node in nodes:
        children = steps_in(node.get("children", []))
        if ids.intersection(children):
            raise ValueError("Duplicate logic step")
        ids.update(children)
    return ids


def configure(root, config, tickets=None):
    """Add an immutable project revision after validating all graph references."""
    cfg = copy.deepcopy(config)
    if not isinstance(cfg.get("cases"), dict) or not cfg["cases"] or not cfg.get("title"):
        raise ValueError("A title and at least one case are required")
    if not cfg.get("flow"):
        cfg["flow"] = [dict(name=cfg["title"])]
    with storage.connect(root, write=True) as db:
        # Match legacy, unnamed IDs by unique page name, never by a new array index.
        previous = {}
        reserved = {n["id"] for n in cfg["flow"] if "id" in n}
        used = set(reserved)
        for key, name in db.execute("SELECT page_key,name FROM pages ORDER BY revision DESC"):
            previous.setdefault(name, set()).add(key)
            reserved.add(key)
        next_id = 0
        for node in cfg["flow"]:
            if "id" in node:
                continue
            candidates = previous.get(node["name"], set()) - used
            if len(candidates) == 1:
                node["id"] = candidates.pop()
            else:
                while str(next_id) in reserved:
                    next_id += 1
                node["id"] = str(next_id)
                reserved.add(node["id"])
            used.add(node["id"])
        graph_ids(cfg["flow"])
        known = [steps_in(n.get("logic", [])) for n in cfg["flow"]]
        for key, case in cfg["cases"].items():
            idx = case.setdefault("node", 0)
            if type(idx) is not int or not 0 <= idx < len(known) or not set(case.get("steps", [])) <= known[idx]:
                raise ValueError("Unknown page or logic step for " + key)
            if not isinstance(case.get("watch"), dict) or not set(case["watch"]) <= set(cfg.get("repos", {})):
                raise ValueError("Unknown watched repository for " + key)
        previous = storage.latest(db)
        selection.validate(cfg)
        recap.validate(cfg)
        routing.validate(cfg)
        rev = storage.save_project(db, cfg, signature(cfg))
        workflow.sync(db, previous, rev, tickets or {})
        return rev


def test_scope(cfg, key):
    """Pin reviewed test IDs to this case, its platform, rules and specification."""
    case = dict({"node": 0}, **cfg["cases"][key])
    page = cfg["flow"][case["node"]]
    return signature([key, case, page["id"], rule_signature(cfg, case), page.get("document")])
