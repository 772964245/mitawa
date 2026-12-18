"""Generate a private, completely synthetic reading-list canvas."""
from pathlib import Path
import tempfile

from examples.reading_list import artwork, desktop, example, screen, step


if __name__ == "__main__":
    print(example(Path(tempfile.mkdtemp(prefix="mitawa-demo-"))))
