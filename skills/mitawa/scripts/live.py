"""Launch a private loopback workspace. Only local startup arguments define scope."""
import argparse
import fcntl
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import webbrowser

from harness import Controller
from render import ASSETS, render


BOOT = """<!doctype html><meta charset="utf-8"><title>Mitawa</title>
<p id="message">正在连接本机工作台…</p>
<script>
(async()=>{
 const t=location.hash.slice(1)||sessionStorage.getItem('mitawaToken')||'';
 history.replaceState(null,'','/');
 try {
   const r=await fetch('/app',{headers:{Authorization:'Bearer '+t}});
   if(!r.ok)throw Error();
   sessionStorage.setItem('mitawaToken',t);
   const html=await r.text();
   document.open();document.write(html);document.close()
 }catch{document.getElementById('message').textContent='连接不可用，请从本机启动入口重新打开。'}
})();
</script>"""


def app(view):
    html = render(view["project"])
    js = (ASSETS / "live.js").read_text(encoding="utf-8")
    style = (ASSETS / "live.css").read_text(encoding="utf-8")
    return (html.replace("connect-src 'none'", "connect-src 'self'", 1)
            .replace("</style>", style + "</style>", 1)
            .replace('<main class="wrap" id="view">', '<section id="live"></section><main class="wrap" id="view">', 1)
            .replace("\ndraw();\n</script>", "\n" + js + "\n</script>", 1))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, code, data, mime="application/json"):
        raw = (data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)).encode()
        self.send_response(code)
        for k, v in [("Content-Type", mime + "; charset=utf-8"), ("Content-Length", str(len(raw))),
                     ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff"),
                     ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                      "style-src 'unsafe-inline'; img-src data:; connect-src 'self'; "
                      "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")]:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def valid(self):
        return (self.headers.get("Host") == self.server.host and
                hmac.compare_digest(self.headers.get("Authorization", "").encode(),
                                    ("Bearer " + self.server.token).encode()))

    def do_GET(self):
        if self.path == "/" and self.headers.get("Host") == self.server.host:
            return self.send(200, BOOT, "text/html")
        if not self.valid():
            return self.send(403, {})
        view = self.server.control.view()
        if self.path == "/app":
            return self.send(200, app(view), "text/html")
        if self.path == "/state":
            tag = f'"{view["base"]}-{view["serial"]}-{int(view["stale"])}-{int(view["moved"])}-{int(view["watch_changed"])}"'
            if self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                self.end_headers()
                return
            return self.send(200, dict(view, tag=tag))
        self.send(404, {})

    def do_POST(self):
        if (not self.valid() or self.path != "/command" or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get("Content-Type") != "application/json"):
            return self.send(403, {})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 65536:
                raise ValueError("提交内容为空或过长")
            body = json.loads(self.rfile.read(n).decode("utf-8"))
            self.server.control.submit(body)
        except (ValueError, RecursionError) as err:
            return self.send(409, {"error": str(err)[:160]})
        self.send(202, {"ok": True})


def server(control, port=0):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.control = control
    httpd.host = f"127.0.0.1:{httpd.server_port}"
    httpd.token = secrets.token_urlsafe(32)
    return httpd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--file", type=Path, action="append", default=[])
    parser.add_argument("--owner", action="append", default=[], metavar="ROLE:FILENAME")
    parser.add_argument("--watch", action="append", type=Path, default=[], metavar="LOCAL_REPO")
    parser.add_argument("--check", type=Path)
    parser.add_argument("--superpowers", action="store_true",
                        help="Wait for an active Codex session at selected handoffs")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    args.state.mkdir(parents=True, mode=0o700, exist_ok=True)
    lock = (args.state / "service.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        parser.error("本任务已有服务在运行，请打开同一目录里的入口文件")
    paths = {}
    check = args.check.resolve() if args.check else None
    if check and (not check.is_file() or not os.access(check, os.X_OK)):
        parser.error("检查器必须是本地可执行文件")
    for path in args.file:
        if (not path.is_file() or path.is_symlink() or path.name in paths or
                path.name.startswith(".") or path.name in ("AGENTS.md", "SKILL.md") or
                path.resolve() in (check, args.project.resolve()) or path.stat().st_size > 100000):
            parser.error("候选文件必须是文件名唯一、长度受限的普通项目文件")
        paths[path.name] = path.resolve()
    try:
        owners = {}
        for spec in args.owner:
            role, name = spec.split(":", 1)
            if name in owners:
                parser.error("同一文件不能分配给多个角色")
            owners[name] = role
        control = Controller(args.project, args.state, files=paths, check=check, owners=owners,
                             watch=[p.resolve() for p in args.watch], superpowers=args.superpowers)
    except ValueError as exc:
        parser.error(str(exc))
    httpd = server(control, args.port)
    url = f"http://{httpd.host}/#{httpd.token}"
    entry = args.state / "open.html"
    entry.write_text(f'<!doctype html><meta charset="utf-8"><a href="{url}">打开 Mitawa</a>'
                     f'<script>location.replace("{url}")</script>', encoding="utf-8")
    entry.chmod(0o600)
    print(f"Mitawa 已启动，请在本机打开 {entry.resolve()} 。按 Ctrl+C 停止。", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        control.cancel.set()
        if hasattr(control, "thread"):
            control.thread.join(4)
        lock.close()


if __name__ == "__main__":
    main()
