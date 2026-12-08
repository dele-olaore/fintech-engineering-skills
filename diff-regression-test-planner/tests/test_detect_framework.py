import json
import os
import shutil
import tempfile
import unittest

from tests._util import FRAMEWORKS, REPOS, run_main
import detect_framework

EXPECTED = {
    "jest": ("{dir}", "{name}.test.{ext}", "src/sum.test.js"),
    "vitest": ("{dir}", "{name}.test.{ext}", "src/math.test.js"),
    "mocha": ("test", "{name}.test.{ext}", "test/sum.test.js"),
    "pytest": ("tests", "test_{name}.py", "tests/test_calc.py"),
    "unittest": ("tests", "test_{name}.py", "tests/test_calc.py"),
    "go": ("{dir}", "{name}_test.go", "calc/calc_test.go"),
    "junit5": ("src/test/java/{pkgdir}", "{Name}Test.java", "src/test/java/com/example/CalcTest.java"),
}


def detect(repo):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "fw.json")
        code, _, err = run_main(detect_framework.main, ["--repo", repo, "--out", out])
        assert code == 0, err
        with open(out) as fh:
            return json.load(fh)


class DetectFrameworkTest(unittest.TestCase):
    """Acceptance: correct framework detected for all 7 repos."""

    def test_seven_repos(self):
        for fw in FRAMEWORKS:
            with self.subTest(framework=fw):
                result = detect(os.path.join(REPOS, fw))
                self.assertIsInstance(result, dict)
                self.assertEqual(result["framework"], fw)
                self.assertEqual(
                    (result["test_dir_pattern"], result["file_name_pattern"], result["example_test"]),
                    EXPECTED[fw],
                )

    def test_monorepo_lists_each_root(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(os.path.join(REPOS, "jest"), os.path.join(tmp, "web"))
        shutil.copytree(os.path.join(REPOS, "go"), os.path.join(tmp, "api"))
        result = detect(tmp)
        self.assertEqual({(r["root"], r["framework"]) for r in result}, {("web", "jest"), ("api", "go")})
        jest = next(r for r in result if r["framework"] == "jest")
        self.assertEqual(jest["example_test"], "web/src/sum.test.js")

    def test_no_framework(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        with open(os.path.join(tmp, "README.md"), "w") as fh:
            fh.write("hi\n")
        self.assertIsNone(detect(tmp)["framework"])

    def test_dependency_folders_are_skipped(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        os.makedirs(os.path.join(tmp, "node_modules", "dep"))
        with open(os.path.join(tmp, "node_modules", "dep", "package.json"), "w") as fh:
            fh.write('{"devDependencies": {"jest": "1"}}')
        self.assertIsNone(detect(tmp)["framework"])

    def test_missing_repo_is_bad_input(self):
        code, _, err = run_main(detect_framework.main, ["--repo", "/no/such/dir", "--out", os.devnull])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
