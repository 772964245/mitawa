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
ROLES = {
    "lead": ("主控", "按需求选人和划分范围"),
    "investigate": ("业务调查", "定位原始依据并回答问题"),
    "product": ("产品设计", "梳理规则与提议流程"),
    "architecture": ("技术设计", "确定接口、兼容与风险"),
    "ux": ("UI/UX 设计", "调整交互与页面设计"),
    "plan": ("验收设计", "逐条设计反例"),
    "backend": ("后端开发", "服务逻辑与接口实现"),
    "web": ("Web 开发", "桌面端交互与状态"),
    "h5": ("H5 开发", "移动网页与触摸交互"),
    "ios": ("iOS 开发", "原生界面与生命周期"),
    "integration": ("集成", "检查各端差异和契约"),
    "testing": ("测试", "核对实际结果与未测范围"),
    "review": ("独立复核", "对照原始需求审查版本"),
    "knowledge": ("项目知识", "维护决策、文档和依据"),
    "patrol": ("变更巡检", "识别其他提交的影响"),
}
DEVELOPERS = ("backend", "web", "h5", "ios")
WRITERS = ("product", "ux", *DEVELOPERS, "knowledge")
DECISION = enum("pass", "repair", "blocked")
SCHEMAS = {
    "lead": record(status=READY, summary=TEXT, architecture=enum("yes", "no"),
                   scene=enum("simple", "design", "plan", "bug", "prototype"),
                   assignments=array(record(role=enum(*WRITERS), goal=TEXT, targets=array(TEXT)))),
    "investigate": record(status=READY, summary=TEXT, evidence=array(record(ref=TEXT, quote=TEXT))),
    "architecture": record(status=READY, summary=TEXT, contract=TEXT, risks=TEXT),
    "plan": record(status=READY, summary=TEXT, boundary=TEXT,
                   cases=array(record(id=TEXT, scenario=TEXT, expected=TEXT))),
    **{r: record(status=READY, summary=TEXT, changes=array(record(target=TEXT, before=TEXT, after=TEXT)))
       for r in WRITERS},
    "integration": record(status=DECISION, candidate=TEXT, contributors=array(TEXT), summary=TEXT),
    "testing": record(status=DECISION, candidate=TEXT, ids=array(TEXT), summary=TEXT),
    "review": record(status=DECISION, candidate=TEXT, summary=TEXT),
    "patrol": record(status=READY, summary=TEXT, affected=array(TEXT)),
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
    if role == "investigate" and task.get("mode") == "ask":
        return record(ticket=enum(task["ticket"]), summary=TEXT)
    if role in ("review", "integration", "testing"):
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
    if role == "lead" and reply.get("scene") == "prototype":
        raise Stop("原型需要由主会话对照真实页面制作并实测。当前角色只可交付设计文案，不能代替原型验收。")
    if reply.get("status") == "blocked":
        raise Stop(reply["summary"])
    if role == "architecture" and (not reply["contract"].strip() or not reply["risks"].strip()):
        raise Stop("技术方案缺少契约或风险")
    if role == "patrol":
        ids = reply["affected"]
        if len(set(ids)) != len(ids) or set(ids) - {c["id"] for c in task["commits"]}:
            raise Stop("巡检引用了未知或重复提交")
    if role == "integration" and sorted(reply["contributors"]) != sorted(task["contributors"]):
        raise Stop("集成遗漏或重复了交付方")
    if role == "testing" and sorted(reply["ids"]) != sorted(r["id"] for r in task["results"]):
        raise Stop("测试回执与实际用例不符")
    if role in WRITERS and (not reply["changes"] or
                           {r["target"] for r in reply["changes"]} != set(task["targets"])):
        raise Stop("改动越过角色分工或遗漏了已分配目标")
    if role == "investigate" and task.get("mode") != "ask":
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
