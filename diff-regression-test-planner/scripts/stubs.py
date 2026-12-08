#!/usr/bin/env python3
"""Render failing test stubs for the agent's test cases, in the repo's own framework.

Usage:
  python scripts/stubs.py --risk risk.json --framework framework.json --cases cases.json \\
      --out-dir test-plan-stubs/ [--repo .]

cases.json (written by the agent):
  { "src/payments/refund.ts": [ {"name": "rejects a refund larger than the charge", "type": "negative"} ] }

Each stub mirrors where the test would live in the repo (from framework.json's
patterns) but is written under --out-dir only. Every test fails with
"not implemented: <case name>" through the framework's own failure call, so the
stubs run and fail; they never fail with a syntax error.

Refuses (exit 2) if --out-dir is the repo root or sits inside a test folder: stubs
must never land in the repo's real test folders. Exit codes: 0 ok, 2 bad input.
No network. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs"}
SOURCE_PREFIXES = ("src/", "lib/", "app/")
TYPES = {"unit", "integration", "negative", "edge"}


class InputError(ValueError):
    pass


# ---------------------------------------------------------------- helpers


def slug(text: str) -> str:
    """'Rejects a refund > charge!' -> 'rejects_a_refund_charge'."""
    s = re.sub(r"[^0-9a-zA-Z]+", "_", re.sub(r"['’]", "", text)).strip("_").lower()
    if not s:
        s = "case"
    if s[0].isdigit():
        s = "case_" + s
    return s[:80]


def camel(text: str, upper: bool = False) -> str:
    # Apostrophes join their word ("draft's" -> "drafts"); words keep their own
    # capitals after the first letter ("ExtractNotes" stays "ExtractNotes").
    words = [w for w in re.split(r"[^0-9a-zA-Z]+", re.sub(r"['’]", "", text)) if w]
    if not words:
        words = ["case"]
    out = words[0][:1].lower() + words[0][1:] + "".join(w[:1].upper() + w[1:] for w in words[1:])
    if upper:
        out = out[:1].upper() + out[1:]
    if out[0].isdigit():
        out = ("Case" if upper else "case") + out
    return out[:80]


def unique(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        if n in seen:
            seen[n] += 1
            out.append(f"{n}_{seen[n]}")
        else:
            seen[n] = 1
            out.append(n)
    return out


def js_str(s: str) -> str:
    """A single-quoted JS string literal."""
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ") + "'"


def dq_str(s: str) -> str:
    """A double-quoted string literal valid in Python, Go and Java."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


# ---------------------------------------------------------------- where the stub goes


def pick_framework(frameworks: list[dict], path: str) -> dict | None:
    """The framework entry whose root is the longest prefix of the area path."""
    best = None
    for fw in frameworks:
        root = fw.get("root") or "."
        if root == "." or path == root or path.startswith(root + "/"):
            if best is None or len(root) > len(best.get("root") or "."):
                best = fw
    return best


def stub_path(fw: dict, area_path: str, repo: str) -> str:
    """Repo-relative path the stub file would have if it were moved into the repo.

    If a test file already exists at that path, the stub gets a "_planned" name
    ("test_calc_planned.py", "CalcPlannedTest.java") so moving it in never
    overwrites the existing tests."""
    rel = _stub_path(fw, area_path, "")
    if os.path.exists(os.path.join(repo, rel)):
        rel = _stub_path(fw, area_path, "planned")
    return rel


def _stub_path(fw: dict, area_path: str, suffix: str) -> str:
    root = fw.get("root") or "."
    rel = area_path if root == "." else area_path[len(root) + 1:]
    d = os.path.dirname(rel) or "."
    base = os.path.basename(rel)
    name, ext = os.path.splitext(base)
    ext = ext.lstrip(".")
    subdir = d
    for p in SOURCE_PREFIXES:
        if (d + "/").startswith(p):
            subdir = d[len(p):]
            break
    pkgdir = ""
    if "src/main/java/" in rel:
        pkgdir = os.path.dirname(rel.split("src/main/java/", 1)[1])
    # Source files that are already tests are unusual, but keep the name sensible.
    js_ext = ext if ext in ("ts", "tsx", "js", "jsx", "mjs", "cjs", "mts", "cts") else "js"
    values = {
        "dir": "" if d == "." else d,
        "subdir": "" if subdir == "." else subdir,
        "pkgdir": pkgdir,
        "name": name + ("_" + suffix if suffix else ""),
        "Name": name[:1].upper() + name[1:] + suffix.capitalize(),
        "ext": js_ext,
    }
    folder = fw["test_dir_pattern"].format(**values)
    filename = fw["file_name_pattern"].format(**values)
    parts = [p for p in folder.split("/") if p and p != "."]
    out = "/".join(parts + [filename])
    return out if root == "." else f"{root}/{out}"


