#!/usr/bin/env python3
"""Detect the test framework(s) a repo uses and how its test files are laid out.

Usage:
  python scripts/detect_framework.py --repo . --out framework.json

Finds each project root (package.json, pyproject.toml/setup.py/requirements*.txt,
go.mod, pom.xml/build.gradle), decides its framework from the signals in SPEC 6.7,
and reads an existing test file to learn the folder and file-name pattern that stubs
should follow.

Output: one object when the repo has one root, a list when it has several (monorepo):
  {"root", "framework", "language", "test_dir_pattern", "file_name_pattern", "example_test"}

Pattern placeholders (filled in by stubs.py):
  {dir}     source file's folder, relative to the root ("src/payments")
  {subdir}  {dir} without a leading src/, lib/ or app/ ("payments")
  {pkgdir}  Java: the folder under src/main/java ("com/example/pay")
  {name}    source file name without extension ("refund");  {Name} same, capitalised
  {ext}     source file extension without the dot ("ts")

Exit codes: 0 ok (including "no framework found", reported as framework null),
2 bad input. Reads only; writes only the --out file. No network.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

SKIP_DIRS = {
    ".git", "node_modules", "vendor", "target", "build", "dist", "out", ".venv", "venv",
    "env", "__pycache__", ".tox", ".mypy_cache", ".pytest_cache", ".next", ".gradle", "coverage",
}
MAX_FILES = 50_000

JS_TEST = re.compile(r"\.(test|spec)\.(ts|tsx|js|jsx|mjs|cjs|mts|cts)$")
PY_TEST = re.compile(r"^(test_.+|.+_test)\.py$")


def walk(root: str):
    """Yield repo-relative file paths with forward slashes, skipping dependency folders."""
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for f in sorted(filenames):
            count += 1
            if count > MAX_FILES:
                return
            yield os.path.relpath(os.path.join(dirpath, f), root).replace(os.sep, "/")


def read(path: str, limit: int = 200_000) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def under(path: str, root: str) -> bool:
    return root == "." or path == root or path.startswith(root + "/")


def rel_to(path: str, root: str) -> str:
    return path if root == "." else path[len(root) + 1:]


def parent(path: str) -> str:
    d = os.path.dirname(path)
    return d or "."


# ---------------------------------------------------------------- per-language detection


def detect_js(repo: str, root: str, files: list[str]) -> str | None:
    pkg_path = os.path.join(repo, root, "package.json")
    try:
        pkg = json.loads(read(pkg_path) or "{}")
    except json.JSONDecodeError:
        pkg = {}
    deps = {}
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        if isinstance(pkg.get(key), dict):
            deps.update(pkg[key])
    names = {os.path.basename(f) for f in files if parent(f) == root}
    # A config file is the strongest signal; then dependencies, in this order.
    if any(n.startswith("vitest.config.") or n.startswith("vitest.workspace.") for n in names):
        return "vitest"
    if any(n.startswith("jest.config.") for n in names) or "jest" in pkg:
        return "jest"
    if any(n.startswith(".mocharc") for n in names):
        return "mocha"
    for fw in ("vitest", "jest", "mocha"):
        if fw in deps:
            return fw
    return None


def detect_python(repo: str, root: str, files: list[str]) -> str | None:
    top = [f for f in files if parent(f) == root]
    for f in top:
        base = os.path.basename(f)
        if base in ("pyproject.toml", "setup.cfg", "tox.ini", "setup.py", "Pipfile") or base.startswith("requirements"):
            if re.search(r"\bpytest\b", read(os.path.join(repo, f))):
                return "pytest"
        if base == "pytest.ini":
            return "pytest"
    if any(os.path.basename(f) == "conftest.py" for f in files if under(f, root)):
        return "pytest"
    for f in files:
        if under(f, root) and PY_TEST.match(os.path.basename(f)):
            if re.search(r"^\s*(import unittest|from unittest\b)", read(os.path.join(repo, f)), re.M):
                return "unittest"
    return None


def detect_java(repo: str, root: str, files: list[str]) -> str | None:
    for name in ("pom.xml", "build.gradle", "build.gradle.kts"):
        if "junit-jupiter" in read(os.path.join(repo, root, name)):
            return "junit5"
    return None


# ---------------------------------------------------------------- layout from an example test


def _js_layout(example: str, root: str) -> tuple[str, str]:
    rel = rel_to(example, root)
    m = JS_TEST.search(rel)
    kind, ext = m.group(1), m.group(2)
    name_pattern = "{name}." + kind + "." + ("{ext}" if ext in ("ts", "js") else ext)
    d = parent(rel)
    parts = d.split("/") if d != "." else []
    if "__tests__" in parts:
        return "{dir}/__tests__", name_pattern
    if parts and parts[0] in ("test", "tests", "spec", "__tests__"):
        return (parts[0] + "/{subdir}") if len(parts) > 1 else parts[0], name_pattern
    return "{dir}", name_pattern


def _py_layout(example: str, root: str) -> tuple[str, str]:
    rel = rel_to(example, root)
    base = os.path.basename(rel)
    name_pattern = "test_{name}.py" if base.startswith("test_") else "{name}_test.py"
    d = parent(rel)
    parts = d.split("/") if d != "." else []
    if parts and parts[0] in ("test", "tests"):
        return (parts[0] + "/{subdir}") if len(parts) > 1 else parts[0], name_pattern
    if "tests" in parts:  # src/pkg/tests/test_x.py: tests next to the code
        return "{dir}/tests", name_pattern
    return "{dir}", name_pattern


DEFAULT_LAYOUT = {
    "jest": ("{dir}", "{name}.test.{ext}"),
    "vitest": ("{dir}", "{name}.test.{ext}"),
    "mocha": ("test/{subdir}", "{name}.test.{ext}"),
    "pytest": ("tests", "test_{name}.py"),
    "unittest": ("tests", "test_{name}.py"),
    "go": ("{dir}", "{name}_test.go"),
    "junit5": ("src/test/java/{pkgdir}", "{Name}Test.java"),
}
LANGUAGE = {
    "jest": "javascript", "vitest": "javascript", "mocha": "javascript",
    "pytest": "python", "unittest": "python", "go": "go", "junit5": "java",
}


def find_example(framework: str, root: str, files: list[str], repo: str) -> str | None:
    """The first existing test file for this framework under the root, by path order."""
    for f in files:
        if not under(f, root):
            continue
        base = os.path.basename(f)
        if framework in ("jest", "vitest", "mocha") and JS_TEST.search(base):
            return f
        if framework == "mocha" and f.startswith(("test/", root + "/test/")) and base.endswith((".js", ".ts", ".mjs", ".cjs")):
            return f
        if framework in ("pytest", "unittest") and PY_TEST.match(base):
            return f
        if framework == "go" and base.endswith("_test.go"):
            return f
        if framework == "junit5" and "/src/test/java/" in "/" + f and base.endswith("Test.java"):
            return f
    return None


def layout(framework: str, example: str | None, root: str) -> tuple[str, str]:
    if example is None:
        return DEFAULT_LAYOUT[framework]
    if framework in ("jest", "vitest", "mocha") and JS_TEST.search(example):
        return _js_layout(example, root)
    if framework in ("pytest", "unittest"):
        return _py_layout(example, root)
    return DEFAULT_LAYOUT[framework]


# ---------------------------------------------------------------- main


def detect(repo: str) -> list[dict]:
    files = list(walk(repo))
    roots: list[tuple[str, str]] = []  # (root, language family)
    for f in files:
        base, d = os.path.basename(f), parent(f)
        if base == "package.json":
            roots.append((d, "js"))
        elif base in ("pyproject.toml", "setup.py", "setup.cfg", "pytest.ini") or (base.startswith("requirements") and base.endswith(".txt")):
            roots.append((d, "py"))
        elif base == "go.mod":
            roots.append((d, "go"))
        elif base in ("pom.xml", "build.gradle", "build.gradle.kts"):
            roots.append((d, "java"))
    # Repos with no manifest: fall back to the repo root for Python and Go test files.
    if not any(fam == "py" for _, fam in roots) and any(PY_TEST.match(os.path.basename(f)) for f in files):
        roots.append((".", "py"))
    if not any(fam == "go" for _, fam in roots) and any(f.endswith("_test.go") for f in files):
        roots.append((".", "go"))

    results, seen = [], set()
    for root, fam in sorted(set(roots)):
        if fam == "js":
            fw = detect_js(repo, root, files)
        elif fam == "py":
            fw = detect_python(repo, root, files)
        elif fam == "go":
            fw = "go"
        else:
            fw = detect_java(repo, root, files)
        if fw is None or (root, fw) in seen:
            continue
        seen.add((root, fw))
        example = find_example(fw, root, files, repo)
        test_dir, file_name = layout(fw, example, root)
        results.append({
            "root": root,
            "framework": fw,
            "language": LANGUAGE[fw],
            "test_dir_pattern": test_dir,
            "file_name_pattern": file_name,
            "example_test": example,
        })
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Detect the repo's test framework(s) and test layout.")
    ap.add_argument("--repo", default=".", help="repo to inspect (default .)")
    ap.add_argument("--out", default="framework.json", help="output path (default framework.json)")
    args = ap.parse_args(argv)
    if not os.path.isdir(args.repo):
        print(f"detect_framework.py: not a directory: {args.repo}", file=sys.stderr)
        return 2

    found = detect(args.repo)
    if not found:
        result: dict | list = {"root": ".", "framework": None, "language": None,
                               "test_dir_pattern": None, "file_name_pattern": None, "example_test": None}
    elif len(found) == 1:
        result = found[0]
    else:
        result = found
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
        fh.write("\n")
    summary = ", ".join(f"{r['framework']} ({r['root']})" for r in found) or "no test framework found"
    print(f"{summary} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
