# Fintech Engineering Skills

Agent skills (SKILL.md) for engineers who build payments, wallets and ledgers. They work in Claude Code, Cursor,
Codex CLI and other agents that read the SKILL.md format.

| Skill | What it does | Get it |
| --- | --- | --- |
| **diff-regression-test-planner** (free) | Turns a PR diff into a risk-ranked test plan with edge cases and test stubs in your repo's own framework | This repo (below) or Agensi |
| **money-correctness-reviewer** (paid) | Finds bugs that lose money: float amounts, balance races, missing idempotency, unverified webhooks, unsafe retries | Agensi (link at launch) |
| **ledger-reconciliation** (paid) | Matches a bank/PSP statement against your ledger and classifies every break | Agensi (link at launch) |

## Install the free skill

```
npx skills add dele-olaore/fintech-engineering-skills
```

Or copy the `diff-regression-test-planner/` folder into your agent's skills folder (for Claude Code,
`~/.claude/skills/` or `.claude/skills/` in your repo).

Status: diff-regression-test-planner 1.0.0 is released (2026-12-08). The paid skills are in development.
See each skill's `README.md` and `CHANGELOG.md`.

## Licence

MIT (see `LICENSE`).
