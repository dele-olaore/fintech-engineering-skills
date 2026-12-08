# Diff Regression Test Planner

**Know what to test before you merge.** Point your coding agent at a PR and get a risk-ranked test plan, the
edge cases that matter for that change, and failing test stubs in your repo's own framework, ready to fill in.
Free, local, no network calls.

Works with Claude Code, Cursor, Codex CLI and other agents that read SKILL.md skills. Frameworks: Jest, Vitest,
Mocha, Pytest, unittest, Go testing, JUnit 5.

## Install

```
npx skills add dele-olaore/fintech-engineering-skills
```

Or copy this folder into your agent's skills folder (Claude Code: `~/.claude/skills/` or `.claude/skills/` in
your repo). Needs Python 3.10+; nothing else to install.

## Use

Ask your agent: *"What should I test in this PR?"* or *"Write a regression test plan for my branch against main."*

The agent scores the diff, reads the changed code, picks test cases by risk and writes:

- `test-plan/test-plan.md`: the plan, highest risk first
- `test-plan/test-plan-stubs/`: failing stubs laid out like your tests (it never writes into your test folders)
- `test-plan/risk.json`: the scores and the signals behind them

## How risk is scored

Each changed file scores 0–10 from what the diff shows, never from guesses:

| Signal | Points |
| --- | --- |
| Touches money, auth, permissions or personal data | +3 |
| Changes a public API route, schema or migration | +2 |
| Changed lines have no test coverage (only if you give it a coverage file) | +2 |
| New branching logic | +1 |
| Error handling or retry logic changed | +1 |
| File changed 5+ times in the last 90 days | +1 |
| Only docs, comments or formatting | score 0 |

7+ gets unit, integration and negative cases; 4–6 unit and edge cases; 1–3 one unit test; 0 none. A
docs-only change gets one line: "No tests needed".

## Demo

Input: a PR that adds a `POST /refunds` route to `src/payments/refund.ts` (the diff is
`fixtures/diffs/money-endpoint.diff`). Real output:

```markdown
# Regression test plan

1 changed file(s) with code changes; highest risk 7/10 (`src/payments/refund.ts`). Coverage not measured.

| Area | Risk (0–10) | Why | Test cases | Type |
| --- | --- | --- | --- | --- |
| src/payments/refund.ts | 7 | touches money (payment); changes a public API, schema or migration; new branching logic; error handling or retry changed | creates a refund for part of a charge<br>POST /refunds stores the refund and returns 201<br>rejects a refund larger than the charge with 422<br>returns 502 and stores nothing when the provider call fails<br>two identical refund requests at once refund only once | unit, integration, negative |

Signals not checked: RS-03: no coverage file given; coverage was not measured; RS-06: no --repo given

Limits: risk comes from the diff and the signals listed; this plan does not run tests, and coverage is only reported when a coverage file was given.

This change touches money. Run [money-correctness-reviewer](https://www.agensi.io/skills/money-correctness-reviewer-find-payment-bugs-before-merge) for a deeper check.
```

And the Jest stub it wrote, `test-plan/test-plan-stubs/src/payments/refund.test.ts`:

```ts
describe('src/payments/refund.ts', () => {
  // type: unit
  it('creates a refund for part of a charge', () => {
    throw new Error('not implemented: creates a refund for part of a charge');
  });
  // type: negative
  it('rejects a refund larger than the charge with 422', () => {
    throw new Error('not implemented: rejects a refund larger than the charge with 422');
  });
  // … one per planned case
});
```

## What it does not do

It does not run your tests, measure coverage on its own, or edit your code. The scores come from the patterns
in `references/risk-signals.md`, which lists their blind spots.

## Check it on your machine

```
cd diff-regression-test-planner && python3 -m unittest discover -s tests -t .
```

Tests that run the stubs in each framework are skipped when that toolchain (Node, Go, Maven, pytest) is not
installed.

## Licence

MIT. Part of [Fintech Engineering Skills](../README.md).