def check_out_dir(out_dir: str, repo: str) -> None:
    out_abs = os.path.realpath(out_dir)
    repo_abs = os.path.realpath(repo)
    if out_abs == repo_abs:
        raise InputError("--out-dir must not be the repo root: stubs would land in the real test folders")
    if out_abs.startswith(repo_abs + os.sep):
        rel_parts = os.path.relpath(out_abs, repo_abs).split(os.sep)
        if any(p in TEST_DIR_NAMES for p in rel_parts) or "src/test" in "/".join(rel_parts):
            raise InputError(f"--out-dir {out_dir} is inside a test folder; choose a folder like test-plan-stubs/")


# ---------------------------------------------------------------- renderers


def js_imports(fw: dict, repo: str) -> list[str]:
    """Copy the example test's test-framework import lines; vitest needs them if absent."""
    example = fw.get("example_test")
    lines: list[str] = []
    esm = True
    if example:
        text = read(os.path.join(repo, example))
        esm = "require(" not in text or re.search(r"^\s*import\s", text, re.M) is not None
        for line in text.splitlines():
            if re.search(r"""(from\s+|require\()\s*['"](vitest|@jest/globals|mocha|chai|node:assert|assert)['"]""", line):
                lines.append(line.rstrip())
    if not lines and fw["framework"] == "vitest":
        lines = ["import { describe, it } from 'vitest';"] if esm else ["const { describe, it } = require('vitest');"]
    return lines


def render_js(fw, area, cases, repo, stub_rel):
    out = [f"// Test stubs generated by diff-regression-test-planner for {area}."]
    out.append("// Each test fails until you implement it. Move this file into your test folder.")
    out += js_imports(fw, repo)
    out.append("")
    out.append(f"describe({js_str(area)}, () => {{")
    for c in cases:
        out.append(f"  // type: {c['type']}")
        out.append(f"  it({js_str(c['name'])}, () => {{")
        out.append(f"    throw new Error({js_str('not implemented: ' + c['name'])});")
        out.append("  });")
    out.append("});")
    return "\n".join(out) + "\n"


def render_pytest(fw, area, cases, repo, stub_rel):
    out = [f'"""Test stubs generated by diff-regression-test-planner for {area}.',
           "", 'Each test fails until you implement it. Move this file into your test folder."""', "",
           "import pytest", ""]
    for c, fn in zip(cases, unique([slug(c["name"]) for c in cases])):
        out += ["", f"def test_{fn}():", f"    # type: {c['type']}",
                f"    pytest.fail({dq_str('not implemented: ' + c['name'])})", ""]
    return "\n".join(out).rstrip() + "\n"


def render_unittest(fw, area, cases, repo, stub_rel):
    cls = camel(os.path.splitext(os.path.basename(area))[0], upper=True)
    out = [f'"""Test stubs generated by diff-regression-test-planner for {area}.',
           "", 'Each test fails until you implement it. Move this file into your test folder."""', "",
           "import unittest", "", "", f"class Test{cls}(unittest.TestCase):"]
    for c, fn in zip(cases, unique([slug(c["name"]) for c in cases])):
        out += [f"    def test_{fn}(self):", f"        # type: {c['type']}",
                f"        self.fail({dq_str('not implemented: ' + c['name'])})", ""]
    out += ["", 'if __name__ == "__main__":', "    unittest.main()"]
    return "\n".join(out) + "\n"


def go_package(area: str, repo: str) -> str:
    m = re.search(r"^\s*package\s+(\w+)", read(os.path.join(repo, area)), re.M)
    if m:
        return m.group(1)
    d = os.path.basename(os.path.dirname(area)) or "main"
    return re.sub(r"\W", "", d) or "main"


def render_go(fw, area, cases, repo, stub_rel):
    out = [f"// Test stubs generated by diff-regression-test-planner for {area}.",
           "// Each test fails until you implement it. Move this file next to the code.", "",
           f"package {go_package(area, repo)}", "", 'import "testing"']
    for c, fn in zip(cases, unique([camel(c["name"], upper=True) for c in cases])):
        out += ["", f"// type: {c['type']}", f"func Test{fn}(t *testing.T) {{",
                f"\tt.Fatal({dq_str('not implemented: ' + c['name'])})", "}"]
    return "\n".join(out) + "\n"


