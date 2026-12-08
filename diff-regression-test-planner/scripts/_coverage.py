"""Coverage report readers: lcov, Cobertura XML and coverage.py JSON.

Each reader returns {path: {line_number: hits}} for the executable lines the report
knows about. Paths are kept as the report wrote them; `lookup` matches them to the
diff's repo-relative paths by suffix, because reports often hold absolute paths.
Standard library only.
"""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET

Coverage = dict[str, dict[int, int]]


class CoverageError(ValueError):
    """The coverage file could not be read in any supported format."""


def _norm(path: str) -> str:
    """Forward slashes, no leading './' (but keep '.github/...' and absolute paths intact)."""
    path = path.replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def read_lcov(text: str) -> Coverage:
    cov: Coverage = {}
    current: dict[int, int] | None = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("SF:"):
            current = cov.setdefault(_norm(line[3:]), {})
        elif line.startswith("DA:") and current is not None:
            parts = line[3:].split(",")
            try:
                current[int(parts[0])] = int(parts[1])
            except (IndexError, ValueError):
                continue
        elif line == "end_of_record":
            current = None
    return cov


def read_cobertura(text: str) -> Coverage:
    root = ET.fromstring(text)
    sources = [s.text.strip() for s in root.iter("source") if s.text and s.text.strip()]
    cov: Coverage = {}
    for cls in root.iter("class"):
        filename = cls.get("filename")
        if not filename:
            continue
        # Prefer the path joined to a <source> root when one is given, so suffix
        # matching has the most path to work with.
        full = os.path.join(sources[0], filename) if sources else filename
        lines = cov.setdefault(_norm(full), {})
        for ln in cls.iter("line"):
            try:
                lines[int(ln.get("number", ""))] = int(ln.get("hits", "0"))
            except ValueError:
                continue
    return cov


def read_coverage_py_json(text: str) -> Coverage:
    data = json.loads(text)
    files = data.get("files")
    if not isinstance(files, dict):
        raise CoverageError("coverage.json has no 'files' object")
    cov: Coverage = {}
    for path, info in files.items():
        lines: dict[int, int] = {}
        for n in info.get("executed_lines", []):
            lines[int(n)] = 1
        for n in info.get("missing_lines", []):
            lines[int(n)] = 0
        cov[_norm(path)] = lines
    return cov


def read_coverage(path: str) -> Coverage:
    """Read a coverage file, choosing the format from its content."""
    with open(path, encoding="utf-8-sig") as fh:
        text = fh.read()
    head = text.lstrip()[:200]
    try:
        if head.startswith("{"):
            return read_coverage_py_json(text)
        if head.startswith("<"):
            return read_cobertura(text)
        if "SF:" in text:
            return read_lcov(text)
    except (ET.ParseError, json.JSONDecodeError, CoverageError) as exc:
        raise CoverageError(f"could not read coverage file {path}: {exc}") from exc
    raise CoverageError(f"{path} is not lcov, Cobertura XML or coverage.py JSON")


def lookup(cov: Coverage, repo_path: str) -> dict[int, int] | None:
    """Find the report entry for a repo-relative path, matching on whole path segments.

    'src/pay/refund.ts' matches '/home/ci/app/src/pay/refund.ts' and 'src/pay/refund.ts',
    but not 'src/pay/xrefund.ts'. If several entries match, the shortest one wins.
    """
    target = _norm(repo_path)
    if target in cov:
        return cov[target]
    best = None
    for path, lines in cov.items():
        if path.endswith("/" + target) and (best is None or len(path) < len(best[0])):
            best = (path, lines)
    return best[1] if best else None
