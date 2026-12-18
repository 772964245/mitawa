"""Manage a single offline Mitawa viewer for the current macOS user."""
import argparse
import http.client
import os
from pathlib import Path
import plistlib
import re
import socket
import subprocess
import sys
import tempfile
import time

LABEL = "local.mitawa.board"
HOST, PORT = "127.0.0.1", 43127
URL = f"http://{HOST}:{PORT}/"
SOURCE = Path(__file__).resolve().parent


def atomic(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def launchctl(*args, check=True):
    result = subprocess.run(["/bin/launchctl", *args], text=True, capture_output=True,
                            timeout=20)
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or f"launchctl {args[0]} failed")
    return result


class Service:
    def __init__(self, home, uid):
        self.domain = f"gui/{uid}"
        self.job = f"{self.domain}/{LABEL}"
        self.base = home / "Library/Application Support/Mitawa"
        self.state = self.base / "state"
        self.runtime = self.base / "runtime"
        self.session = self.base / f"{LABEL}.plist"
        self.login = home / "Library/LaunchAgents" / self.session.name
        self.log = self.state / "service.log"

    def config(self):
        return dict(Label=LABEL, KeepAlive=True, ThrottleInterval=10,
                    ProcessType="Background", Umask=0o077, StandardErrorPath=str(self.log),
                    ProgramArguments=[sys.executable, "-I", "-B", "-u",
                                      str(self.runtime / "board.py"), str(self.state),
                                      "serve", "--welcome", "--port", str(PORT)])

    def enabled(self):
        if self.login.is_symlink():
            raise ValueError(f"Refusing a symlink at {self.login}")
        if not self.login.exists():
            return False
        config = plistlib.loads(self.login.read_bytes())
        if (config.get("Label") != LABEL or
                str(self.runtime / "board.py") not in config.get("ProgramArguments", [])):
            raise ValueError(f"Unrecognized login item at {self.login}")
        return True

    def loaded(self):
        return launchctl("print", self.job, check=False).returncode == 0

    def ready(self):
        # Connect directly to loopback, without proxies or redirects.
        conn = http.client.HTTPConnection(HOST, PORT, timeout=10)
        try:
            conn.request("GET", "/version")
            response = conn.getresponse()
            digest = response.read(65)
            return (response.status == 200 and bool(re.fullmatch(b"[a-f0-9]{64}", digest))
                    and (self.state / "mitawa.sqlite3").is_file())
        except (OSError, http.client.HTTPException):
            return False
        finally:
            conn.close()

    def start(self):
        fresh = not self.loaded()
        if not fresh and not self.session.is_file():
            raise RuntimeError("An older Mitawa job is loaded. Run stop, then try again.")
        if fresh:
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    sock.bind((HOST, PORT))
                except OSError as exc:
                    raise RuntimeError(f"Cannot bind {URL} ({exc})") from exc
            # launchd may not read the user's Downloads or Documents directory.
            self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.state.mkdir(mode=0o700, exist_ok=True)
            for name in ("board.py", "storage.py", "workflow.py", "selection.py", "triage.py", "recap.py", "recap.js", "recap.css", "workspace.js", "workspace.css", "canvas.js", "canvas.css", "template.html", "welcome.html"):
                atomic(self.runtime / name, (SOURCE / name).read_bytes())
            atomic(self.session, plistlib.dumps(self.config()))
            launchctl("bootstrap", self.domain, str(self.session))
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self.ready():
                return
            time.sleep(0.25)
        if fresh:
            self.stop()
        raise RuntimeError(f"Board not ready. Check {self.log}")

    def stop(self):
        if not self.loaded():
            return
        launchctl("bootout", self.job)
        # bootout may return before launchd removes the job.
        deadline = time.monotonic() + 10
        while self.loaded():
            if time.monotonic() >= deadline:
                raise RuntimeError(f"{self.job} is still loaded after stop")
            time.sleep(0.1)

    def manage(self, action):
        if action == "stop":
            self.stop()
        elif action == "disable":
            if self.enabled():
                self.login.unlink()
        elif action in ("enable", "start"):
            self.enabled()  # Check ownership before making changes.
            self.start()
            if action == "enable":
                atomic(self.login, plistlib.dumps(self.config()))
        loaded = self.loaded()
        status = "stopped" if not loaded else ("running" if self.ready() else "unavailable")
        print(f"Mitawa: {status} | login: {'on' if self.enabled() else 'off'}")
        print(URL, self.state, sep="\n")
        if status == "unavailable":
            print(f"Check {self.log}", file=sys.stderr)
        return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "status", "enable", "disable"],
                        help="enable starts now and at login. disable only removes login startup.")
    args = parser.parse_args()
    if sys.platform != "darwin" or os.getuid() == 0:
        parser.error("Use a signed-in macOS user without sudo. For foreground use board.py.")
    try:
        result = Service(Path.home(), os.getuid()).manage(args.action)
    except (OSError, RuntimeError, ValueError, plistlib.InvalidFileException,
            subprocess.SubprocessError) as exc:
        parser.exit(1, f"Mitawa: {exc}\n")
    if result == "unavailable" or (args.action in ("start", "enable") and result != "running"):
        parser.exit(1)


if __name__ == "__main__":
    main()
