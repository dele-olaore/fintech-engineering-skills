"""Unified-diff parsing shared by the test planner's scripts.

Reads the output of `git diff` (or a .patch file) into one FileChange per file:
the paths, whether it is new/deleted/binary, the function names from hunk headers,
and every added and removed line with its line number. Standard library only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# "@@ -12,7 +12,9 @@ func Debit(" -> new start 12, header "func Debit("
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")
_DIFF_GIT = re.compile(r'^diff --git "?a/(.+?)"? "?b/(.+?)"?$')


@dataclass
class FileChange:
    """Everything the diff says about one file."""

    old_path: str | None = None
    new_path: str | None = None
    is_new: bool = False
    is_deleted: bool = False
    is_binary: bool = False
    hunks: int = 0
    hunk_headers: list[str] = field(default_factory=list)
    # (line number in the new file, text) for added lines
    added: list[tuple[int, str]] = field(default_factory=list)
    # (line number in the old file, text) for removed lines
    removed: list[tuple[int, str]] = field(default_factory=list)

    @property
    def path(self) -> str:
        """The path to report: the new path, or the old one for a deleted file."""
        return self.new_path or self.old_path or ""


class DiffError(ValueError):
    """The input does not look like a unified diff."""


def _strip_prefix(raw: str) -> str | None:
    """'b/src/x.py' -> 'src/x.py'; '/dev/null' -> None. Drops a trailing tab+timestamp."""
    raw = raw.split("\t", 1)[0].strip()
    if raw.startswith('"') and raw.endswith('"'):
        raw = raw[1:-1]
    if raw == "/dev/null":
        return None
    if raw[:2] in ("a/", "b/"):
        return raw[2:]
    return raw


def parse_diff(text: str) -> list[FileChange]:
    """Parse a unified diff. Raises DiffError if no file sections are found."""
    files: list[FileChange] = []
    cur: FileChange | None = None
    old_no = new_no = 0
    # Lines still expected in the current hunk, from its header counts. A hunk ends
    # when both reach 0, so "--- x" inside a hunk (a removed "-- x" SQL comment) is
    # read as a removed line, not as the next file's header.
    old_left = new_left = 0
    in_hunk = False

    for line in text.splitlines():
        if line.startswith("diff --git "):
            cur = FileChange()
            files.append(cur)
            in_hunk = False
            m = _DIFF_GIT.match(line)
            if m:
                cur.old_path, cur.new_path = m.group(1), m.group(2)
            continue
        if line.startswith("--- ") and not in_hunk:
            # Plain `diff -u` output has no "diff --git" line: start a file here.
            if cur is None or cur.hunks:
                cur = FileChange()
                files.append(cur)
            cur.old_path = _strip_prefix(line[4:])
            if cur.old_path is None:
                cur.is_new = True
            continue
        if line.startswith("+++ ") and not in_hunk and cur is not None:
            cur.new_path = _strip_prefix(line[4:])
            if cur.new_path is None:
                cur.is_deleted = True
            continue
        if cur is None:
            continue  # preamble (commit message in a .patch from git format-patch)
        if line.startswith("new file mode"):
            cur.is_new = True
            continue
        if line.startswith("deleted file mode"):
            cur.is_deleted = True
            continue
        if line.startswith("rename from "):
            cur.old_path = line[len("rename from "):]
            continue
        if line.startswith("rename to "):
            cur.new_path = line[len("rename to "):]
            continue
        if line.startswith("Binary files ") or line.startswith("GIT binary patch"):
            cur.is_binary = True
            continue
        m = _HUNK.match(line)
        if m:
            in_hunk = True
            cur.hunks += 1
            old_no = int(m.group(1))
            new_no = int(m.group(3))
            old_left = int(m.group(2)) if m.group(2) is not None else 1
            new_left = int(m.group(4)) if m.group(4) is not None else 1
            header = m.group(5).strip()
            if header:
                cur.hunk_headers.append(header)
            continue
        if not in_hunk:
            continue
        if line.startswith("\\"):
            continue  # "\ No newline at end of file"
        if line.startswith("+"):
            cur.added.append((new_no, line[1:]))
            new_no += 1
            new_left -= 1
        elif line.startswith("-"):
            cur.removed.append((old_no, line[1:]))
            old_no += 1
            old_left -= 1
        elif line.startswith(" ") or line == "":
            old_no += 1
            new_no += 1
            old_left -= 1
            new_left -= 1
        else:
            # Anything else ends the hunk (e.g. the email signature of a .patch).
            in_hunk = False
            continue
        if old_left <= 0 and new_left <= 0:
            in_hunk = False

    if not files:
        raise DiffError("no file changes found: is this a unified diff?")
    # A deleted file in `git diff` has new_path set from the diff --git line; clear it.
    for f in files:
        if f.is_deleted:
            f.new_path = None
        if f.is_new:
            f.old_path = None
    return files
