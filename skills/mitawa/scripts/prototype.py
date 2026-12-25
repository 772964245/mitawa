"""Package an explicitly selected, trusted offline prototype for the design tab."""
import base64
import hashlib
import html
import json
from html.parser import HTMLParser
import re


class OfflineHTML(HTMLParser):
    """Catch common packaging mistakes. Browser sandbox and CSP enforce isolation."""

    def __init__(self):
        super().__init__()
        self.in_style = False
        self.content = False

    def handle_starttag(self, tag, attrs):
        if tag in {"base", "frame", "iframe", "embed", "object", "link"}:
            raise ValueError(f"Prototype cannot use <{tag}>")
        for key, raw in attrs:
            value = (raw or "").strip().lower()
            if key == "style":
                self.check_css(value)
            if key == "http-equiv" and value == "refresh":
                raise ValueError("Prototype cannot redirect")
            if key in {"href", "xlink:href"} and value.startswith("#"):
                continue
            if tag in {"image", "img"} and key in {"href", "xlink:href", "src"} and value.startswith("data:image/"):
                continue
            if key in {"src", "srcset", "href", "xlink:href", "action", "formaction", "ping", "poster", "target"}:
                raise ValueError(f"Prototype requires inline assets and no navigation ({tag} {key})")
        if tag == "style":
            self.in_style = True
        if tag in {"body", "main", "section", "div", "button"}:
            self.content = True

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            self.check_css(data)

    @staticmethod
    def check_css(css):
        if re.search(r"""@import\b|url\((?!\s*['"]?(?:data:image/|#))""", css, re.I):
            raise ValueError("Prototype cannot load remote or relative styles and images")


def reference_matches(images, digest):
    for image in images:
        if not image.lower().startswith("data:image/png;base64,"):
            continue
        try:
            data = base64.b64decode(image.split(",", 1)[1], validate=True)
        except ValueError:
            continue
        if data.startswith(b"\x89PNG\r\n\x1a\n") and hashlib.sha256(data).hexdigest() == digest:
            return True
    return False


def valid_layout(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        return False
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("selector"), str) or not row["selector"].strip():
            return False
        tolerance = row.get("tolerance")
        if type(tolerance) is not int or not 0 <= tolerance <= 96:
            return False
        for rect in (row.get("box"), row.get("actual")):
            if (not isinstance(rect, list) or len(rect) != 4
                    or not all(type(v) in (float, int) and -32768 <= v <= 32768 for v in rect)
                    or min(rect[2:]) <= 0):
                return False
        if any(abs(a - b) > tolerance for a, b in zip(row["box"], row["actual"])):
            return False
    return True


def verify_report(path, source, images):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1 << 20:
        raise ValueError("Invalid prototype report file")
    report = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(report, dict) or report.get("automated") != "pass"
            or report.get("visualReview") != "pending" or not valid_layout(report.get("boxes"))
            or report.get("htmlSha256") != hashlib.sha256(source).hexdigest()
            or not isinstance(report.get("contractSha256"), str)
            or not re.fullmatch("[a-f0-9]{64}", report["contractSha256"])
            or not reference_matches(images, report.get("referenceSha256"))):
        raise ValueError("Prototype report failed or does not match HTML and reference")
    captures = report.get("captures")
    if not isinstance(captures, list) or not 6 <= len(captures) <= 6 * 33:
        raise ValueError("Incomplete prototype evidence")
    sizes, files = {}, set()
    for item in captures:
        if not isinstance(item, dict):
            raise ValueError("Invalid capture record")
        name, branch = item.get("file"), item.get("branch")
        size = (item.get("width"), item.get("height"))
        match = re.fullmatch(r"view-([1-6])-(?:start|branch-([1-9][0-9]?))\.png", name) if isinstance(name, str) else None
        if (not match or name in files or type(branch) is not int or branch > 32
                or branch != int(match[2] or 0) or not all(type(n) is int and 320 <= n <= 4096 for n in size)
                or sizes.setdefault(int(match[1]), size) != size):
            raise ValueError("Invalid prototype screenshot or viewport")
        files.add(name)
        image = path.parent / name
        if (image.is_symlink() or not image.is_file() or image.stat().st_size > 64 << 20
                or hashlib.sha256(image.read_bytes()).hexdigest() != item.get("sha256")):
            raise ValueError("Missing or modified prototype screenshot")
    views = len(sizes)
    paths = len(files) // views - 1
    widths = {w for w, _ in sizes.values()}
    steps = ["start"] + [f"branch-{i}" for i in range(1, paths + 1)]
    required = {f"view-{v}-{step}.png" for v in range(1, views + 1) for step in steps}
    if (views < 2 or paths < 2 or files != required or sizes[1][0] < 960 or min(widths) > 480
            or files != {p.name for p in path.parent.glob("view-*.png")}):
        raise ValueError("Incomplete prototype width or branch coverage")
    return f"{len(widths)} 种宽度 · {paths} 条路径实测 · 视觉待确认"


def frame(path, report, images):
    if path.suffix.lower() not in {".htm", ".html"} or not path.is_file() or path.is_symlink():
        raise ValueError("Choose a trusted, local HTML file")
    raw = path.read_bytes()
    source = raw.decode("utf-8-sig")
    parser = OfflineHTML()
    parser.feed(source)
    parser.close()
    if not parser.content:
        raise ValueError("Empty prototype")
    summary = verify_report(report, raw, images) if report is not None else "未附实测"
    return summary, ('<iframe id="prototypeFrame" title="离线交互稿" sandbox="allow-scripts" '
            'referrerpolicy="no-referrer" srcdoc="' + html.escape(source) + '"></iframe>')
