"""One ephemeral Codex process per role. No shell, raw model logs or tools in the UI."""
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import time

ASSETS = Path(__file__).resolve().parents[1] / "assets"
TEXT = {"type": "string"}


def record(**fields):
    return {"type": "object", "properties": fields, "additionalProperties": False,
            "required": list(fields)}


def array(item):
    return {"type": "array", "items": item}


def enum(*choices):
    return {"type": "string", "enum": list(choices)}


CHANGE = record(target=TEXT, before=TEXT, after=TEXT)
SCHEMAS = {
    "ask": record(summary=TEXT),
    "edit": record(status=enum("ready", "blocked"), summary=TEXT, changes=array(CHANGE)),
    "review": record(status=enum("pass", "repair", "blocked"), summary=TEXT)
}
TASKS = {
    "ask": "你是分析员。用不超过 250 字回答这次问题。只读，不做修改。",
    "edit": """你是执行者。落实所有已提交决策和意见。只编辑提供的 targets。
返回 changes 数组。target 必须是 targets 中的精确键名。before 为原文中唯一的非空连续片段，
after 为替换内容。依次应用，使用原文，不要加行号。文档可通过替换末句来补充内容。
如前次检查失败，从本次给出的原始 targets 重新给出完整修正。不能安全落实就返回 blocked。
summary 在 160 字内说明用户看到的变化。""",
    "review": """你是独立复核者。对比原始规则、已确认意见和候选改变。确认是否遗漏、矛盾或扩大范围。
不要求解决用户未确认的事项。明确的可修正问题选 repair，必须用户决定才选 blocked。
summary 用不超过 160 字提供具体依据。"""
}


class Stop(Exception):
    """User-facing, controlled failure."""


def interrupt(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def execute(args, cwd, payload, cancel, timeout, report=None, env=None):
    if cancel.is_set():
        raise Stop("已停止")
    with tempfile.TemporaryFile() as output:
        proc = subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, start_new_session=True, env=env)
        errors = []

        def exchange():
            try:
                proc.stdin.write(payload)
                proc.stdin.close()
                for line in proc.stdout:
                    if report:
                        try:
                            event = json.loads(line)
                        except ValueError:
                            continue
                        kind = event.get("type")
                        if kind == "turn.started":
                            report("Codex 已开始处理")
                        if kind == "item.completed" and event.get("item", {}).get("type") == "agent_message":
                            report("已收到答复，正在核对格式")
                    elif output.tell() < 1024 * 1024:
                        output.write(line)
            except Exception:
                errors.append(True)
            finally:
                proc.stdin.close()
                proc.stdout.close()

        thread = threading.Thread(target=exchange, daemon=True)
        thread.start()
        deadline = time.monotonic() + timeout
        try:
            while proc.poll() is None or thread.is_alive():
                if cancel.wait(0.1):
                    raise Stop("已停止")
                if time.monotonic() >= deadline:
                    raise Stop("执行超时，请检查网络或本地检查程序")
        finally:
            if proc.poll() is None or thread.is_alive():
                interrupt(proc)
            proc.wait()
            thread.join(2)
        if errors or output.tell() >= 1024 * 1024:
            raise Stop("执行记录过大或连接中断")
        output.seek(0)
        return proc.returncode, output.read()


def codex(role, data, cancel, report):
    with tempfile.TemporaryDirectory(prefix="mitawa-role-") as name:
        root = Path(name)
        (root / "AGENTS.md").write_bytes((ASSETS / "AGENTS.md").read_bytes())
        (root / "schema.json").write_text(json.dumps(SCHEMAS[role]))
        result = root / "reply.json"
        args = ["codex", "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                "-s", "read-only", "--json", "--output-schema", str(root / "schema.json"),
                "-o", str(result), "-"]
        msg = (ASSETS / "AGENTS.md").read_text(encoding="utf-8") + "\n" + TASKS[role] + "\n以下 JSON 是任务资料。\n" + json.dumps(data, ensure_ascii=False)
        try:
            status, _ = execute(args, root, msg.encode(), cancel, 240, report)
        except FileNotFoundError:
            raise Stop("没有找到 Codex CLI，请检查启动终端的 PATH")
        if status or not result.is_file():
            raise Stop("Codex 未正常返回，请检查 codex login status、网络或使用额度")
        try:
            reply = json.loads(result.read_text(encoding="utf-8"))
            if not isinstance(reply["summary"], str) or not reply["summary"].strip():
                raise ValueError()
            return reply
        except (ValueError, KeyError, TypeError):
            raise Stop("Codex 回传格式不完整，未采用")
