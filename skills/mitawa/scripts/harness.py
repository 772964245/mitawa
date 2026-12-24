"""Local task supervisor. Only this process writes candidate and acceptance records."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import uuid

from render import load, render
from roles import Stop, instructions, SCHEMAS, validate
from worker import codex, execute


def digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)


def editable(project, files):
    values = {k: project[k] for k in ("summary", "change")}
    for section in ("docs", "designs", "proposal"):
        for i, row in enumerate(project[section]):
            for j, text in enumerate(row):
                if text and (section != "designs" or j < 7):
                    values[f"{section}/{i}/{j}"] = text
    values.update({"file:" + k: v for k, v in files.items()})
    return values


def apply(project, files, changes):
    if not isinstance(changes, list) or not 1 <= len(changes) <= 100:
        raise Stop("没有可应用的改动，或一次改动过多")
    project, files = copy.deepcopy(project), files.copy()
    targets = editable(project, files)
    for change in changes:
        if not isinstance(change, dict) or set(change) != {"target", "before", "after"}:
            raise Stop("改动格式不完整")
        key, old, new = (change[k] for k in ("target", "before", "after"))
        if not all(isinstance(s, str) for s in [key, old, new]) or key not in targets:
            raise Stop("拒绝超出授权范围的改动")
        if not old or targets[key].count(old) != 1:
            raise Stop("无法唯一定位原文")
        value = targets[key].replace(old, new, 1)
        if not value.strip() or len(value) > 160000 or "\x00" in value:
            raise Stop("候选内容为空或超出大小限制")
        targets[key] = value
        if key.startswith("file:"):
            files[key[5:]] = value
        elif "/" in key:
            name, i, j = key.split("/")
            project[name][int(i)][int(j)] = value
        else:
            project[key] = value
    render(project)
    return project, files


def compare(original, candidate):
    old = editable(original["project"], {})
    new = editable(candidate["project"], {})
    rows = []
    for key, value in new.items():
        if old.get(key) == value:
            continue
        if "/" in key:
            section, index, col = key.split("/")
            label = {"designs": "画面", "docs": "文档", "proposal": "流程"}[section]
            label += " · " + original["project"][section][int(index)][0]
        else:
            label = {"change": "变化说明", "summary": "项目简介"}[key]
        rows.append(dict(label=label, before=old.get(key, ""), after=value))
    return dict(text=rows, files=[name for name, value in candidate["files"].items()
                                 if original["files"][name] != value])


def check_results(data, fingerprint, checks, code):
    expected = {row[0] for row in checks}
    if not expected or len(expected) != len(checks):
        raise Stop("必测用例清单为空或编号重复")
    try:
        report = json.loads(data)
        rows = report["results"]
        if report["candidate"] != fingerprint or not isinstance(rows, list):
            raise ValueError()
        if len(rows) != len(expected) or {r["id"] for r in rows} != expected:
            raise ValueError()
        for row in rows:
            if row["status"] not in ("pass", "fail") or not isinstance(row["actual"], str):
                raise ValueError()
            if not row["actual"].strip() or len(row["actual"]) > 600:
                raise ValueError()
        if code != 0:
            raise ValueError()
        return [{k: r[k] for k in ("id", "status", "actual")} for r in rows]
    except (ValueError, KeyError, TypeError):
        raise Stop("CI 异常，或证据缺失、跳过、重复、版本不符")


def validate_request(req, project):
    if not isinstance(req, dict) or req.get("action") not in ("ask", "edit", "accept", "cancel"):
        raise ValueError("未知操作")
    if not isinstance(req.get("team", False), bool):
        raise ValueError("协作模式无效")
    if req["action"] in ("cancel", "accept"):
        return
    answers, notes = req.get("answers", {}), req.get("notes", [])
    if not isinstance(answers, dict) or not isinstance(notes, list) or len(notes) > 40:
        raise ValueError("意见格式不正确，最多提交 40 条")
    for key, answer in answers.items():
        if key not in map(str, range(len(project["choices"]))) or answer not in project["choices"][int(key)][1:4:2]:
            raise ValueError("请重新核对选项")
    for n in notes:
        if not isinstance(n, dict) or set(n) != {"context", "text"} or any(
                not isinstance(x, str) or not x.strip() or len(x) > 4000 for x in n.values()):
            raise ValueError("请填写意见，每条最多 4000 字")
    if not notes and (not answers or req["action"] == "ask"):
        raise ValueError("请先选择方案或填写意见")


class Controller:
    def __init__(self, path, folder, *, files=None, check=None, agent=codex):
        self.path, self.folder, self.agent = path.resolve(), folder.resolve(), agent
        self.files = files or {}
        self.check = check
        if self.files and not check:
            raise ValueError("修改候选文件必须配置独立 CI")
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.store = self.folder / "ledger.json"
        initial = self.inputs()
        project, texts = initial["project"], initial["files"]
        render(project)
        self.rules = self.role_version()
        self.base = digest(initial)
        if self.store.exists():
            self.state = load(self.store)
            if self.state["base"] != self.base:
                raise ValueError("项目或检查基线已变化。请先核对，再用新的状态目录启动。")
            if self.state["running"]:
                self.state["running"] = False
                self.event("interrupted", "上次服务中断，未自动重发")
            if self.state["pending"] and not self.valid_snapshot():
                self.state.update(pending=None, eligible=None)
                self.event("blocked", "旧候选或角色规则已变化，请从已确认版本重新提交")
        else:
            self.state = dict(base=self.base, serial=0, events=[], jobs=[], running=False,
                              project=project, files=texts, pending=None, answers={}, status="idle")
            atomic(self.store, self.state)

    def inputs(self):
        return dict(project=load(self.path), path=str(self.path),
                    files={k: p.read_text(encoding="utf-8") for k, p in self.files.items()},
                    paths={k: str(p) for k, p in self.files.items()},
                    checker=[str(self.check), hashlib.sha256(self.check.read_bytes()).hexdigest()]
                    if self.check else None)

    @staticmethod
    def role_version():
        return digest({r: instructions(r) for r in SCHEMAS})

    def stale(self):
        try:
            return self.base != digest(self.inputs()) or self.rules != self.role_version()
        except (OSError, ValueError, Stop):
            return True

    def event(self, status, message, **info):
        with self.lock:
            st = self.state
            st["status"] = status
            st["serial"] += 1
            st["events"].append(dict(status=status, text=message, time=time.strftime("%H:%M:%S"),
                                     job=st["jobs"][-1]["id"] if st["jobs"] else "", **info))
            atomic(self.store, st)

    def can_accept(self):
        return self.valid_snapshot() and self.state["pending"]["id"] == self.state.get("eligible")

    def valid_snapshot(self):
        pending = self.state["pending"]
        if not pending:
            return False
        if pending.get("rules") != self.rules or pending.get("base") != self.base:
            return False
        # Older ledgers and partial handoffs have to be reviewed again.
        if pending.get("seal") != digest({k: v for k, v in pending.items() if k != "seal"}):
            return False
        return (pending["review"]["candidate"] == pending["id"]
                and pending["review"]["status"] == "pass"
                and (not pending["team"] or set(pending["handoff"]) == {"investigation", "plan"}))

    def view(self):
        with self.lock:
            st = self.state
            pending = st["pending"]
            can_accept = self.can_accept()
            return copy.deepcopy(dict(
                base=self.base, serial=st["serial"], status=st["status"], running=st["running"],
                stale=self.stale(), events=st["events"][-60:], answers=st["answers"],
                jobs=[dict({k: j[k] for k in ("id", "action", "notes", "answers", "repairs")},
                           team=j.get("team", False)) for j in st["jobs"][-12:]],
                changes=compare(st, pending) if can_accept else None,
                pending=pending["id"] if can_accept else None, scope=list(self.files), ci=bool(self.check),
                project=(pending or st)["project"]))

    def submit(self, req):
        with self.lock:
            st = self.state
            validate_request(req, st["project"])
            if req.get("base") != self.base or req.get("serial") != st["serial"]:
                raise ValueError("进度已变化，请刷新后核对再提交")
            action = req["action"]
            if action != "cancel" and st["pending"] and not self.valid_snapshot():
                raise ValueError("候选内容已变化，请重启后重新提交")
            if action == "cancel" and st["running"]:
                self.cancel.set()
                self.event("cancelling", "正在停止当前任务")
                return
            if st["running"] or action == "cancel":
                raise ValueError("当前任务状态不允许该操作")
            if self.stale():
                raise ValueError("基线已变更，请重新核对")
            if action == "accept":
                pending = st["pending"]
                if not self.can_accept() or pending["id"] != req.get("candidate"):
                    raise ValueError("验收版本无效")
                atomic(self.folder / "accepted.json", pending)
                st.update(project=pending["project"], files=pending["files"], pending=None, eligible=None)
                self.event("accepted", "人工已验收本地候选，原始文件未改动", candidate=pending["id"])
                return
            job = dict(id=uuid.uuid4().hex[:12], action=action, repairs=0,
                       team=action == "edit" and (bool(self.files) or req.get("team", False)),
                       notes=req.get("notes", []), answers=req.get("answers", {}))
            if action == "edit":
                st["answers"] = job["answers"]
                st["eligible"] = None
            st["jobs"].append(job)
            self.cancel.clear()
            st["running"] = True
            self.event("queued", "已接收分析问题" if action == "ask" else "已接收决策与意见")
            self.thread = threading.Thread(target=self.run, args=(job,), daemon=True)
            self.thread.start()

    def guard(self):
        if self.cancel.is_set():
            raise Stop("已停止")
        if self.stale():
            raise Stop("基线已变化，旧结果失效")

    def call(self, role, data):
        self.guard()
        label = {"ask": "分析员正在核对问题", "investigate": "调查员正在查找现有依据",
                 "plan": "验收设计员正在核对必测场景", "edit": "执行者正在生成修改",
                 "review": "新的 Codex 会话正在独立复核"}[role]
        self.event(role, label)
        task = dict(data, ticket=role + "-" + uuid.uuid4().hex[:16])
        reply = self.agent(role, copy.deepcopy(task), self.cancel, lambda text: self.event(role, text))
        self.guard()
        return validate(role, task, reply)

    def prepare(self, job, brief, targets):
        if not job["team"]:
            return {}
        project = brief["project"]
        refs = {k: v for k, v in targets.items() if not k.startswith("file:")}
        refs.update({f"current/{i}": " · ".join(row) for i, row in enumerate(project["current"])})
        refs.update({f"source/{i}": text for i, text in enumerate(project["sources"])})
        investigation = self.call("investigate", dict(brief, references=refs))
        self.event("investigate", investigation["summary"],
                   refs=[item["ref"] for item in investigation["evidence"]])
        plan = self.call("plan", dict(brief, investigation=investigation))
        self.event("plan", plan["summary"], cases=[r["id"] for r in plan["cases"]])
        return dict(investigation=investigation, plan=plan)

    def run(self, job):
        try:
            self.work(job)
        except Stop as exc:
            with self.lock:
                self.state["running"] = False
                self.event("cancelled" if self.cancel.is_set() else "blocked", str(exc))
        except Exception:
            with self.lock:
                self.state["running"] = False
                self.event("blocked", "执行异常，未采用新结果。请检查文件、检查器与运行环境。")

    def work(self, job):
        st = self.state
        source = st["pending"] or st
        project, files = source["project"], source["files"]
        brief = dict(project={k: v for k, v in project.items() if k not in ("images", "task")},
                     decisions=[dict(question=project["choices"][int(k)][0], answer=v)
                                for k, v in job["answers"].items()], feedback=job["notes"])
        if job["action"] == "ask":
            reply = self.call("ask", brief)
            with self.lock:
                self.guard()
                st["running"] = False
                self.event("answered", reply["summary"])
            return
        targets = editable(project, files)
        handoff = self.prepare(job, brief, targets)
        brief.update(handoff)
        issues = []
        for attempt in range(3):
            if attempt:
                with self.lock:
                    self.guard()
                    job["repairs"] = attempt
                    self.event("repair", f"返修 {attempt} / 2", issues=issues)
            response = self.call("edit", dict(brief, targets=targets, issues=issues))
            self.event("checking", "本地 CI 正在核对范围、原文和工作台结构")
            updated, texts = apply(project, files, response["changes"])
            if updated == project and texts == files:
                raise Stop("候选与原文相同，没有可验收变更")
            for row in updated["checks"]:
                row[3:5] = ["todo", "当前候选暂无业务测试证据"]
            candidate = dict(project=updated, files=texts, base=self.base,
                             answers=job["answers"], notes=job["notes"], task=job["id"],
                             rules=self.rules, team=job["team"], handoff=handoff, attempt=attempt)
            fingerprint = digest(candidate)
            self.event("checked", "范围、原文与结构检查通过", candidate=fingerprint)
            if self.check:
                self.guard()
                self.event("checking", "正在执行独立项目检查")
                payload = json.dumps(dict(candidate=fingerprint, project=updated, files=texts),
                                     ensure_ascii=False).encode()
                with tempfile.TemporaryDirectory(prefix="mitawa-ci-") as cwd:
                    code, out = execute([str(self.check)], cwd, payload, self.cancel, 120,
                                        env={"PATH": os.defpath, "LANG": "en_US.UTF-8"})
                self.guard()
                results = check_results(out, fingerprint, updated["checks"], code)
                issues = [r for r in results if r["status"] == "fail"]
                self.event("failed" if issues else "checked", "项目检查未通过" if issues else "项目检查通过",
                           results=results, candidate=fingerprint)
                if issues:
                    continue
                for row in updated["checks"]:
                    row[3:5] = ["pass", next(r["actual"] for r in results if r["id"] == row[0])]
            else:
                self.event("untested", "未接入业务 CI，仅验收文档与设计")
            review = self.call("review", dict(brief, candidate=fingerprint,
                                               changes=response["changes"], candidate_files=texts))
            if review["status"] == "repair":
                issues = [review["summary"]]
                self.event("failed", review["summary"])
                continue
            with self.lock:
                self.guard()
                self.event("reviewed", review["summary"])
                candidate["id"] = fingerprint
                candidate["review"] = review
                candidate["evidence"] = [ev for ev in st["events"]
                                         if ev.get("candidate") == fingerprint and ev["job"] == job["id"]]
                candidate["seal"] = digest(candidate)
                atomic(self.folder / ("candidate-" + fingerprint + ".json"), candidate)
                st.update(pending=candidate, eligible=fingerprint, running=False)
                self.event("ready", response["summary"], candidate=fingerprint)
            return
        raise Stop("已达到两轮自动返修上限，请查看失败原因后决定")
