"""Serve registered workspaces on loopback."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import sqlite3
import threading
import time

from .. import storage, workflow
from ..impact.planning import retest
from ..serialization import dump
from .render import render, with_layout


def make_server(root, port, remote=False, welcome=False, interval=20):
    home = next(iter(workflow.registry(root)))
    cache = {}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def target(self):
            path = self.path.partition("?")[0]
            match = re.fullmatch(r"/p/([a-f0-9]{32})(/.*)", path)
            uid, route = match.groups() if match else (home, path)
            entries = workflow.registry(root)
            if uid not in entries:
                raise ValueError("Not registered")
            directory = entries[uid][0]
            if uid != home and (directory.resolve() != directory or workflow.inspect_project(directory)[0] != uid):
                raise ValueError("Project identity changed")
            return uid, directory, route

        def reply(self, data, mime="text/plain"):
            data = str(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            host = f"127.0.0.1:{self.server.server_port}"
            if (self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host
                    or self.headers.get_content_type() != "application/json"
                    or self.headers.get("Transfer-Encoding")):
                return self.send_error(403)
            try:
                uid, directory, route = self.target()
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1_048_576:
                    return self.send_error(413)
                self.connection.settimeout(8)
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload,dict):
                    raise ValueError()
                if route == "/layout":
                    generation = storage.save_layout(directory, payload)
                elif route == "/navigation":
                    generation = workflow.save_navigation(directory, payload)
                elif route == "/retest":
                    with lock:
                        generation = retest(directory, payload)
                        cache.pop(uid,None)
                elif route == "/review" and payload.get("action") in ("approve","trash","restore","fork"):
                    with lock:
                        generation = workflow.change(directory,payload)
                        cache.pop(uid,None)
                else:
                    return self.send_error(404)
            except storage.LayoutConflict:
                return self.send_error(409)
            except (KeyError, TypeError, ValueError, RecursionError, OverflowError):
                return self.send_error(400)
            except (sqlite3.Error, OSError):
                return self.send_error(503)
            self.reply(generation)

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            try:
                uid, directory, route = self.target()
                if route == "/projects":
                    items = [dict(id=k,title=t,url="/" if k==home else f"/p/{k}/")
                             for k,(_,t) in workflow.registry(root).items()]
                    return self.reply(dump(items),"application/json")
                if route == "/preview":
                    from urllib.parse import parse_qs
                    q = parse_qs(self.path.partition("?")[2])
                    obj = workflow.preview(directory,q["page"][0],int(q["edition"][0]))
                    return self.reply(dump(obj),"application/json")
                paths = {"/": (1, "text/html"), "/version": (0, "text/plain"),
                         "/board.json": (2, "application/json")}
                if route not in paths:
                    return self.send_error(404)
                pos, mime = paths[route]
                with lock:
                    stamp, current = cache.get(uid, (0,None))
                    if not current or time.monotonic()-stamp >= interval or route == "/":
                        current = render(directory, remote if uid==home else False, welcome and uid==home, live=True)
                        cache[uid] = (time.monotonic(),current)
                    item = current[pos]
                if pos == 1:
                    item = with_layout(directory, item)
            except (KeyError, IndexError, ValueError, OSError, sqlite3.Error):
                return self.send_error(503)
            self.reply(item,mime)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(root, port, remote=False, interval=20, welcome=False):
    http = make_server(root, port, remote, welcome, interval)
    print(f"http://127.0.0.1:{http.server_port}/", flush=True)
    http.serve_forever()
