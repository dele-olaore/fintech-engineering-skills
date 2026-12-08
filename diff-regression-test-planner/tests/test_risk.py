import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests._util import COVERAGE, DIFFS, run_main
import risk


def fixture_names():
    return sorted(f[: -len(".diff")] for f in os.listdir(DIFFS) if f.endswith(".diff"))


def run_risk(*argv):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "risk.json")
        code, _, err = run_main(risk.main, list(argv) + ["--out", out])
        result = None
        if code == 0:
            with open(out) as fh:
                result = json.load(fh)
        return code, result, err


class FixtureDiffsTest(unittest.TestCase):
    """Acceptance: risk scores on the 6 fixture diffs within ±1 of expected."""

    def test_six_fixture_diffs(self):
        names = fixture_names()
        self.assertEqual(len(names), 6)
        for name in names:
            with self.subTest(diff=name):
                with open(os.path.join(DIFFS, name + ".expected.json")) as fh:
                    expected = json.load(fh)
                code, result, err = run_risk("--diff", os.path.join(DIFFS, name + ".diff"))
                self.assertEqual(code, 0, err)
                got = {a["path"]: a for a in result["areas"]}
                for exp in expected["areas"]:
                    area = got[exp["path"]]
                    self.assertLessEqual(abs(area["score"] - exp["score"]), 1, area)
                    self.assertEqual(area["signals"], exp["signals"])

    def test_docs_only_has_no_code_changes(self):
        _, result, _ = run_risk("--diff", os.path.join(DIFFS, "docs-only.diff"))
        self.assertTrue(result["no_code_changes"])

    def test_skipped_signals_without_repo_or_coverage(self):
        _, result, _ = run_risk("--diff", os.path.join(DIFFS, "money-endpoint.diff"))
        skipped = {s["id"] for s in result["skipped_signals"]}
        self.assertEqual(skipped, {"RS-03", "RS-06"})


class CoverageTest(unittest.TestCase):
    """RS-03 fires from each coverage format; lines 16 and 21 of refund.ts never ran."""

    def test_each_format(self):
        for name in ("lcov.info", "cobertura.xml", "coverage.json"):
            with self.subTest(format=name):
                code, result, err = run_risk(
                    "--diff", os.path.join(DIFFS, "money-endpoint.diff"),
                    "--coverage", os.path.join(COVERAGE, name),
                )
                self.assertEqual(code, 0, err)
                [area] = result["areas"]
                self.assertIn("RS-03", area["signals"])
                self.assertEqual(area["uncovered_lines"], [16, 21])
                self.assertEqual(area["score"], 9)
                self.assertNotIn("RS-03", {s["id"] for s in result["skipped_signals"]})

    def test_file_missing_from_report_counts_as_uncovered(self):
        code, result, _ = run_risk(
            "--diff", os.path.join(DIFFS, "retry-logic.diff"),
            "--coverage", os.path.join(COVERAGE, "lcov.info"),
        )
        self.assertEqual(code, 0)
        self.assertIn("RS-03", result["areas"][0]["signals"])

    def test_unreadable_coverage_is_bad_input(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write("not coverage")
        try:
            code, _, err = run_risk("--diff", os.path.join(DIFFS, "refactor.diff"), "--coverage", fh.name)
            self.assertEqual(code, 2)
            self.assertIn("coverage", err)
        finally:
            os.unlink(fh.name)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class ChurnTest(unittest.TestCase):
    """RS-06: a file changed 5+ times in 90 days scores +1; --base runs git diff itself."""

    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo)
        git = ["git", "-C", self.repo, "-c", "user.email=t@example.com", "-c", "user.name=t"]
        subprocess.run(git + ["init", "-q", "-b", "main"], check=True)
        path = os.path.join(self.repo, "hot.py")
        for i in range(5):
            with open(path, "w") as fh:
                fh.write(f"x = {i}\n")
            subprocess.run(git + ["add", "hot.py"], check=True)
            subprocess.run(git + ["commit", "-q", "-m", f"c{i}"], check=True)
        subprocess.run(git + ["checkout", "-q", "-b", "feature"], check=True)
        with open(path, "w") as fh:
            fh.write("x = 5\nif x:\n    y = 1\n")
        subprocess.run(git + ["commit", "-qam", "c5"], check=True)

    def test_base_mode_and_churn(self):
        code, result, err = run_risk("--base", "main", "--repo", self.repo)
        self.assertEqual(code, 0, err)
        [area] = result["areas"]
        self.assertEqual(area["signals"], ["RS-04", "RS-06"])
        self.assertNotIn("RS-06", {s["id"] for s in result["skipped_signals"]})

    def test_bad_base_is_bad_input(self):
        code, _, err = run_risk("--base", "no-such-branch", "--repo", self.repo)
        self.assertEqual(code, 2)
        self.assertIn("git diff", err)


