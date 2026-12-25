"""Render one local, self-contained product workspace. Python 3.9+."""
import argparse
import json
from pathlib import Path

from prototype import frame

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def render(data, task=None, *, prototype=None, prototype_report=None):
    for key in ["project", "title", "revision", "summary", "change", "label"]:
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f"Missing text: {key}")
    for key, width in dict(current=2, proposal=2, choices=4, docs=2,
                           designs=6, stages=3, checks=5).items():
        rows = data.get(key)
        if not isinstance(rows, list) or (key in ("current", "proposal", "stages") and not rows):
            raise ValueError(f"Invalid rows: {key}")
        for row in rows:
            if not isinstance(row, list) or len(row) < width or not all(isinstance(s, str) for s in row):
                raise ValueError(f"Invalid row: {key}")
    if any(row[1] not in ("done", "active", "todo", "blocked") for row in data["stages"]):
        raise ValueError("Invalid stage state")
    if any(row[3] not in ("pass", "fail", "todo", "demo") for row in data["checks"]):
        raise ValueError("Invalid check state")
    if not isinstance(data.get("sources"), list) or not all(isinstance(s, str) for s in data["sources"]):
        raise ValueError("Invalid sources")
    images = data.get("images", [])
    if not isinstance(images, list) or any(not isinstance(s, str) for s in images):
        raise ValueError("Invalid images")
    if task is not None and (not isinstance(task, dict) or not isinstance(task.get("history"), list)):
        raise ValueError("Expected a task with history")
    payload = json.dumps(dict(data, task=task), ensure_ascii=False, allow_nan=False)
    template = (ASSETS / "console.html").read_text(encoding="utf-8")
    # Place both inputs in separate slots so neither can insert a template marker.
    start, end = template.split("__PROTOTYPE__")
    body = end.replace("__PAYLOAD__", payload.replace("<", r"\u003c"))
    if prototype is None and prototype_report is not None:
        raise ValueError("--prototype-report requires --prototype")
    summary, preview = frame(prototype, prototype_report, images) if prototype is not None else ("", "")
    return start.replace("__PROTOTYPE_EVIDENCE__", summary) + preview + body


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--task", type=Path)
    parser.add_argument("--prototype", type=Path, help="Trusted, self-contained local HTML for offline preview")
    parser.add_argument("--prototype-report", type=Path, help="Local prototype harness result.json with screenshots")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html" or args.output.resolve() == (ASSETS / "console.html").resolve():
        parser.error("Choose an output .html file outside the template")
    try:
        if args.prototype and args.output.exists() and args.output.samefile(args.prototype):
            parser.error("Choose an output different from the prototype")
        html = render(load(args.project), load(args.task) if args.task else None, prototype=args.prototype,
                      prototype_report=args.prototype_report)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    args.output.write_text(html, encoding="utf-8")
