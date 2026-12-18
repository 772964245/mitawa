"""Install the standalone Codex skill for the current user, without network I/O."""
import shutil
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
NAME = "mitawa"
FILES = ("SKILL.md", "agents/openai.yaml", "board.py", "storage.py", "workflow.py", "selection.py", "triage.py", "recap.py", "recap.js", "recap.css", "workspace.js", "workspace.css", "canvas.js", "canvas.css", "template.html",
         "service.py", "welcome.html", "demo.py", "README.md", "README.zh-CN.md")


def install(home):
    parent = home / ".agents" / "skills"
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / NAME
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Already installed at {target}. Move it aside before reinstalling.")
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        staged = Path(tmp) / NAME
        for name in FILES:
            src = SOURCE / name
            if src.is_symlink() or not src.is_file() or src.resolve().parent not in (
                SOURCE, SOURCE / "agents"
            ):
                raise ValueError(f"Expected a local distribution file at {src}")
            dest = staged / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
        staged.rename(target)
    return target


if __name__ == "__main__":
    try:
        print("Installed:", install(Path.home()))
    except FileExistsError as exc:
        raise SystemExit(str(exc))
    print("In Codex, invoke $" + NAME + " explicitly.")
