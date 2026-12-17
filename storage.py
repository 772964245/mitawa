"""SQLite is the only project store. Migrations are ordered and append-only."""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import sqlite3
import time

NAME = "mitawa.sqlite3"
APP_ID = 0x4D495441
MIGRATIONS = (
    (
        """CREATE TABLE migrations (
            version INTEGER PRIMARY KEY, digest TEXT NOT NULL, applied TEXT NOT NULL)""",
        """CREATE TABLE revisions (
            id INTEGER PRIMARY KEY, at TEXT NOT NULL, title TEXT NOT NULL,
            note TEXT NOT NULL, fingerprint TEXT NOT NULL)""",
        """CREATE TABLE pages (
            id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revisions,
            position INTEGER NOT NULL, page_key TEXT NOT NULL, name TEXT NOT NULL,
            UNIQUE(revision, page_key), UNIQUE(revision, position))""",
        """CREATE TABLE steps (
            id INTEGER PRIMARY KEY, page INTEGER NOT NULL REFERENCES pages,
            parent INTEGER REFERENCES steps, step_key TEXT NOT NULL, name TEXT NOT NULL,
            UNIQUE(page, step_key))""",
        """CREATE TABLE cases (
            id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revisions,
            case_key TEXT NOT NULL, page_index INTEGER NOT NULL, name TEXT NOT NULL,
            expectation TEXT NOT NULL, UNIQUE(revision, case_key),
            FOREIGN KEY (revision, page_index) REFERENCES pages(revision, position))""",
        """CREATE TABLE runs (
            id INTEGER PRIMARY KEY, revision INTEGER NOT NULL, case_key TEXT NOT NULL,
            run_key TEXT NOT NULL, at TEXT NOT NULL, status TEXT NOT NULL
            CHECK(status IN ('pass','fail','blocked')), headline TEXT NOT NULL,
            criteria TEXT NOT NULL, contract TEXT NOT NULL,
            FOREIGN KEY (revision, case_key) REFERENCES cases(revision, case_key),
            UNIQUE(case_key, run_key))""",
        """CREATE TABLE checks (
            id INTEGER PRIMARY KEY, run INTEGER NOT NULL REFERENCES runs,
            status TEXT NOT NULL, label TEXT NOT NULL, message TEXT NOT NULL)""",
        """CREATE TABLE versions (
            run INTEGER NOT NULL REFERENCES runs, repo TEXT NOT NULL, sha TEXT NOT NULL,
            PRIMARY KEY(run, repo))""",
        """CREATE TABLE photos (
            id INTEGER PRIMARY KEY, run INTEGER NOT NULL REFERENCES runs,
            label TEXT NOT NULL, src TEXT NOT NULL)""",
        """CREATE TABLE source_links (
            id INTEGER PRIMARY KEY, run INTEGER NOT NULL REFERENCES runs,
            repo TEXT NOT NULL, path TEXT NOT NULL, sha TEXT NOT NULL)""",
        """CREATE TABLE scans (
            id INTEGER PRIMARY KEY, at TEXT NOT NULL, fingerprint TEXT NOT NULL)""",
        """CREATE TABLE attributes (
            id INTEGER PRIMARY KEY, owner TEXT NOT NULL, owner_id INTEGER NOT NULL,
            parent INTEGER REFERENCES attributes, field TEXT NOT NULL, kind TEXT NOT NULL,
            value BLOB)""",
        "CREATE INDEX attributes_owner ON attributes(owner, owner_id, id)",
        "CREATE INDEX case_history ON runs(case_key, id)",
    ),
    (
        """CREATE TABLE observations (
            run INTEGER NOT NULL REFERENCES runs, step_key TEXT NOT NULL,
            status TEXT NOT NULL, evidence TEXT NOT NULL, PRIMARY KEY(run, step_key))""",
        """CREATE TABLE events (
            id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revisions,
            page_index INTEGER NOT NULL, at TEXT NOT NULL, title TEXT NOT NULL,
            before_text TEXT NOT NULL, after_text TEXT NOT NULL,
            FOREIGN KEY(revision, page_index) REFERENCES pages(revision, position))""",
    ),
    (
        """CREATE TABLE canvas_views (
            id INTEGER PRIMARY KEY, mode TEXT NOT NULL, page_key TEXT NOT NULL,
            parent_key TEXT NOT NULL, generation INTEGER NOT NULL,
            center_x REAL, center_y REAL, zoom REAL, modified TEXT NOT NULL,
            UNIQUE(mode, page_key, parent_key))""",
        """CREATE TABLE canvas_positions (
            view_id INTEGER NOT NULL REFERENCES canvas_views,
            node_key TEXT NOT NULL, x REAL NOT NULL, y REAL NOT NULL,
            PRIMARY KEY(view_id, node_key))""",
        """CREATE TABLE canvas_settings (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            workspace TEXT NOT NULL, active_view INTEGER REFERENCES canvas_views)""",
        "INSERT INTO canvas_settings VALUES(1, lower(hex(randomblob(16))), NULL)",
    ),
    (
        """CREATE TABLE projects (
            workspace TEXT PRIMARY KEY, directory TEXT UNIQUE NOT NULL, title TEXT NOT NULL)""",
        """CREATE TABLE reviews (
            page_key TEXT PRIMARY KEY, edition INTEGER NOT NULL, approved INTEGER REFERENCES revisions,
            trashed INTEGER NOT NULL DEFAULT 0, generation INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE editions (
            page_key TEXT NOT NULL REFERENCES reviews, edition INTEGER NOT NULL,
            revision INTEGER NOT NULL REFERENCES revisions, PRIMARY KEY(page_key,edition))""",
        """CREATE TABLE review_log (
            id INTEGER PRIMARY KEY, page_key TEXT NOT NULL REFERENCES reviews, edition INTEGER NOT NULL,
            revision INTEGER NOT NULL REFERENCES revisions, at TEXT NOT NULL, action TEXT NOT NULL)""",
        """CREATE TABLE progress (
            page_key TEXT NOT NULL, edition INTEGER NOT NULL, case_key TEXT NOT NULL,
            phase TEXT NOT NULL, revision INTEGER NOT NULL REFERENCES revisions,
            PRIMARY KEY(page_key,edition,case_key),
            FOREIGN KEY(page_key,edition) REFERENCES editions)""",
        """CREATE TABLE navigation (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1), generation INTEGER NOT NULL)""",
        "INSERT INTO navigation VALUES(1,0)",
    ),
)
SCHEMA = len(MIGRATIONS)


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(sql):
    return hashlib.sha256("\n".join(sql).encode("utf-8")).hexdigest()


