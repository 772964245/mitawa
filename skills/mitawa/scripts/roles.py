"""The controller, never model text, chooses a role and validates its handoff."""
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
TEXT = {"type": "string"}


class Stop(Exception):
    """User-facing, controlled failure."""


def record(**fields):
    return {"type": "object", "properties": fields, "additionalProperties": False,
            "required": list(fields)}


def array(item):
    return {"type": "array", "items": item}


def enum(*choices):
    return {"type": "string", "enum": list(choices)}


READY = enum("ready", "blocked")
SCHEMAS = {
    "ask": record(summary=TEXT),
    "investigate": record(status=READY, summary=TEXT, evidence=array(record(ref=TEXT, quote=TEXT))),
    "plan": record(status=READY, summary=TEXT, boundary=TEXT,
                   cases=array(record(id=TEXT, scenario=TEXT, expected=TEXT))),
    "edit": record(status=READY, summary=TEXT,
                   changes=array(record(target=TEXT, before=TEXT, after=TEXT))),
    "review": record(status=enum("pass", "repair", "blocked"), summary=TEXT, candidate=TEXT)
}


def instructions(role):
    if role not in SCHEMAS:
        raise Stop("未知角色")
    try:
        sections = [p.read_text(encoding="utf-8").strip() for p in
                    (ASSETS / "AGENTS.md", ASSETS / "roles" / role / "AGENTS.md")]
    except OSError:
        raise Stop("角色规则缺失，停止派发")
    if not all(sections):
        raise Stop("角色规则为空，停止派发")
    return "\n\n".join(sections)


def schema(role, task):
    fields = dict(SCHEMAS[role]["properties"], ticket=enum(task["ticket"]))
    if role == "review":
        fields["candidate"] = enum(task["candidate"])
    return record(**fields)


def matches(spec, value):
    if spec["type"] == "object":
        fields = spec["properties"]
        return (isinstance(value, dict) and value.keys() == fields.keys()
                and all(matches(s, value[k]) for k, s in fields.items()))
    if spec["type"] == "array":
        return isinstance(value, list) and all(matches(spec["items"], x) for x in value)
    return isinstance(value, str) and ("enum" not in spec or value in spec["enum"])


def validate(role, task, reply):
    if not matches(schema(role, task), reply) or not reply["summary"].strip():
        raise Stop("角色越权、返回不完整或任务版本不符")
    if reply.get("status") == "blocked":
        raise Stop(reply["summary"])
    if role == "investigate":
        evidence = reply["evidence"]
        if not 1 <= len(evidence) <= 5 or any(
                not r["quote"].strip() or r["quote"] not in task["references"].get(r["ref"], "")
                for r in evidence):
            raise Stop("调查缺少能在原始资料中定位的证据")
    if role == "plan":
        ids = [row[0] for row in task["project"]["checks"]]
        rows = reply["cases"]
        if (len(set(ids)) != len(ids) or sorted(ids) != sorted(r["id"] for r in rows)
                or not reply["boundary"].strip()
                or any(not r["scenario"].strip() or not r["expected"].strip() for r in rows)):
            raise Stop("验收反例缺失、重复或超出原判据")
    return {k: v for k, v in reply.items() if k != "ticket"}
