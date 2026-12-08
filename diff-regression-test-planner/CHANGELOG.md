# Changelog

## 1.0.1 (2026-12-08)

- The money line at the end of a plan now links to money-correctness-reviewer on Agensi.

## 1.0.0 (2026-12-08)

First release.

- `risk.py`: scores each changed file 0–10 from seven risk signals (money/auth/personal data, public API or
  schema, uncovered lines, new branching, error handling or retry, frequent changes, docs-only), reading a
  diff file or running `git diff <base>...HEAD` itself. Reads lcov, Cobertura XML and coverage.py JSON.
- `detect_framework.py`: finds Jest, Vitest, Mocha, Pytest, unittest, Go testing and JUnit 5, per project root,
  and learns the test layout from an existing test.
- `stubs.py`: writes failing stubs in the repo's framework and layout, never into the repo's test folders.
- `plan.py`: writes the risk-ranked `test-plan.md`.