def backup(db, path):
    dest = path.with_name(f"{NAME}.{time.time_ns()}.bak")
    dest.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(dest)) as out:
        db.backup(out)
        if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("SQLite backup integrity check failed")
    return dest


def schema_version(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    app = db.execute("PRAGMA application_id").fetchone()[0]
    if version > SCHEMA:
        raise ValueError(f"Newer SQLite schema {version}, supported through {SCHEMA}")
    if version == 0 and not app and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
        return 0
    if app != APP_ID or version < 1:
        raise ValueError("Unrecognized database, refusing to modify it")
    rows = db.execute("SELECT version,digest FROM migrations ORDER BY version").fetchall()
    if rows != [(i+1, digest(sql)) for i, sql in enumerate(MIGRATIONS[:version])]:
        raise ValueError("Migration checksum mismatch")
    return version


def migrate(db, path, target=SCHEMA):
    version = schema_version(db)
    if version == target:
        return
    if version > target or target > SCHEMA:
        raise ValueError("Invalid migration target")
    if version:
        backup(db, path)
    db.execute("BEGIN IMMEDIATE")
    try:
        version = schema_version(db)
        if version > target:
            raise ValueError("Concurrent upgrade")
        db.execute(f"PRAGMA application_id={APP_ID}")
        for i in range(version, target):
            for statement in MIGRATIONS[i]:
                db.execute(statement)
            db.execute("INSERT INTO migrations VALUES(?,?,?)",
                       (i+1, digest(MIGRATIONS[i]), timestamp()))
            db.execute(f"PRAGMA user_version={i+1}")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Migration would leave invalid references")
        db.commit()
    except Exception:
        db.rollback()
        raise


@contextmanager
def connect(root, write=False):
    root = Path(root)
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = root / NAME
    if path.is_symlink():
        raise ValueError("Refusing a database symlink")
    try:
        path.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        pass
    with closing(sqlite3.connect(path, timeout=10, isolation_level=None)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        migrate(db, path)
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        with db:
            yield db


def attributes(db, owner, ident, fields):
    """Preserve optional adapter fields as typed SQLite values, including nested evidence."""
    def put(parent, key, value):
        kind = type(value).__name__
        if kind not in ("dict", "list", "str", "int", "float", "bool", "NoneType"):
            raise ValueError(f"Unsupported field type: {kind}")
        nested = kind in ("dict", "list")
        if kind == "int" and not -(2**63) <= value < 2**63:
            kind, value = "bigint", str(value)
        row = db.execute("INSERT INTO attributes(owner,owner_id,parent,field,kind,value) "
                         "VALUES(?,?,?,?,?,?)", (owner, ident, parent, key, kind,
                                                 None if nested else value)).lastrowid
        if nested:
            for k, v in (value.items() if kind == "dict" else enumerate(value)):
                put(row, str(k), v)

    for k, v in fields.items():
        put(None, k, v)


def extra(db, owner, ident):
    tree = {None: {}}
    for row, parent, key, kind, value in db.execute(
            "SELECT id,parent,field,kind,value FROM attributes "
            "WHERE owner=? AND owner_id=? ORDER BY id", (owner, ident)):
        if kind in ("dict", "list"):
            value = tree[row] = {} if kind == "dict" else []
        elif kind == "bool":
            value = bool(value)
        elif kind == "bigint":
            value = int(value)
        container = tree[parent]
        if isinstance(container, list):
            container.append(value)
        else:
            container[key] = value
    return tree[None]


def insert(db, table, row, fields):
    # Table/column names come exclusively from internal call sites.
    cols = ",".join(row)
    marks = ",".join("?" for _ in row)
    ident = db.execute(f"INSERT INTO {table}({cols}) VALUES({marks})", tuple(row.values())).lastrowid
    attributes(db, table, ident, fields)
    return ident


def latest(db):
    return db.execute("SELECT max(id) FROM revisions").fetchone()[0]


def save_project(db, cfg, fingerprint):
    prior = db.execute("SELECT id,fingerprint FROM revisions ORDER BY id DESC LIMIT 1").fetchone()
    if prior and prior[1] == fingerprint:
        return prior[0]
    cfg = dict(cfg)
    pages, cases, events = cfg.pop("flow"), cfg.pop("cases"), cfg.pop("events", [])
    rev = insert(db, "revisions", dict(title=cfg.pop("title"), note=cfg.pop("note",""),
                                     at=timestamp(), fingerprint=fingerprint), cfg)

    def save_steps(page, parent, steps):
        for step in steps:
            s = dict(step)
            children = s.pop("children", [])
            key = insert(db, "steps", dict(page=page, parent=parent, step_key=s.pop("id"),
                                           name=s.pop("name")), s)
            save_steps(page, key, children)

    for i, node in enumerate(pages):
        n = dict(node)
        logic = n.pop("logic", [])
        page = insert(db, "pages", dict(revision=rev, position=i, page_key=n.pop("id"),
                                        name=n.pop("name")), n)
        save_steps(page, None, logic)
    for k, case in cases.items():
        c = dict(case)
        insert(db, "cases", dict(revision=rev, case_key=k, page_index=c.pop("node"),
                                 name=c.pop("name"), expectation=c.pop("expect")), c)
    for event in events:
        e = dict(event)
        insert(db, "events", dict(revision=rev, page_index=e.pop("node"), at=e.pop("at"),
                                  title=e.pop("title"), before_text=e.pop("before"),
                                  after_text=e.pop("after")), e)
    return rev


def project(db, revision=None):
    rev = latest(db) if revision is None else revision
    if not rev:
        return None
    title, note = db.execute("SELECT title,note FROM revisions WHERE id=?", (rev,)).fetchone()
    cfg = dict(extra(db, "revisions", rev), title=title, note=note, flow=[], cases={}, events=[])
    for pid, key, name in db.execute("SELECT id,page_key,name FROM pages WHERE revision=? "
                                     "ORDER BY position", (rev,)):
        page = dict(extra(db, "pages", pid), id=key, name=name, logic=[])
        parents = {None: page["logic"]}
        for sid, parent, step, label in db.execute(
                "SELECT id,parent,step_key,name FROM steps WHERE page=? ORDER BY id", (pid,)):
            item = dict(extra(db, "steps", sid), id=step, name=label, children=[])
            parents[parent].append(item)
            parents[sid] = item["children"]
        cfg["flow"].append(page)
    for cid, k, node, name, expect in db.execute(
            "SELECT id,case_key,page_index,name,expectation FROM cases WHERE revision=? ORDER BY id", (rev,)):
        cfg["cases"][k] = dict(extra(db, "cases", cid), name=name, node=node, expect=expect)
    for eid, node, at, title, before, after in db.execute(
            "SELECT id,page_index,at,title,before_text,after_text FROM events WHERE revision=? ORDER BY id", (rev,)):
        cfg["events"].append(dict(extra(db, "events", eid), node=node, at=at,
                                  title=title, before=before, after=after))
    return cfg


def append_run(db, rev, report):
    if latest(db) != rev:
        raise ValueError("Project changed while recording")
    r = dict(report)
    checks, versions, photos = r.pop("checks"), r.pop("versions"), r.pop("photos")
    links, observations = r.pop("links"), r.pop("observations", {})
    rid = insert(db, "runs", dict(revision=rev, case_key=r.pop("case"), run_key=r.pop("run"),
                 at=r.pop("at"), status=r.pop("status"), headline=r.pop("headline"),
                 criteria=r.pop("criteria"), contract=r.pop("contract")), r)
    db.executemany("INSERT INTO checks(run,status,label,message) VALUES(?,?,?,?)",
                   [(rid, *check) for check in checks])
    db.executemany("INSERT INTO versions VALUES(?,?,?)", [(rid,k,v) for k,v in versions.items()])
    db.executemany("INSERT INTO observations VALUES(?,?,?,?)",
                   [(rid,k,*v) for k,v in observations.items()])
    for photo in photos:
        p = dict(photo)
        insert(db, "photos", dict(run=rid, label=p.pop("label"), src=p.pop("src")), p)
    for link in links:
        l = dict(link)
        insert(db, "source_links", dict(run=rid, repo=l.pop("repo"), path=l.pop("path"),
                                        sha=l.pop("sha")), l)


def runs(db):
    results = []
    for rid, key, run, at, status, headline, criteria, contract, rev in db.execute(
            "SELECT id,case_key,run_key,at,status,headline,criteria,contract,revision FROM runs ORDER BY id DESC"):
        r = dict(extra(db, "runs", rid), case=key, run=run, at=at, status=status,
                 headline=headline, criteria=criteria, contract=contract, revision=rev)
        r["checks"] = [list(row) for row in db.execute(
            "SELECT status,label,message FROM checks WHERE run=? ORDER BY id", (rid,))]
        r["versions"] = dict(db.execute("SELECT repo,sha FROM versions WHERE run=?", (rid,)))
        r["observations"] = {k:[s,e] for k,s,e in db.execute(
            "SELECT step_key,status,evidence FROM observations WHERE run=?", (rid,))}
        r["photos"] = [dict(extra(db, "photos", i), label=l, src=s) for i,l,s in db.execute(
            "SELECT id,label,src FROM photos WHERE run=? ORDER BY id", (rid,))]
        r["links"] = [dict(extra(db, "source_links", i),repo=k,path=p,sha=s) for i,k,p,s in db.execute(
            "SELECT id,repo,path,sha FROM source_links WHERE run=? ORDER BY id", (rid,))]
        results.append(r)
    return results


def remember_scan(root, revision, fingerprint, changes):
    with connect(root, write=True) as db:
        if latest(db) != revision:
            raise ValueError("Project changed during scan")
        row = db.execute("SELECT fingerprint FROM scans ORDER BY id DESC LIMIT 1").fetchone()
        if not row or row[0] != fingerprint:
            insert(db, "scans", dict(at=timestamp(), fingerprint=fingerprint), changes)


class LayoutConflict(ValueError):
    """The browser edited a different workspace or an outdated layout."""


def layouts(db):
    workspace, active = db.execute("SELECT workspace,active_view FROM canvas_settings").fetchone()
    result = dict(workspace=workspace, active=None, views=[])
    for vid, mode, page, parent, gen, x, y, z in db.execute(
            "SELECT id,mode,page_key,parent_key,generation,center_x,center_y,zoom "
            "FROM canvas_views ORDER BY id"):
        scope = [mode, page, parent]
        if vid == active:
            result["active"] = scope
        positions = [list(row) for row in db.execute(
            "SELECT node_key,x,y FROM canvas_positions WHERE view_id=? ORDER BY node_key", (vid,))]
        result["views"].append(dict(scope=scope, generation=gen, positions=positions,
                                    camera=None if z is None else [x, y, z]))
    return result


def view_nodes(db, mode, page, parent):
    rev = latest(db)
    if mode in ("product", "system", "h5", "web") and not page and not parent:
        rows = db.execute("SELECT page_key FROM pages WHERE revision=?", (rev,))
    elif mode == "logic" and page:
        rows = db.execute(
            """SELECT s.step_key FROM steps s JOIN pages p ON p.id=s.page
               LEFT JOIN steps t ON t.id=s.parent
               WHERE p.revision=? AND p.page_key=? AND coalesce(t.step_key,'')=?""",
            (rev, page, parent))
    else:
        raise ValueError("Invalid layout scope")
    ids = {row[0] for row in rows}
    if not ids:
        raise LayoutConflict("Missing canvas")
    return ids


def save_layout(root, payload):
    """Update a single view without updating agent-owned revisions or evidence."""
    def number(n):
        return type(n) in (float, int) and abs(n) <= 10_000_000 and math.isfinite(n)

    if not isinstance(payload, dict):
        raise ValueError("Invalid layout")
    scope = payload.get("scope")
    gen = payload.get("generation")
    positions = payload.get("positions")
    camera = payload.get("camera")
    reset = payload.get("reset", False)
    if (not isinstance(scope, list) or len(scope) != 3 or not all(isinstance(s, str) for s in scope)
            or type(gen) is not int or gen < 0 or type(reset) is not bool
            or not isinstance(positions, list)):
        raise ValueError("Invalid layout fields")
    if reset:
        if positions or camera is not None:
            raise ValueError("Reset cannot set coordinates")
    elif (not isinstance(camera, list) or len(camera) != 3 or not all(map(number, camera))
          or not 0.025 <= camera[2] <= 4):
        raise ValueError("Invalid camera")
    with connect(root, write=True) as db:
        if payload.get("workspace") != db.execute("SELECT workspace FROM canvas_settings").fetchone()[0]:
            raise LayoutConflict("Workspace changed")
        ids = view_nodes(db, *scope)
        for pos in positions:
            if (not isinstance(pos, list) or len(pos) != 3 or not isinstance(pos[0], str)
                    or not all(map(number, pos[1:]))):
                raise ValueError("Invalid position")
            if pos[0] not in ids:
                raise LayoutConflict("Missing or repeated node")
            ids.remove(pos[0])

        row = db.execute("SELECT id,generation FROM canvas_views "
                         "WHERE mode=? AND page_key=? AND parent_key=?", scope).fetchone()
        if (row[1] if row else 0) != gen:
            raise LayoutConflict("Layout has changed in another tab")
        coords = camera or (None, None, None)
        if row:
            vid = row[0]
            db.execute("UPDATE canvas_views SET generation=?,center_x=?,center_y=?,zoom=?,modified=? "
                       "WHERE id=?", (gen+1, *coords, timestamp(), vid))
        else:
            vid = db.execute("INSERT INTO canvas_views(mode,page_key,parent_key,generation,"
                             "center_x,center_y,zoom,modified) VALUES(?,?,?,?,?,?,?,?)",
                             (*scope, gen+1, *coords, timestamp())).lastrowid
        if reset:
            db.execute("DELETE FROM canvas_positions WHERE view_id=?", (vid,))
        else:
            db.executemany("INSERT INTO canvas_positions VALUES(?,?,?,?) "
                           "ON CONFLICT(view_id,node_key) DO UPDATE SET x=excluded.x,y=excluded.y",
                           [(vid, *pos) for pos in positions])
        db.execute("UPDATE canvas_settings SET active_view=? WHERE singleton=1", (vid,))
        return gen+1
