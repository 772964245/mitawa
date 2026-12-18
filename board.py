"""Command entry point and Python interface for existing Mitawa adapters."""
from pathlib import Path
import sys

# launchd starts the viewer in isolated mode without the script directory.
if sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend import recap, storage, workflow
from backend.cli import main
from backend.evidence import now, record, run_case, run_regression
from backend.impact import selection, triage as routing
from backend.impact.planning import compare_plan, plan, retest
from backend.impact.sources import changed, git, github, trace
from backend.project import configure, graph_ids, rule_signature, steps_in, test_scope
from backend.serialization import dump, signature
from backend.snapshot import aggregate, brief, case_status, collect
from backend.web.render import refresh, render, with_layout, write
from backend.web.server import make_server, serve


if __name__ == "__main__":
    main()
