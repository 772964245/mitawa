"""One local CI entrypoint. Does not require a model account or a listening socket."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.dont_write_bytecode = True
suite = unittest.defaultTestLoader.discover("tests")
required = {"test_live", "test_mitawa", "test_roles", "test_dispatch", "test_session", "test_prototype"}
modules = {case.id().split(".")[0] for group in suite for cases in group for case in cases}
if required - modules:
    raise SystemExit("Required suites missing: " + ", ".join(sorted(required - modules)))
result = unittest.TextTestRunner(verbosity=2).run(suite)
if not result.testsRun or not result.wasSuccessful() or result.skipped:
    raise SystemExit("Local CI failed: empty, skipped or failing tests")
print("Local CI passed:", result.testsRun, "tests")
