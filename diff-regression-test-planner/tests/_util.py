"""Shared paths and helpers for the test planner's tests."""

import io
import os
import sys
from contextlib import redirect_stderr, redirect_stdout

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(SKILL, "scripts")
FIXTURES = os.path.join(SKILL, "fixtures")
DIFFS = os.path.join(FIXTURES, "diffs")
REPOS = os.path.join(FIXTURES, "repos")
COVERAGE = os.path.join(FIXTURES, "coverage")

if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

FRAMEWORKS = ["jest", "vitest", "mocha", "pytest", "unittest", "go", "junit5"]


def run_main(main, argv):
    """Run a script's main(argv); return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()
