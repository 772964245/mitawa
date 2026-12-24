"""One-shot, local handoffs between the active Codex session and Mitawa."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

SCENES = {
    "simple": (),
    "design": ("brainstorming", "writing-plans"),
    "plan": ("writing-plans",),
    "bug": ("systematic-debugging",),
}
FIELDS = {
    "brainstorming": ("spec", "decision"),
    "writing-plans": ("plan", "checks"),
    "systematic-debugging": ("reproduction", "cause"),
    "test-driven-development": ("case", "expected"),
}


def validate(reply, ticket, skill):
    if (not isinstance(reply, dict) or set(reply) != {"ticket", "evidence"}
            or reply["ticket"] != ticket or not re.fullmatch("[a-f0-9]{32}", ticket)):
        raise ValueError("交接编号或格式不匹配")
    data = reply["evidence"]
    if (not isinstance(data, dict) or set(data) != set(FIELDS[skill])
            or any(not isinstance(s, str) or not s.strip() or len(s) > 600 for s in data.values())):
        raise ValueError("缺少主会话依据或字段不符合要求")
    return data


def current(folder):
    state = json.loads((folder / "ledger.json").read_text(encoding="utf-8"))
    job = state["jobs"][-1] if state["jobs"] else {}
    result = dict(status=state["status"], running=state["running"], job=job.get("id"), base=state["base"])
    if state["running"] and state["status"] == "session":
        step = job["sessions"][-1]
        if (folder / ("reply-" + step["ticket"] + ".json")).exists():
            return dict(result, status="returning")
        return dict(result, **step, fields=FIELDS[step["skill"]], notes=job["notes"],
                    choices=state["project"]["choices"], answers=job["answers"],
                    flow=job["flow"], previous=job["sessions"][:-1],
                    failed_changes=job.get("failed_changes", []),
                    checks=[row[:3] for row in state["project"]["checks"]])
    if not state["running"]:
        result["event"] = state["events"][-1] if state["events"] else None
        result["green"] = job.get("green")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--wait", type=int, default=0, choices=range(61), metavar="SECONDS")
    parser.add_argument("--reply", action="store_true", help="Read one ticket and evidence from stdin")
    args = parser.parse_args()
    try:
        until = time.monotonic() + args.wait
        req = current(args.state)
        while (not args.reply and (req["running"] or req["status"] == "idle")
               and "ticket" not in req and time.monotonic() < until):
            time.sleep(.25)
            req = current(args.state)
        if not args.reply:
            print(json.dumps(req, ensure_ascii=False))
            return
        if "ticket" not in req:
            raise ValueError("没有等待主会话的任务")
        raw = sys.stdin.buffer.read(16385)
        if len(raw) > 16384:
            raise ValueError("回执过长")
        reply = json.loads(raw)
        validate(reply, req["ticket"], req["skill"])
        dest = args.state / ("reply-" + req["ticket"] + ".json")
        with tempfile.NamedTemporaryFile(dir=args.state, mode="w", encoding="utf-8") as out:
            json.dump(reply, out, ensure_ascii=False)
            out.flush()
            os.link(out.name, dest)
    except (ValueError, KeyError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
