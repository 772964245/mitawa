"""Project routing and review decisions. A revision is a save, an edition is a user choice."""
from pathlib import Path
from contextlib import closing
import sqlite3

from . import storage


def identity(db):
    return db.execute("SELECT workspace FROM canvas_settings").fetchone()[0]


def inspect_project(root):
    path = Path(root) / storage.NAME
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing project")
    with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if storage.schema_version(db) < 3 or not storage.latest(db):
            raise ValueError("Open this project separately before registering")
        return identity(db), db.execute("SELECT title FROM revisions ORDER BY id DESC LIMIT 1").fetchone()[0]


def register(root, directory):
    directory = Path(directory).resolve(strict=True)
    uid, title = inspect_project(directory)
    with storage.connect(root, write=True) as db:
        if uid == identity(db):
            raise ValueError("Duplicate workspace")
        existing = db.execute("SELECT directory FROM projects WHERE workspace=?", (uid,)).fetchone()
        if existing and existing[0] != str(directory):
            raise ValueError("Workspace already registered at another path")
        db.execute("INSERT INTO projects VALUES(?,?,?) ON CONFLICT(workspace) DO UPDATE SET title=excluded.title",
                   (uid, str(directory), title))
    return uid


def registry(root):
    with storage.connect(root) as db:
        return {identity(db): (Path(root), db.execute(
            "SELECT title FROM revisions ORDER BY id DESC LIMIT 1").fetchone()[0] if storage.latest(db) else "Mitawa"),
                **{uid: (Path(path), title) for uid, path, title in db.execute(
                    "SELECT workspace,directory,title FROM projects")}}


def navigation(db):
    return dict(storage.extra(db, "navigation", 1),
                serial=db.execute("SELECT generation FROM navigation").fetchone()[0])


def save_navigation(root, payload):
    state = payload["state"]
    if (not isinstance(state, dict) or state.get("platform") not in ("web","h5")
            or not isinstance(state.get("expanded"), list)
            or not all(isinstance(k, str) for k in state["expanded"])
            or not isinstance(state.get("scope"), list) or len(state["scope"]) != 3
            or not all(isinstance(k, str) for k in state["scope"])
            or state.get("tab") not in range(5)
            or set(state) - {"platform","expanded","scope","selected","tab","focusCase","closed"}):
        raise ValueError("Invalid state")
    with storage.connect(root, write=True) as db:
        if payload.get("workspace") != identity(db) or payload.get("serial") != navigation(db)["serial"]:
            raise storage.LayoutConflict("Navigation changed")
        db.execute("DELETE FROM attributes WHERE owner='navigation' AND owner_id=1")
        storage.attributes(db, "navigation", 1, state)
        db.execute("UPDATE navigation SET generation=generation+1")
        return navigation(db)["serial"]


def fragment(cfg, key):
    for i, page in enumerate(cfg["flow"]):
        if page["id"] == key:
            return dict(page=page, cases={k:c for k,c in cfg["cases"].items() if c["node"] == i})
    raise ValueError("Missing review page")


def preview(root, key, edition):
    with storage.connect(root) as db:
        row = db.execute("SELECT revision FROM editions WHERE page_key=? AND edition=?", (key,edition)).fetchone()
        if not row:
            raise ValueError("Unknown edition")
        part = fragment(storage.project(db, row[0]), key)
        for run in storage.runs(db):
            k = run["case"]
            token = run.get("ticket",{})
            if k in part["cases"] and token.get("page") == key and token.get("editionId") == edition:
                part["cases"][k].setdefault("history",[]).append(run)
        return part


def ticket(db, key):
    row = db.execute("SELECT edition,generation FROM reviews WHERE page_key=?", (key,)).fetchone()
    return dict(workspace=identity(db), page=key, editionId=row[0], generation=row[1]) if row else None


def guard(db, key, token):
    current = ticket(db, key)
    if not current or not isinstance(token, dict) or any(token.get(k) != v for k,v in current.items()):
        raise storage.LayoutConflict("Missing or stale review ticket")
    return current["editionId"]


def log(db, key, action, revision):
    db.execute("UPDATE reviews SET generation=generation+1 WHERE page_key=?", (key,))
    db.execute("INSERT INTO review_log(page_key,edition,revision,at,action) "
               "SELECT page_key,edition,?,?,? FROM reviews WHERE page_key=?",
               (revision,storage.timestamp(),action,key))


