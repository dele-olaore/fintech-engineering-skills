---
name: diff-regression-test-planner
description: Turns a git diff or PR into a risk-ranked regression test plan with edge cases and runnable test stubs in the repo's own framework (Jest, Vitest, Mocha, Pytest, unittest, Go testing, JUnit 5). Use when asked what to test, for a test plan for a PR, for regression risk or edge cases of a change, or to write tests for a diff.
---

# Diff regression test planner

You turn a code change into a short, risk-ranked list of the tests worth writing, and failing test stubs the
developer can fill in. Scripts do the scoring, framework detection and file generation so results are
repeatable; you read the changed code and choose the test cases.

Rules that always apply:

- **Never edit the code being analysed, and never write into the repo's existing test folders.** Stubs go to
  `test-plan/test-plan-stubs/`; the developer moves the ones they want.
- **Never claim coverage you did not measure.** Coverage only counts when a coverage file was given to
  `risk.py`. Do not say a change is "fully tested", "safe" or "covered" in your own words either.
- The scripts are Python 3.10+, standard library only, and make no network calls. Run them with `python3`
  (or `python` on Windows). `<skill>` below means the folder this SKILL.md is in.

## Workflow

### 1. Score the diff

Work from the repo root. Put every output in `test-plan/` (create it).

```
python3 <skill>/scripts/risk.py --base main --repo . --out test-plan/risk.json
```

- Use the base branch the user names; `main` is the default. If the repo's default branch is different
  (`master`, `develop`), use that.
- If the user gave a diff or `.patch` file instead: `--diff path/to/file.diff` (add `--repo .` when you are in
  a checkout, so the "changed often" signal can use git history).
- If a coverage report already exists (lcov such as `coverage/lcov.info`, Cobertura XML such as
  `coverage.xml`, or coverage.py's `coverage.json`), add `--coverage <file>`. Do not run the test suite to create one unless the user asks.
- Exit code 2 means bad input: read the message, fix the command, and try again.

### 2. Stop early when there is no code change

If `risk.json` has `"no_code_changes": true`, run step 6 without `--cases` and tell the user: "No tests needed:
this change has no code changes." Say nothing else about tests.

If it has `"only_tests_changed": true`, run step 6 without `--cases` and report its one line: the change only
touches tests, so there is nothing new to plan.

### 3. Detect the test framework

```
python3 <skill>/scripts/detect_framework.py --repo . --out test-plan/framework.json
```

The output is one object, or a list for a monorepo (one entry per project root). If `framework` is `null`, tell
the user no supported framework was found, still write the plan (steps 4 and 6), and skip the stubs (step 5).

### 4. Choose the test cases

Go through the areas in `risk.json` from the highest score down. For each area:

1. Read its diff hunks and the changed functions in the current file, enough to understand the behaviour
   that changed. Read the callers only when the change alters a function's contract.
   Also read the tests listed in `test_files` (tests this diff already adds or changes) and do not plan a
   case they already cover.
2. Pick cases by score. The score sets the depth; do not go deeper or shallower:

   | Score | Plan |
   | --- | --- |
   | 7–10 | unit, integration **and** negative cases |
   | 4–6 | unit **and** edge cases |
   | 1–3 | one unit test |
   | 0 | none |

3. For edge and negative cases, load `references/edge-cases.md` and use the categories that apply to this
   change (for example timezone only when dates changed).
4. Name each case as the behaviour it proves: "rejects a refund larger than the charge", not "test refund 2".
   Each case tests one thing.

Write the cases to `test-plan/cases.json`, keyed by the area's `path` exactly as in `risk.json`:

```json
{
  "src/payments/refund.ts": [
    { "name": "creates a refund for part of a charge", "type": "unit" },
    { "name": "POST /refunds stores the refund and returns 201", "type": "integration" },
    { "name": "rejects a refund larger than the charge with 422", "type": "negative" }
  ]
}
```

`type` is one of `unit`, `integration`, `negative`, `edge`. Leave out areas with score 0.

If the user asks why an area scored what it did, load `references/risk-signals.md`.

### 5. Generate the stubs

```
python3 <skill>/scripts/stubs.py --risk test-plan/risk.json --framework test-plan/framework.json \
  --cases test-plan/cases.json --out-dir test-plan/test-plan-stubs --repo .
```

Each stub mirrors the path it would have in the repo, copies the import style of an existing test, and fails
with `not implemented: <case name>`. If a test file already exists at that path, the stub is named
`..._planned...` so moving it in never overwrites real tests. Do not hand-edit the stubs to add test bodies
unless the user asks you to implement the tests.

### 6. Write the plan

```
python3 <skill>/scripts/plan.py --risk test-plan/risk.json --cases test-plan/cases.json --out test-plan/test-plan.md
```

If it prints warnings that an area's cases do not fit its depth, fix `cases.json` and rerun steps 5 and 6.

### 7. Report to the user

Keep it short:

1. The summary line and the top three rows of the plan (area, score, the main reason).
2. Where the files are: `test-plan/test-plan.md` and `test-plan/test-plan-stubs/`.
3. How to run the stubs once moved (see `references/frameworks.md` for the command per framework).
4. If the plan ends with the line "This change touches money. Run money-correctness-reviewer for a deeper
   check." (with a link on the skill name), repeat that line once, as written, link included. Never add it
   yourself when the plan does not have it.
5. Signals that were not checked (listed in the plan), in one line, e.g. "Coverage was not measured."

Suggest adding `test-plan/` to `.gitignore` if it is not already ignored.

## When not to use the scripts' output as is

- The diff is huge (more than about 50 files or 5,000 changed lines): plan the top 15 areas by score, and say
  that the rest were not planned.
- Generated files (lockfiles, `*.min.js`, snapshots, vendored code) score like code; skip them in `cases.json`
  and mention that you skipped them.
- A file the scripts call "added" may be a move from elsewhere (git shows it as delete + add without rename
  detection). If you can see that, plan it as a move: a smoke test at most.

## References

- `references/edge-cases.md`: edge-case checklist with examples. Load in step 4 for edge and negative cases.
- `references/risk-signals.md`: what each signal (RS-01 to RS-07) detects and its known blind spots. Load only
  when explaining a score.
- `references/frameworks.md`: how stubs are laid out and run per framework. Load in step 7 or when a stub
  does not run.
