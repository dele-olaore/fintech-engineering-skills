"""Acceptance: generated stubs run and fail as "not implemented" in each framework.

Copies each fixture repo to a temp folder, generates stubs, moves them in and runs the
framework's own test command. Needs Node/npm, Go, a JDK with Maven, and pytest; each
framework is skipped when its toolchain is missing, unless REQUIRE_TOOLCHAINS=1 (set in
CI), which turns a skip into a failure. JS and Maven runs download dependencies.
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests._util import REPOS
from tests.test_stubs import AREAS, make_stubs

REQUIRE = os.environ.get("REQUIRE_TOOLCHAINS") == "1"


def have(framework):
    if framework in ("jest", "vitest", "mocha"):
        return shutil.which("npm") and shutil.which("npx")
    if framework == "pytest":
        return importlib.util.find_spec("pytest") is not None
    if framework == "unittest":
        return True
    if framework == "go":
        return shutil.which("go")
    if framework == "junit5":
        return shutil.which("mvn") and shutil.which("java")
    return False


def command(framework, stub):
    return {
        "jest": ["npx", "--no-install", "jest", stub],
        "vitest": ["npx", "--no-install", "vitest", "run", stub],
        "mocha": ["npx", "--no-install", "mocha", stub],
        "pytest": [sys.executable, "-m", "pytest", "-q", stub],
        "unittest": [sys.executable, "-m", "unittest", stub],
        "go": ["go", "test", "./..."],
        "junit5": ["mvn", "-q", "-B", "test"],
    }[framework]


class StubsRunTest(unittest.TestCase):
    def run_framework(self, framework):
        if not have(framework):
            if REQUIRE:
                self.fail(f"toolchain for {framework} missing and REQUIRE_TOOLCHAINS=1")
            self.skipTest(f"toolchain for {framework} not installed")
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work, True)
        repo = os.path.join(work, "repo")
        shutil.copytree(os.path.join(REPOS, framework), repo)
        out = os.path.join(work, "stubs")
        code, _, err = make_stubs(framework, repo, out)
        self.assertEqual(code, 0, err)
        stub = AREAS[framework][1]
        shutil.copy(os.path.join(out, stub), os.path.join(repo, stub))
        if framework in ("jest", "vitest", "mocha"):
            subprocess.run(["npm", "install", "--no-audit", "--no-fund", "--silent"], cwd=repo,
                           check=True, capture_output=True, timeout=600)
        proc = subprocess.run(command(framework, stub), cwd=repo, capture_output=True, text=True, timeout=900)
        output = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, output)
        self.assertIn("not implemented: handles zero", output)
        for bad in ("SyntaxError", "syntax error", "COMPILATION ERROR", "cannot find symbol", "build failed"):
            self.assertNotIn(bad, output)

    def test_jest(self):
        self.run_framework("jest")

    def test_vitest(self):
        self.run_framework("vitest")

    def test_mocha(self):
        self.run_framework("mocha")

    def test_pytest(self):
        self.run_framework("pytest")

    def test_unittest(self):
        self.run_framework("unittest")

    def test_go(self):
        self.run_framework("go")

    def test_junit5(self):
        self.run_framework("junit5")


if __name__ == "__main__":
    unittest.main()
