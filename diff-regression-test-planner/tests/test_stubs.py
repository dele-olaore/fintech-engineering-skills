import ast
import json
import os
import shutil
import tempfile
import unittest

from tests._util import FRAMEWORKS, REPOS, run_main
import detect_framework
import stubs

# The source file each fixture repo plans tests for, and where its stub should go.
# Every repo already has a test at the plain path, so the stub takes the "_planned" name.
AREAS = {
    "jest": ("src/sum.js", "src/sum_planned.test.js"),
    "vitest": ("src/math.js", "src/math_planned.test.js"),
    "mocha": ("lib/sum.js", "test/sum_planned.test.js"),
    "pytest": ("src/shop/calc.py", "tests/test_calc_planned.py"),
    "unittest": ("app/calc.py", "tests/test_calc_planned.py"),
    "go": ("calc/calc.go", "calc/calc_planned_test.go"),
    "junit5": ("src/main/java/com/example/Calc.java", "src/test/java/com/example/CalcPlannedTest.java"),
}
CASES = [
    {"name": "handles zero", "type": "edge"},
    {"name": "rejects \"bad\" input's type", "type": "negative"},
    {"name": "handles zero", "type": "unit"},  # duplicate name: must still give unique test names
]


def make_stubs(framework, repo, out_dir, cases=None):
    """Run detect_framework + stubs.py for one fixture repo; return (code, stdout, stderr)."""
    area = AREAS[framework][0]
    work = tempfile.mkdtemp()
    try:
        fw_path = os.path.join(work, "framework.json")
        run_main(detect_framework.main, ["--repo", repo, "--out", fw_path])
        risk_path = os.path.join(work, "risk.json")
        with open(risk_path, "w") as fh:
            json.dump({"areas": [{"path": area, "score": 5, "signals": ["RS-04"]}]}, fh)
        cases_path = os.path.join(work, "cases.json")
        with open(cases_path, "w") as fh:
            json.dump({area: cases or CASES}, fh)
        return run_main(stubs.main, ["--risk", risk_path, "--framework", fw_path, "--cases", cases_path,
                                     "--out-dir", out_dir, "--repo", repo])
    finally:
        shutil.rmtree(work)


class StubsTest(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.out)

    def test_paths_follow_repo_layout(self):
        for fw in FRAMEWORKS:
            with self.subTest(framework=fw):
                out = os.path.join(self.out, fw)
                code, stdout, err = make_stubs(fw, os.path.join(REPOS, fw), out)
                self.assertEqual(code, 0, err)
                self.assertTrue(os.path.isfile(os.path.join(out, AREAS[fw][1])), stdout)

    def test_every_stub_fails_with_not_implemented(self):
        for fw in FRAMEWORKS:
            with self.subTest(framework=fw):
                out = os.path.join(self.out, fw)
                make_stubs(fw, os.path.join(REPOS, fw), out)
                with open(os.path.join(out, AREAS[fw][1])) as fh:
                    text = fh.read()
                self.assertEqual(text.count("not implemented: handles zero"), 2)
                self.assertIn("not implemented: rejects", text)

    def test_python_stubs_parse_with_unique_names(self):
        for fw in ("pytest", "unittest"):
            out = os.path.join(self.out, fw)
            make_stubs(fw, os.path.join(REPOS, fw), out)
            with open(os.path.join(out, AREAS[fw][1])) as fh:
                tree = ast.parse(fh.read())
            names = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
            self.assertEqual(len(names), len(set(names)), names)
            self.assertEqual(len(names), 3)

    def test_go_package_and_java_class_match(self):
        make_stubs("go", os.path.join(REPOS, "go"), self.out)
        with open(os.path.join(self.out, AREAS["go"][1])) as fh:
            self.assertIn("package calc", fh.read())
        make_stubs("junit5", os.path.join(REPOS, "junit5"), self.out)
        with open(os.path.join(self.out, AREAS["junit5"][1])) as fh:
            text = fh.read()
        self.assertIn("package com.example;", text)
        self.assertIn("class CalcPlannedTest {", text)

    def test_vitest_copies_the_example_imports(self):
        make_stubs("vitest", os.path.join(REPOS, "vitest"), self.out)
        with open(os.path.join(self.out, AREAS["vitest"][1])) as fh:
            self.assertIn("from 'vitest'", fh.read())

    def test_refuses_out_dir_in_repo_root_or_test_folder(self):
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo)
        shutil.copytree(os.path.join(REPOS, "pytest"), repo, dirs_exist_ok=True)
        for out in (repo, os.path.join(repo, "tests"), os.path.join(repo, "tests", "new")):
            with self.subTest(out=out):
                code, _, err = make_stubs("pytest", repo, out)
                self.assertEqual(code, 2)
                self.assertIn("--out-dir", err)
        code, _, err = make_stubs("pytest", repo, os.path.join(repo, "test-plan-stubs"))
        self.assertEqual(code, 0, err)

    def test_names_keep_capitals_and_drop_apostrophes(self):
        self.assertEqual(stubs.camel("ExtractNotes stops at the draft's end", upper=True),
                         "ExtractNotesStopsAtTheDraftsEnd")
        self.assertEqual(stubs.camel("rejects HTTP 500"), "rejectsHTTP500")
        self.assertEqual(stubs.slug("keeps the draft's notes"), "keeps_the_drafts_notes")
        self.assertEqual(stubs.slug("3 retries"), "case_3_retries")

    def test_unknown_case_type_is_bad_input(self):
        code, _, err = make_stubs("go", os.path.join(REPOS, "go"), self.out, [{"name": "x", "type": "smoke"}])
        self.assertEqual(code, 2)
        self.assertIn("case type", err)


if __name__ == "__main__":
    unittest.main()
