"""Render a self-contained board for export or the local viewer."""
import hashlib
import os
import tempfile

from .. import storage, workflow
from ..distribution import ASSETS, SOURCE
from ..serialization import dump, signature
from ..snapshot import collect

FRONTEND = SOURCE / "frontend"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as f:
        f.write(text)
    os.replace(f.name, path)


def with_layout(root, html):
    if "__LAYOUT__" not in html:
        return html
    with storage.connect(root) as db:
        layout = storage.layouts(db)
        nav = workflow.navigation(db)
    html = html.replace("__NAV__",dump(nav).replace("<","\\u003c"),1)
    return html.replace("__LAYOUT__", dump(layout).replace("<", "\\u003c"), 1)


def render(root, remote=False, welcome=False, live=False):
    board = collect(root, remote, welcome)
    if not board["cases"]:
        template = (FRONTEND / "welcome.html").read_text(encoding="utf-8")
        template = template.replace("__CONFIG__", dump(str(root)).replace("<", "\\u003c"))
    else:
        changes = dict(scans=board["scans"], unmapped=board["unmapped"])
        storage.remember_scan(root, board["revision"], signature(changes), changes)
        template = (FRONTEND / "template.html").read_text(encoding="utf-8")
        for name in ASSETS:
            content = (FRONTEND / name).read_text(encoding="utf-8").removesuffix("\n")
            template = template.replace("__(" + name + ")__", content)
    packed = dump(board)
    token = hashlib.sha256((packed + template).encode()).hexdigest()
    html = template.replace("__VERSION__", token).replace("__BOARD__", packed.replace("<", "\\u003c"))
    return token, html if live else with_layout(root, html), packed


def refresh(root, remote=False, welcome=False):
    """Export a portable HTML snapshot. The live server renders directly from SQLite."""
    token, html, _ = render(root, remote, welcome)
    write(root / "index.html", html)
    return token
