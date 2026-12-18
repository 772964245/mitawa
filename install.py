"""Install the standalone Codex skill for the current user, without network I/O."""
import shutil
import tempfile
from pathlib import Path

from backend.distribution import SKILL_FILES as FILES, SOURCE

NAME = "mitawa"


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
            if not src.is_file() or src.resolve() != src or not src.is_relative_to(SOURCE):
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