def java_package(area: str, repo: str) -> str | None:
    m = re.search(r"^\s*package\s+([\w.]+)\s*;", read(os.path.join(repo, area)), re.M)
    if m:
        return m.group(1)
    if "src/main/java/" in area:
        return os.path.dirname(area.split("src/main/java/", 1)[1]).replace("/", ".") or None
    return None


def render_junit5(fw, area, cases, repo, stub_rel):
    cls = os.path.splitext(os.path.basename(stub_rel))[0]  # Java: class name = file name
    pkg = java_package(area, repo)
    out = [f"// Test stubs generated by diff-regression-test-planner for {area}.",
           "// Each test fails until you implement it. Move this file into src/test/java."]
    if pkg:
        out += ["", f"package {pkg};"]
    out += ["", "import static org.junit.jupiter.api.Assertions.fail;", "",
            "import org.junit.jupiter.api.DisplayName;", "import org.junit.jupiter.api.Test;", "",
            f"class {cls} {{"]
    for c, fn in zip(cases, unique([camel(c["name"]) for c in cases])):
        out += ["", f"    // type: {c['type']}", "    @Test", f"    @DisplayName({dq_str(c['name'])})",
                f"    void {fn}() {{", f"        fail({dq_str('not implemented: ' + c['name'])});", "    }"]
    out.append("}")
    return "\n".join(out) + "\n"


RENDERERS = {
    "jest": render_js, "vitest": render_js, "mocha": render_js,
    "pytest": render_pytest, "unittest": render_unittest,
    "go": render_go, "junit5": render_junit5,
}


# ---------------------------------------------------------------- main


def load_json(path: str, what: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read {what} {path}: {exc}") from exc


def validate_cases(cases) -> dict[str, list[dict]]:
    if not isinstance(cases, dict):
        raise InputError("cases.json must be an object of {area path: [cases]}")
    for area, items in cases.items():
        if not isinstance(items, list):
            raise InputError(f"cases for {area} must be a list")
        for c in items:
            if not isinstance(c, dict) or not str(c.get("name", "")).strip():
                raise InputError(f"every case for {area} needs a non-empty 'name'")
            c["type"] = c.get("type", "unit")
            if c["type"] not in TYPES:
                raise InputError(f"case type for {area} must be one of {sorted(TYPES)}, got {c['type']!r}")
    return cases


def generate(risk: dict, frameworks, cases: dict, out_dir: str, repo: str) -> list[str]:
    if isinstance(frameworks, dict):
        frameworks = [frameworks]
    frameworks = [f for f in frameworks if f.get("framework")]
    if not frameworks:
        raise InputError("framework.json has no detected framework; stubs need one")
    known = {a["path"] for a in risk.get("areas", [])}
    written = []
    for area, items in cases.items():
        if not items:
            continue
        if area not in known:
            raise InputError(f"{area} in cases.json is not an area in risk.json")
        fw = pick_framework(frameworks, area)
        if fw is None:
            print(f"stubs.py: no framework covers {area}; skipped", file=sys.stderr)
            continue
        rel = stub_path(fw, area, repo)
        dest = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        with open(dest, "w", encoding="utf-8") as fh:
            fh.write(RENDERERS[fw["framework"]](fw, area, items, repo, rel))
        written.append(rel)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render failing test stubs for the planned cases.")
    ap.add_argument("--risk", required=True, help="risk.json from risk.py")
    ap.add_argument("--framework", required=True, help="framework.json from detect_framework.py")
    ap.add_argument("--cases", required=True, help="cases.json written by the agent")
    ap.add_argument("--out-dir", default="test-plan-stubs", help="where to write stubs (default test-plan-stubs)")
    ap.add_argument("--repo", default=".", help="the repo being planned for (default .)")
    args = ap.parse_args(argv)
    try:
        check_out_dir(args.out_dir, args.repo)
        risk = load_json(args.risk, "risk file")
        frameworks = load_json(args.framework, "framework file")
        cases = validate_cases(load_json(args.cases, "cases file"))
        written = generate(risk, frameworks, cases, args.out_dir, args.repo)
    except InputError as exc:
        print(f"stubs.py: {exc}", file=sys.stderr)
        return 2
    for rel in written:
        print(os.path.join(args.out_dir, rel))
    return 0


if __name__ == "__main__":
    sys.exit(main())