def track(db, key, revision, earlier=()):
    db.execute("INSERT INTO reviews(page_key,edition) VALUES(?,1)", (key,))
    for number, rev in enumerate([*earlier,revision], 1):
        fragment(storage.project(db, rev), key)
        db.execute("INSERT INTO editions VALUES(?,?,?)", (key,number,rev))
        db.execute("UPDATE reviews SET edition=? WHERE page_key=?", (number,key))
        log(db, key, "draft", rev)


def sync(db, previous, rev, tickets):
    for key, token in tickets.items():
        guard(db,key,token)
    if previous == rev:
        return
    cfg = storage.project(db)
    old = storage.project(db, previous) if previous else None
    tracked = set()
    for key, number, trashed in db.execute("SELECT page_key,edition,trashed FROM reviews").fetchall():
        tracked.add(key)
        if fragment(cfg,key) == fragment(old,key):
            continue
        guard(db,key,tickets.get(key))
        if trashed:
            raise storage.LayoutConflict("In recycle bin")
        db.execute("UPDATE editions SET revision=? WHERE page_key=? AND edition=?", (rev,key,number))
        log(db,key,"edit",rev)
    for n in cfg["flow"]:
        if n.get("review") and n["id"] not in tracked:
            track(db,n["id"],rev)


def scope(part, case):
    """Structured rules fingerprint. Compare the document separately for older runs."""
    def walk(nodes):
        for node in nodes:
            if node["id"] in case.get("steps", []):
                yield {k:v for k,v in node.items() if k not in ("x","y","children","name")}
            yield from walk(node.get("children", []))
    page = part["page"]
    return (page.get("policy"), page.get("decisions"), page.get("next"), list(walk(page.get("logic", []))),
            {k:v for k,v in case.items() if k not in ("node","name","layer")})


def unchanged(part, baseline, k):
    return (k in baseline["cases"]
            and part["page"].get("document") == baseline["page"].get("document")
            and scope(part,part["cases"][k]) == scope(baseline,baseline["cases"][k]))


def states(db, cfg, history=(), *, obsolete=None):
    # Runs are newest first. Retain the original fingerprint format and compare
    # the spec at the tested revision, even after the new text is approved.
    tested = {}
    for run in history:
        token = run.get("ticket")
        if token:
            edition = (token["page"], token["editionId"])
            tested.setdefault(edition, {}).setdefault(run["case"], run["revision"])
    cache = {storage.latest(db): cfg}
    def snapshot(rev, key):
        if rev not in cache:
            cache[rev] = storage.project(db,rev)
        return fragment(cache[rev],key)

    result = {}
    for key, number, approved, trashed in db.execute("SELECT page_key,edition,approved,trashed FROM reviews"):
        part = fragment(cfg,key)
        base = snapshot(approved,key) if approved else None
        document = part["page"].get("document")
        document_changed = bool(base and base["page"].get("document") != document)
        outdated = [k for k, rev in tested.get((key, number), {}).items()
                    if k in part["cases"] and snapshot(rev, key)["page"].get("document") != document]
        # A blocked run after reapproval cannot revive a pass for an older document.
        if obsolete is not None:
            revisions = {r["revision"] for r in history if r.get("ticket", {}).get("page") == key}
            obsolete[key] = {rev for rev in revisions if snapshot(rev, key)["page"].get("document") != document}
        pending = [k for k in part["cases"] if not base or not unchanged(part,base,k)]
        removed = sorted(set(base["cases"])-set(part["cases"])) if base else []
        phases = {}
        for k,phase,rev in db.execute("SELECT case_key,phase,revision FROM progress "
                                      "WHERE page_key=? AND edition=?", (key,number)):
            if k in part["cases"] and unchanged(part,snapshot(rev,key),k):
                phases[k] = phase
        versions = [r[0] for r in db.execute("SELECT edition FROM editions WHERE page_key=? ORDER BY edition",(key,))]
        logs = [dict(action=a,edition=e,revision=r,at=t) for a,e,r,t in db.execute(
            "SELECT action,edition,revision,at FROM review_log WHERE page_key=? ORDER BY id DESC",(key,))]
        for entry in logs:
            if entry["action"] != "edit":
                continue
            new = snapshot(entry["revision"],key)
            old = snapshot(entry["revision"]-1,key)
            lines = []
            for field in ("name","desc","policy","decisions","document"):
                a,b = old["page"].get(field,""),new["page"].get(field,"")
                if a != b:
                    lines.append(str(a)[:180]+" → "+str(b)[:180])
            if old["page"].get("logic") != new["page"].get("logic"):
                lines.append("流程逻辑已更新")
            for k in sorted(old["cases"].keys() | new["cases"].keys()):
                a,b = old["cases"].get(k,{}),new["cases"].get(k,{})
                if a != b:
                    lines.append((b or a)["name"]+" · "+a.get("expect","新增")+" → "+b.get("expect","移除"))
            entry["changes"] = lines or ["更新展示内容"]
        result[key] = dict(ticket=ticket(db,key), versions=versions, selected=number if approved else None,
                           approved=approved, trashed=bool(trashed), pending=pending, removed=removed,
                           documentChanged=document_changed, outdatedDocuments=outdated,
                           phases=phases, log=logs)
    return result


