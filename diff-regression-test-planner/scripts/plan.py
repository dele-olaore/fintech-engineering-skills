#!/usr/bin/env python3
"""Write test-plan.md from risk.json and the agent's cases.json.

Usage:
  python scripts/plan.py --risk risk.json [--cases cases.json] --out test-plan.md

Layout: a summary line; a table `Area | Risk (0–10) | Why | Test cases | Type` sorted
by risk; the upsell line when money code changed; skipped signals; the limits note.
If no file has code changes, the plan is the single "No tests needed" line and
nothing else.

Warns on stderr (exit stays 0) when an area's cases don't fit its plan depth:
  7+  unit, integration and negative cases;  4–6  unit and edge cases;
  1–3 one unit test;  0  none.
Exit codes: 0 ok, 2 bad input. No network. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys

NO_TESTS = "No tests needed: this change has no code changes."
ONLY_TESTS = "No new tests to plan: this change only touches test files ({files})."
# The one upsell line (SPEC 6.10). The link is the paid skill's Agensi listing.
UPSELL = (
    "This change touches money. Run [money-correctness-reviewer]"
    "(https://www.agensi.io/skills/money-correctness-reviewer-find-payment-bugs-before-merge) for a deeper check."
)
LIMITS = (
    "Limits: risk comes from the diff and the signals listed; this plan does not run tests, "
    "and coverage is only reported when a coverage file was given."
)

SIGNAL_TEXT = {
    "RS-01:money": "touches money",
    "RS-01:auth": "touches auth or permissions",
    "RS-01:pii": "touches personal data",
    "RS-02": "changes a public API, schema or migration",
    "RS-03": "changed lines not covered by tests",
    "RS-04": "new branching logic",
    "RS-05": "error handling or retry changed",
    "RS-06": "changed often in the last 90 days",
}


def depth(score: int) -> str:
    if score >= 7:
        return "unit, integration and negative"
    if score >= 4:
        return "unit and edge"
    if score >= 1:
        return "one unit test"
    return "none"


def depth_warnings(area: dict, cases: list[dict]) -> list[str]:
    score, path = area["score"], area["path"]
    types = {c.get("type", "unit") for c in cases}
    if score >= 7:
        missing = {"unit", "integration", "negative"} - types
        if missing:
            return [f"{path} scores {score}: add {', '.join(sorted(missing))} case(s)"]
    elif score >= 4:
        missing = {"unit", "edge"} - types
        if missing:
            return [f"{path} scores {score}: add {', '.join(sorted(missing))} case(s)"]
    elif score >= 1:
        if len(cases) > 1:
            return [f"{path} scores {score}: one unit test is enough, got {len(cases)}"]
        if not cases:
            return [f"{path} scores {score}: plan one unit test"]
    elif cases:
        return [f"{path} scores 0: no tests planned at this depth, got {len(cases)}"]
    return []


def cell(text: str) -> str:
    """Make text safe inside a markdown table cell."""
    return text.replace("|", "\\|").replace("\n", " ")


def render(risk: dict, cases: dict) -> tuple[str, list[str]]:
    areas = risk.get("areas", [])
    code_areas = [a for a in areas if a.get("signals") != ["RS-07"]]
    test_files = risk.get("test_files", [])
    if not code_areas:
        if test_files:
            return ONLY_TESTS.format(files=", ".join(f"`{p}`" for p in test_files)) + "\n", []
        return NO_TESTS + "\n", []

    warnings: list[str] = []
    top = max(code_areas, key=lambda a: a["score"])
    coverage_measured = not any(s["id"] == "RS-03" for s in risk.get("skipped_signals", []))
    lines = [
        "# Regression test plan",
        "",
        f"{len(code_areas)} changed file(s) with code changes; highest risk {top['score']}/10 "
        f"(`{top['path']}`). Coverage {'measured' if coverage_measured else 'not measured'}.",
        "",
        "| Area | Risk (0–10) | Why | Test cases | Type |",
        "| --- | --- | --- | --- | --- |",
    ]
    for a in sorted(code_areas, key=lambda a: (-a["score"], a["path"])):
        area_cases = cases.get(a["path"], [])
        warnings += depth_warnings(a, area_cases)
        why = []
        for s in a["signals"]:
            text = SIGNAL_TEXT.get(s, s)
            words = a.get("keywords", {}).get(s.split(":", 1)[1], []) if s.startswith("RS-01:") else []
            why.append(f"{text} ({', '.join(words)})" if words else text)
        if a.get("uncovered_lines"):
            n = a["uncovered_lines"]
            why.append(f"uncovered lines {', '.join(map(str, n[:8]))}{'…' if len(n) > 8 else ''}")
        why_text = "; ".join(why) or "no risk signals"
        name = a["path"] + (f" ({', '.join(a['functions'][:3])})" if a.get("functions") else "")
        if area_cases:
            case_text = "<br>".join(cell(c["name"]) for c in area_cases)
            type_text = ", ".join(dict.fromkeys(c.get("type", "unit") for c in area_cases))
        else:
            case_text, type_text = ("none needed" if a["score"] == 0 else "not planned yet"), "–"
        lines.append(f"| {cell(name)} | {a['score']} | {cell(why_text)} | {case_text} | {type_text} |")

    if test_files:
        lines += ["", "Tests already changed in this diff: " + ", ".join(f"`{p}`" for p in test_files)]
    docs_only = [a["path"] for a in areas if a.get("signals") == ["RS-07"]]
    if docs_only:
        lines += ["", "Docs, comments or formatting only (no tests needed): " + ", ".join(f"`{p}`" for p in docs_only)]
    ignored = risk.get("ignored_files", [])
    if ignored:
        lines += ["", "Not scored: " + ", ".join(f"`{i['path']}` ({i['reason']})" for i in ignored)]
    skipped = risk.get("skipped_signals", [])
    if skipped:
        lines += ["", "Signals not checked: " + "; ".join(f"{s['id']}: {s['reason']}" for s in skipped)]

    lines += ["", LIMITS]
    if any("RS-01:money" in a.get("signals", []) for a in code_areas):
        lines += ["", UPSELL]
    for path in cases:
        if path not in {a["path"] for a in areas}:
            warnings.append(f"{path} in cases.json is not an area in risk.json")
    return "\n".join(lines) + "\n", warnings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write test-plan.md from risk.json and cases.json.")
    ap.add_argument("--risk", required=True, help="risk.json from risk.py")
    ap.add_argument("--cases", help="cases.json written by the agent")
    ap.add_argument("--out", default="test-plan.md", help="output path (default test-plan.md)")
    args = ap.parse_args(argv)
    try:
        with open(args.risk, encoding="utf-8") as fh:
            risk = json.load(fh)
        cases = {}
        if args.cases:
            with open(args.cases, encoding="utf-8") as fh:
                cases = json.load(fh)
        if not isinstance(risk, dict) or not isinstance(cases, dict):
            raise ValueError("risk.json and cases.json must both be JSON objects")
    except (OSError, ValueError) as exc:
        print(f"plan.py: {exc}", file=sys.stderr)
        return 2

    text, warnings = render(risk, cases)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    for w in warnings:
        print(f"plan.py: warning: {w}", file=sys.stderr)
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
