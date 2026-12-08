import json
import os
import tempfile
import unittest

from tests._util import DIFFS, run_main
import plan
import risk


def plan_for(diff_name, cases=None):
    with tempfile.TemporaryDirectory() as tmp:
        risk_path = os.path.join(tmp, "risk.json")
        run_main(risk.main, ["--diff", os.path.join(DIFFS, diff_name + ".diff"), "--out", risk_path])
        argv = ["--risk", risk_path, "--out", os.path.join(tmp, "test-plan.md")]
        if cases is not None:
            cases_path = os.path.join(tmp, "cases.json")
            with open(cases_path, "w") as fh:
                json.dump(cases, fh)
            argv += ["--cases", cases_path]
        code, _, err = run_main(plan.main, argv)
        with open(os.path.join(tmp, "test-plan.md")) as fh:
            return code, fh.read(), err


class PlanTest(unittest.TestCase):
    def test_docs_only_is_one_line_and_nothing_else(self):
        code, text, _ = plan_for("docs-only")
        self.assertEqual(code, 0)
        self.assertEqual(text, "No tests needed: this change has no code changes.\n")

    def test_upsell_only_on_the_money_diff(self):
        for name in sorted(f[:-5] for f in os.listdir(DIFFS) if f.endswith(".diff")):
            with self.subTest(diff=name):
                _, text, _ = plan_for(name)
                self.assertEqual(plan.UPSELL in text, name == "money-endpoint")
                if name == "money-endpoint":
                    self.assertEqual(text.count(plan.UPSELL), 1)

    def test_upsell_links_to_the_listing(self):
        # A markdown link on the skill name, pointing at the paid skill's Agensi listing.
        self.assertIn(
            "[money-correctness-reviewer](https://www.agensi.io/skills/money-correctness-reviewer-", plan.UPSELL)

    def test_table_and_limits(self):
        cases = {"src/payments/refund.ts": [
            {"name": "refunds the full charge", "type": "unit"},
            {"name": "refund route creates a refund row", "type": "integration"},
            {"name": "rejects a refund larger than the charge | 422", "type": "negative"},
        ]}
        code, text, err = plan_for("money-endpoint", cases)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")  # depth 7 satisfied: no warnings
        self.assertIn("| Area | Risk (0–10) | Why | Test cases | Type |", text)
        self.assertIn("| 7 |", text)
        self.assertIn("charge \\| 422", text)  # pipes escaped inside cells
        self.assertIn("Coverage not measured", text)
        self.assertIn("touches money (payment)", text)  # the matched keyword is shown
        self.assertIn(plan.LIMITS, text)

    def test_depth_warnings(self):
        _, _, err = plan_for("money-endpoint", {"src/payments/refund.ts": [{"name": "x", "type": "unit"}]})
        self.assertIn("add integration, negative", err)
        _, _, err = plan_for("refactor", {"src/reports/summary.py": [{"name": "x", "type": "unit"}]})
        self.assertIn("scores 0", err)
        _, _, err = plan_for("retry-logic", {})
        self.assertIn("plan one unit test", err)

    def test_bad_input(self):
        code, _, _ = run_main(plan.main, ["--risk", "/no/such/risk.json", "--out", os.devnull])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