def check_report(db, cfg, report):
    k = report["case"]
    key = cfg["flow"][cfg["cases"][k]["node"]]["id"]
    state = states(db,cfg).get(key)
    if state:
        guard(db,key,report.get("ticket"))
        if state["documentChanged"]:
            raise storage.LayoutConflict("Specification changed. Review the document before verification")
        if state["trashed"] or k in state["pending"] or state["phases"].get(k) != "ready":
            raise storage.LayoutConflict("Case is not ready for verification")
    elif report.get("ticket") is not None:
        raise storage.LayoutConflict("Wrong project or page")


def activate(db, cfg, key, edition):
    import hashlib
    import json
    row = db.execute("SELECT revision FROM editions WHERE page_key=? AND edition=?", (key,edition)).fetchone()
    if not row:
        raise ValueError("Unknown edition")
    prior = fragment(storage.project(db,row[0]),key)
    i = next(i for i,n in enumerate(cfg["flow"]) if n["id"] == key)
    cfg["flow"][i] = prior["page"]
    cfg["cases"] = {k:c for k,c in cfg["cases"].items() if c["node"] != i}
    if cfg["cases"].keys() & prior["cases"].keys():
        raise ValueError("Case ID already in use")
    cfg["cases"].update({k:dict(c,node=i) for k,c in prior["cases"].items()})
    ids = {n["id"] for n in cfg["flow"]}
    if any(edge[0] not in ids for edge in prior["page"].get("next",[])) or any(
            not set(c["watch"]) <= set(cfg.get("repos",{})) for c in prior["cases"].values()):
        raise ValueError("Edition references missing dependencies")
    fingerprint = hashlib.sha256(json.dumps(cfg,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return storage.save_project(db,cfg,fingerprint)


def change(root, payload):
    key, action = payload["page"], payload["action"]
    with storage.connect(root,write=True) as db:
        number = guard(db,key,payload)
        cfg = storage.project(db)
        rev = storage.latest(db)
        state = states(db,cfg)[key]
        if state["trashed"] != (action == "restore"):
            raise storage.LayoutConflict("Wrong recycle bin state")
        if action == "fork":
            number = max(state["versions"]) + 1
            db.execute("INSERT INTO editions VALUES(?,?,?)",(key,number,rev))
            db.execute("UPDATE reviews SET edition=?,approved=NULL WHERE page_key=?", (number,key))
        elif action == "approve":
            edition = payload["edition"]
            if type(edition) is not int or edition not in state["versions"]:
                raise ValueError("Unknown edition")
            if edition != number:
                rev = activate(db,cfg,key,edition)
            db.execute("UPDATE reviews SET edition=?,approved=? WHERE page_key=?", (edition,rev,key))
        elif action in ("trash","restore"):
            db.execute("UPDATE reviews SET trashed=?,approved=NULL WHERE page_key=?", (action=="trash",key))
        elif action in ("building","ready"):
            if state["documentChanged"]:
                raise storage.LayoutConflict("Specification changed. Review the document before implementation")
            keys = payload["keys"]
            if not isinstance(keys,list) or not keys or not set(keys) <= (
                    fragment(cfg,key)["cases"].keys()-set(state["pending"])):
                raise ValueError("Approve these cases before implementation")
            db.executemany("INSERT INTO progress VALUES(?,?,?,?,?) ON CONFLICT(page_key,edition,case_key) "
                           "DO UPDATE SET phase=excluded.phase,revision=excluded.revision",
                           [(key,number,k,action,rev) for k in keys])
        else:
            raise ValueError("Unknown review action")
        log(db,key,action,rev)
        return ticket(db,key)["generation"]
