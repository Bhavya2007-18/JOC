"""Keep the suite off the user's real data and in dry-run unless a test opts in."""

import os
import sys
import tempfile
from pathlib import Path

# Must be set before any JOC module is imported: paths and defaults are read once.
os.environ["JOC_DATA_DIR"] = tempfile.mkdtemp(prefix="joc-tests-")
os.environ["JOC_DRY_RUN"] = "true"

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from storage.db import init_db  # noqa: E402

init_db()

# Manual scripts, not tests: they run on import.
collect_ignore_glob = ["test_*.py", "temp_test_*.py"]
