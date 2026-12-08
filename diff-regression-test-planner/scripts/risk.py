#!/usr/bin/env python3
"""Score the regression risk of each file changed in a diff.

Usage:
  python scripts/risk.py --diff pr.diff --out risk.json
  python scripts/risk.py --base main --repo . --out risk.json        # runs git diff main...HEAD itself
  python scripts/risk.py --diff pr.diff --coverage lcov.info --repo . --out risk.json

Each changed file is an "area". Its score is the sum of the risk signals that fire
(RS-01 to RS-06), capped at 10; RS-07 (docs, comments or formatting only) sets it to 0.
The signal rules are in SPEC section 6.5 and references/risk-signals.md.

Exit codes: 0 ok, 2 bad input. Reads files and runs `git log` / `git diff` read-only;
writes only the --out file. No network. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _coverage import CoverageError, lookup, read_coverage  # noqa: E402
from _diff import DiffError, FileChange, parse_diff  # noqa: E402

MAX_SCORE = 10

# RS-01 keywords by category, matched as whole tokens (a trailing plural "s" is allowed).
RS01_KEYWORDS = {
    "money": ("payment", "wallet", "ledger"),
    "auth": ("auth", "role", "permission", "password", "token"),
    "pii": ("kyc", "email", "phone"),
}

DOC_EXTENSIONS = (".md", ".markdown", ".rst", ".txt", ".adoc")

# Source files whose absence from a coverage report means "not covered" (RS-03).
CODE_EXTENSIONS = (
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go", ".java", ".kt",
    ".rb", ".php", ".cs", ".rs", ".scala", ".swift",
)

# Route definitions in the four v1 languages' common frameworks (RS-02).
ROUTE_LINE = re.compile(
    r"""(
        \b(app|router|server|api|fastify|blueprint)\s*\.\s*(get|post|put|patch|delete|all|route)\s*\(
      | \b(r|e|g|mux|router|group|api|v\d)\s*\.\s*(GET|POST|PUT|PATCH|DELETE|Get|Post|Put|Patch|Delete|Handle|HandleFunc|Route)\s*\(
      | @(app|router|api|blueprint|bp)\.(get|post|put|patch|delete|route)\b
      | @(Get|Post|Put|Patch|Delete|Request)Mapping\b
      | @(GET|POST|PUT|PATCH|DELETE|Path)\b
      | \bhttp\.HandleFunc\s*\(
      | \b(path|re_path|url)\s*\(\s*r?['"]
    )""",
    re.VERBOSE,
)

# New branching (RS-04): a line that starts a branch construct.
BRANCH_LINE = re.compile(
    r"^\s*(\}\s*)?(else\s+if|elif|if|switch|case|try|match|select|catch|except|default\s*:)\b"
)
# Error handling or retry (RS-05).
ERROR_RETRY = re.compile(r"\bcatch\b|\bexcept\b|\berr\s*!=\s*nil\b|retry|retries", re.IGNORECASE)

# Function names declared on added lines, for the area's "functions" list.
FUNC_DECL = re.compile(
    r"""^\s*(?:
        (?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(?P<js>[A-Za-z_$][\w$]*)
      | (?:export\s+)?(?:const|let|var)\s+(?P<arrow>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>
      | (?:async\s+)?def\s+(?P<py>[A-Za-z_]\w*)
      | func\s+(?:\([^)]*\)\s*)?(?P<go>[A-Za-z_]\w*)
      | (?:(?:public|private|protected|static|final|synchronized|abstract)\s+)+[\w<>\[\],\s]+?\s+(?P<java>[a-zA-Z_]\w*)\s*\(
    )""",
    re.VERBOSE,
)


# ---------------------------------------------------------------- tokens


def tokens(text: str) -> set[str]:
    """Lower-case word tokens, splitting camelCase, snake_case, kebab-case and paths.

    'processPaymentWebhook' -> {'process', 'payment', 'webhook'}; 'KYC_status' -> {'kyc', 'status'}.
    """
    out: set[str] = set()
    for word in re.findall(r"[A-Za-z0-9]+", text):
        # Split before an upper-case letter that follows a lower-case letter or digit,
        # and inside runs of capitals ("HTTPServer" -> "HTTP", "Server").
        for part in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", word):
            out.add(part.lower())
    return out


def keyword_hit(toks: set[str], keyword: str) -> bool:
    return keyword in toks or keyword + "s" in toks


# ---------------------------------------------------------------- line classes


def is_comment(line: str) -> bool:
    s = line.strip()
    return (
        s.startswith("//")
        or s.startswith("#")
        or s.startswith("/*")
        or s.startswith("*/")
        or s == "*"
        or s.startswith("* ")
        or s == "--"
        or s.startswith("-- ")
        or s.startswith("<!--")
    )


def _squash(line: str) -> str:
    """The line with all whitespace removed, for move/format comparisons."""
    return re.sub(r"\s+", "", line)


def changed_code_lines(fc: FileChange) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """Added and removed lines that are real changes: not blank, not comments, and not
    simply moved or re-indented (same text, whitespace aside, on the other side)."""
    removed_pool = Counter(_squash(t) for _, t in fc.removed if t.strip() and not is_comment(t))
    added_pool = Counter(_squash(t) for _, t in fc.added if t.strip() and not is_comment(t))

    added: list[tuple[int, str]] = []
    pool = removed_pool.copy()
    for n, t in fc.added:
        if not t.strip() or is_comment(t):
            continue
        key = _squash(t)
        if pool[key] > 0:
            pool[key] -= 1  # moved or re-formatted, not a change
            continue
        added.append((n, t))

    removed: list[tuple[int, str]] = []
    pool = added_pool.copy()
    for n, t in fc.removed:
        if not t.strip() or is_comment(t):
            continue
        key = _squash(t)
        if pool[key] > 0:
            pool[key] -= 1
            continue
        removed.append((n, t))
    return added, removed


def formatting_only(fc: FileChange) -> bool:
    """True when, ignoring comments, blank lines and all whitespace, the removed code
    and the added code are the same text in the same order. Re-indenting and re-wrapping
    a call over several lines count as formatting; reordering statements does not."""
    def code(lines):
        return "".join(_squash(t) for _, t in lines if t.strip() and not is_comment(t))

    return code(fc.removed) == code(fc.added)


TEST_FILE = re.compile(
    r"""(
        _test\.go$ | \.(test|spec)\.[A-Za-z]+$ | (^|/)test_[^/]*\.py$ | _test\.py$ | (^|/)conftest\.py$
      | (Test|Tests|IT)\.(java|kt)$ | _spec\.rb$
    )""",
    re.VERBOSE,
)
TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs"}


def is_test_file(path: str) -> bool:
    """Test code is not an area to plan tests for; it is listed under test_files instead."""
    p = path.replace("\\", "/")
    parts = p.split("/")[:-1]
    return bool(TEST_FILE.search(p)) or any(d in TEST_DIRS for d in parts) or "/src/test/" in "/" + p


def is_doc_file(path: str) -> bool:
    p = path.replace("\\", "/")
    return p.lower().endswith(DOC_EXTENSIONS) or p.startswith("docs/") or "/docs/" in p


# ---------------------------------------------------------------- signals


def rs01_keywords(fc: FileChange, added, removed) -> dict[str, list[str]]:
    """{category: [keywords that matched]} for RS-01, so the plan can show why it fired."""
    toks = tokens(fc.path)
    for _, t in added + removed:
        toks |= tokens(t)
    hits = {cat: [w for w in words if keyword_hit(toks, w)] for cat, words in RS01_KEYWORDS.items()}
    return {cat: words for cat, words in hits.items() if words}


def rs02(fc: FileChange, added, removed) -> bool:
    p = fc.path.replace("\\", "/").lower()
    base = os.path.basename(p)
    if "migrations/" in p or p.startswith("migrations") or "/migrate/" in p or p.endswith(".sql"):
        return True
    if base.startswith("schema.") or base.startswith(("openapi.", "swagger.")):
        return True
    return any(ROUTE_LINE.search(t) for _, t in added + removed)


def functions(fc: FileChange) -> list[str]:
    names: list[str] = []
    for _, t in [(0, h) for h in fc.hunk_headers] + fc.added:
        m = FUNC_DECL.match(t)
        if m:
            name = next((v for v in m.groupdict().values() if v), None)
            if name and name not in ("if", "for", "while", "switch", "return", "new"):
                names.append(name)
    seen: list[str] = []
    for n in names:
        if n not in seen:
            seen.append(n)
    return seen


def git_churn(repo: str) -> Counter | None:
    """How often each path changed in the last 90 days, or None without git history."""
    try:
        out = subprocess.run(
            ["git", "-C", repo, "log", "--since=90.days", "--format=", "--name-only"],
            capture_output=True, text=True, check=True, timeout=60,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return Counter(line.strip() for line in out.splitlines() if line.strip())


def score_area(fc: FileChange, coverage, churn: Counter | None) -> dict:
    added, removed = changed_code_lines(fc)
    area = {
        "path": fc.path,
        "change": "deleted" if fc.is_deleted else "added" if fc.is_new else "modified",
        "functions": functions(fc),
        "score": 0,
        "signals": [],
        "uncovered_lines": [],
    }
    # RS-07: documentation, or only comments, blank lines and whitespace changed.
    if is_doc_file(fc.path) or formatting_only(fc):
        area["signals"] = ["RS-07"]
        return area

    score = 0
    signals: list[str] = []
    keywords = rs01_keywords(fc, added, removed)
    if keywords:
        score += 3
        signals += [f"RS-01:{c}" for c in keywords]
        area["keywords"] = keywords
    if rs02(fc, added, removed):
        score += 2
        signals.append("RS-02")
    if coverage is not None and added and not fc.is_deleted:
        lines = lookup(coverage, fc.path)
        if lines is None:
            if fc.path.lower().endswith(CODE_EXTENSIONS):
                area["uncovered_lines"] = [n for n, _ in added]
        else:
            # Lines the report doesn't list are not executable (declarations, braces).
            area["uncovered_lines"] = [n for n, _ in added if lines.get(n) == 0]
        if area["uncovered_lines"]:
            score += 2
            signals.append("RS-03")
    if any(BRANCH_LINE.match(t) for _, t in added):
        score += 1
        signals.append("RS-04")
    if any(ERROR_RETRY.search(t) for _, t in added + removed):
        score += 1
        signals.append("RS-05")
    if churn is not None and churn.get(fc.path, 0) >= 5:
        score += 1
        signals.append("RS-06")

    area["score"] = min(score, MAX_SCORE)
    area["signals"] = signals
    return area


# ---------------------------------------------------------------- main


def load_diff(args) -> str:
    if args.diff:
        if args.diff == "-":
            return sys.stdin.read()
        with open(args.diff, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    try:
        return subprocess.run(
            ["git", "-C", args.repo, "diff", f"{args.base}...HEAD"],
            capture_output=True, text=True, check=True, timeout=120,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise DiffError(f"git diff {args.base}...HEAD failed in {args.repo}: {detail.strip()}") from exc


def build(diff_text: str, coverage_path: str | None, repo: str | None) -> dict:
    files = parse_diff(diff_text)
    coverage = read_coverage(coverage_path) if coverage_path else None
    churn = git_churn(repo) if repo else None

    skipped = []
    if coverage is None:
        skipped.append({"id": "RS-03", "reason": "no coverage file given; coverage was not measured"})
    if churn is None:
        reason = "no --repo given" if not repo else f"no git history readable in {repo}"
        skipped.append({"id": "RS-06", "reason": reason})

    areas, ignored, test_files = [], [], []
    for fc in files:
        if fc.is_binary:
            ignored.append({"path": fc.path, "reason": "binary file"})
            continue
        if is_test_file(fc.path) and not is_doc_file(fc.path):
            test_files.append(fc.path)
            continue
        areas.append(score_area(fc, coverage, churn))
    areas.sort(key=lambda a: (-a["score"], a["path"]))

    return {
        "areas": areas,
        "skipped_signals": skipped,
        "ignored_files": ignored,
        # Tests the diff already adds or changes: the agent reads them so it does not plan duplicates.
        "test_files": test_files,
        "no_code_changes": not test_files and all(a["signals"] == ["RS-07"] for a in areas),
        "only_tests_changed": bool(test_files) and all(a["signals"] == ["RS-07"] for a in areas),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score the regression risk of each file in a diff.")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--diff", help="unified diff or .patch file ('-' for stdin)")
    src.add_argument("--base", help="run `git diff <base>...HEAD` in --repo (default when --diff is absent: main)")
    ap.add_argument("--coverage", help="lcov, Cobertura XML or coverage.py JSON report")
    ap.add_argument("--repo", help="git checkout, for RS-06 history and --base (default: none for --diff, . for --base)")
    ap.add_argument("--out", default="risk.json", help="output path (default risk.json)")
    args = ap.parse_args(argv)

    if not args.diff:
        args.base = args.base or "main"
        args.repo = args.repo or "."
    try:
        result = build(load_diff(args), args.coverage, args.repo)
    except (OSError, DiffError, CoverageError) as exc:
        print(f"risk.py: {exc}", file=sys.stderr)
        return 2

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
        fh.write("\n")
    top = result["areas"][0] if result["areas"] else None
    if result["only_tests_changed"]:
        print(f"only test files changed ({len(result['test_files'])}) -> {args.out}")
    elif result["no_code_changes"]:
        print(f"{len(result['areas'])} file(s), no code changes -> {args.out}")
    elif top:
        print(f"{len(result['areas'])} file(s), highest risk {top['score']}/10 ({top['path']}) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
