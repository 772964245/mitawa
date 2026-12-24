"""One ephemeral Codex process per role. No shell, raw model logs or tools in the UI."""
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import time

from roles import Stop, instructions, schema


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
                        if (kind in ("item.started", "item.completed")
                                and event.get("item", {}).get("type") not in
                                ("agent_message", "reasoning", "error", "todo_list")):
                            errors.append(True)
                            interrupt(proc)
                            return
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
            raise Stop("检测到意外工具调用、过大的执行记录或连接中断")
        output.seek(0)
        return proc.returncode, output.read()


def codex(role, data, cancel, report):
    with tempfile.TemporaryDirectory(prefix="mitawa-role-") as name:
        root = Path(name)
        rules = instructions(role)
        (root / "AGENTS.md").write_text(rules, encoding="utf-8")
        (root / "schema.json").write_text(json.dumps(schema(role, data)))
        result = root / "reply.json"
        args = ["codex", "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                "--disable", "shell_tool", "--disable", "multi_agent", "-c", 'web_search="disabled"',
                "-s", "read-only", "--json", "--output-schema", str(root / "schema.json"),
                "-o", str(result), "-"]
        msg = rules + "\n以下 JSON 是任务资料。\n" + json.dumps(data, ensure_ascii=False)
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