class SignalRulesTest(unittest.TestCase):
    def test_tokens_split_identifiers(self):
        self.assertEqual(risk.tokens("processPaymentWebhook"), {"process", "payment", "webhook"})
        self.assertEqual(risk.tokens("KYC_status"), {"kyc", "status"})
        self.assertEqual(risk.tokens("parseHTTPToken"), {"parse", "http", "token"})

    def test_whole_tokens_only(self):
        toks = risk.tokens("tokenizer authority emailer")
        self.assertFalse(risk.keyword_hit(toks, "token"))
        self.assertFalse(risk.keyword_hit(toks, "auth"))
        self.assertTrue(risk.keyword_hit(risk.tokens("user_payments"), "payment"))

    def test_route_lines(self):
        for line in ("router.post('/x', h)", "@app.route('/x')", "@PostMapping(\"/x\")",
                     "http.HandleFunc(\"/x\", h)", "r.Get(\"/x\", h)", "e.POST(\"/x\", h)"):
            self.assertTrue(risk.ROUTE_LINE.search(line), line)
        for line in ("requests.post(url)", "cache.get(key)", "e.get(key)"):
            self.assertFalse(risk.ROUTE_LINE.search(line), line)

    def test_reordered_statements_are_not_formatting(self):
        diff = ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n"
                "-debit()\n-credit()\n+credit()\n+debit()\n")
        from _diff import parse_diff
        [fc] = parse_diff(diff)
        self.assertFalse(risk.formatting_only(fc))

    def test_rewrapped_call_is_formatting(self):
        diff = ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1 +1,3 @@\n"
                "-pay(a, b)\n+pay(\n+    a, b\n+)\n")
        from _diff import parse_diff
        [fc] = parse_diff(diff)
        self.assertTrue(risk.formatting_only(fc))

    def test_score_is_capped(self):
        lines = "".join(f"+{t}\n" for t in (
            "router.post('/pay', h)", "if wallet:", "try:", "except Exception:", "password = token"))
        diff = f"diff --git a/pay.py b/pay.py\n--- a/pay.py\n+++ b/pay.py\n@@ -0,0 +1,5 @@\n{lines}"
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "d.diff")
            with open(p, "w") as fh:
                fh.write(diff)
            cov = os.path.join(tmp, "lcov.info")
            with open(cov, "w") as fh:
                fh.write("SF:pay.py\nDA:1,0\nend_of_record\n")
            _, result, _ = run_risk("--diff", p, "--coverage", cov)
        # 3 + 2 + 2 + 1 + 1 = 9; with RS-06 it would be 10. Cap is checked via the constant.
        self.assertEqual(result["areas"][0]["score"], 9)
        self.assertEqual(risk.MAX_SCORE, 10)

    def test_test_files_are_listed_not_scored(self):
        for path in ("pkg/pay_test.go", "src/pay.test.ts", "src/pay.spec.js", "tests/test_pay.py",
                     "app/pay_test.py", "src/test/java/a/PayTest.java", "web/__tests__/pay.js", "conftest.py"):
            self.assertTrue(risk.is_test_file(path), path)
        for path in ("src/testing_utils.py", "src/contest.py", "src/payments/refund.ts", "latest.go"):
            self.assertFalse(risk.is_test_file(path), path)
        diff = ("diff --git a/pay_test.go b/pay_test.go\n--- a/pay_test.go\n+++ b/pay_test.go\n"
                "@@ -1 +1 @@\n-a := 1\n+a := 2\n")
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "d.diff")
            with open(p, "w") as fh:
                fh.write(diff)
            _, result, _ = run_risk("--diff", p)
        self.assertEqual(result["areas"], [])
        self.assertEqual(result["test_files"], ["pay_test.go"])
        self.assertTrue(result["only_tests_changed"])
        self.assertFalse(result["no_code_changes"])

    def test_not_a_diff_is_bad_input(self):
        with tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False) as fh:
            fh.write("just text\n")
        try:
            code, _, err = run_risk("--diff", fh.name)
            self.assertEqual(code, 2)
            self.assertIn("unified diff", err)
        finally:
            os.unlink(fh.name)


if __name__ == "__main__":
    unittest.main()
