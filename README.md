# Fintech Engineering Skills

Agent skills (SKILL.md) for engineers who build payments, wallets and ledgers. They work in Claude Code, Cursor,
Codex CLI and other agents that read the SKILL.md format.

| Skill | What it does | Get it |
| --- | --- | --- |
| **diff-regression-test-planner** (free) | Turns a PR diff into a risk-ranked test plan with edge cases and test stubs in your repo's own framework | This repo (below) or [Agensi](https://www.agensi.io/skills/diff-regression-test-planner-risk-ranked-pr-test-plans) |
| **money-correctness-reviewer** (paid) | Finds bugs that lose money: float amounts, balance races, missing idempotency, unverified webhooks, unsafe retries | [Agensi, USD 19](https://www.agensi.io/skills/money-correctness-reviewer-find-payment-bugs-before-merge) |
| **ledger-reconciliation** (paid) | Matches a bank/PSP statement against your ledger and classifies every break | [Agensi, USD 24](https://www.agensi.io/skills/ledger-reconciliation-explain-every-unmatched-row) |

Both paid skills together: [Fintech Engineering Skills bundle, USD 35](https://www.agensi.io/skills/fintech-engineering-skills-money-reviewer-reconciliation).

## Install the free skill

```
npx skills add dele-olaore/fintech-engineering-skills
```

Or copy the `diff-regression-test-planner/` folder into your agent's skills folder (for Claude Code,
`~/.claude/skills/` or `.claude/skills/` in your repo).

Status: diff-regression-test-planner 1.0.1, the paid skills 1.0.0 (all released 2026-12-08). See each skill's `README.md` and `CHANGELOG.md`.

## Licence

MIT (see `LICENSE`).
