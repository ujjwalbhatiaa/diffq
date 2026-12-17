"""Core unified-diff parsing for diffq.

Parses the output of `git diff`, `diff -u`, and similar tools into
per-file statistics: additions, deletions, hunks, renames, creations,
deletions, mode changes, and binary files. No third-party dependencies.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_HUNK_RE = re.compile(
    r"^@@ -(?P<old_start>\d+)(?:,(?P<old_len>\d+))? "
    r"\+(?P<new_start>\d+)(?:,(?P<new_len>\d+))? @@(?P<section>.*)$"
)
_GIT_HEADER_RE = re.compile(r"^diff --git a/(?P<a>.+?) b/(?P<b>.+)$")
_INDEX_RE = re.compile(r"^index [0-9a-f]+\.\.[0-9a-f]+(?: (?P<mode>\d+))?$")


@dataclass
class FileDiff:
    """Statistics for one file inside a unified diff."""

    old_path: str | None = None
    new_path: str | None = None
    additions: int = 0
    deletions: int = 0
    hunks: int = 0
    binary: bool = False
    is_new: bool = False
    is_deleted: bool = False
    is_rename: bool = False
    mode_change: tuple[str, str] | None = None

    @property
    def path(self) -> str:
        """Display path: the new name, falling back to the old one."""
        return self.new_path or self.old_path or "(unknown)"

    @property
    def churn(self) -> int:
        """Total changed lines (additions + deletions)."""
        return self.additions + self.deletions

    @property
    def status(self) -> str:
        if self.is_new:
            return "added"
        if self.is_deleted:
            return "deleted"
        if self.is_rename:
            return "renamed"
        return "modified"

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "old_path": self.old_path,
            "new_path": self.new_path,
            "status": self.status,
            "additions": self.additions,
            "deletions": self.deletions,
            "churn": self.churn,
            "hunks": self.hunks,
            "binary": self.binary,
            "mode_change": list(self.mode_change) if self.mode_change else None,
        }


@dataclass
class DiffStats:
    """Aggregate statistics for a whole diff."""

    files: list[FileDiff] = field(default_factory=list)

    @property
    def additions(self) -> int:
        return sum(f.additions for f in self.files)

    @property
    def deletions(self) -> int:
        return sum(f.deletions for f in self.files)

    @property
    def churn(self) -> int:
        return self.additions + self.deletions

    @property
    def hunks(self) -> int:
        return sum(f.hunks for f in self.files)

    def by_status(self, status: str) -> list[FileDiff]:
        return [f for f in self.files if f.status == status]

    def largest(self, n: int = 5) -> list[FileDiff]:
        """The n files with the most churn, ties broken by path."""
        return sorted(self.files, key=lambda f: (-f.churn, f.path))[:n]

    def to_dict(self) -> dict:
        return {
            "files_changed": len(self.files),
            "additions": self.additions,
            "deletions": self.deletions,
            "churn": self.churn,
            "hunks": self.hunks,
            "binary_files": sum(1 for f in self.files if f.binary),
            "files": [f.to_dict() for f in self.files],
        }


def _clean_path(raw: str) -> str | None:
    """Normalise a ---/+++ path: strip a/ b/ prefixes, tabs, timestamps."""
    raw = raw.strip()
    # `diff -u` appends a tab + timestamp after the path.
    raw = raw.split("\t")[0].strip()
    if raw == "/dev/null":
        return None
    # Quoted paths (git quotes paths with special characters).
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1]
    for prefix in ("a/", "b/"):
        if raw.startswith(prefix):
            return raw[len(prefix):]
    return raw


def parse_diff(text: str) -> DiffStats:
    """Parse unified-diff text into DiffStats.

    Handles git diffs (with `diff --git` headers, renames, mode changes,
    binary markers) and plain `diff -u` output (---/+++ headers only).
    Lines outside any file section are ignored, so `git log -p` output
    with commit messages between diffs parses fine.
    """
    stats = DiffStats()
    current: FileDiff | None = None
    in_hunk = False
    old_mode: str | None = None

    def finish() -> None:
        nonlocal current
        if current is not None and (current.old_path or current.new_path):
            if (
                current.old_path
                and current.new_path
                and current.old_path != current.new_path
                and not current.is_new
                and not current.is_deleted
            ):
                current.is_rename = True
            stats.files.append(current)
        current = None

    for line in text.splitlines():
        git_header = _GIT_HEADER_RE.match(line)
        if git_header:
            finish()
            current = FileDiff(
                old_path=git_header.group("a"), new_path=git_header.group("b")
            )
            in_hunk = False
            old_mode = None
            continue

        if line.startswith("--- "):
            # Plain `diff -u` starts a new file here; a git diff's ---
            # line just confirms the path already set by the header.
            path = _clean_path(line[4:])
            if current is None or in_hunk or current.hunks:
                finish()
                current = FileDiff()
            current.old_path = path
            if path is None:
                current.is_new = True
            in_hunk = False
            continue

        if line.startswith("+++ ") and current is not None:
            path = _clean_path(line[4:])
            current.new_path = path
            if path is None:
                current.is_deleted = True
            continue

        if current is None:
            continue

        if line.startswith("new file mode"):
            current.is_new = True
            current.old_path = None
        elif line.startswith("deleted file mode"):
            current.is_deleted = True
            current.new_path = None
        elif line.startswith("rename from "):
            current.old_path = line[len("rename from "):].strip()
            current.is_rename = True
        elif line.startswith("rename to "):
            current.new_path = line[len("rename to "):].strip()
            current.is_rename = True
        elif line.startswith("copy from "):
            current.old_path = line[len("copy from "):].strip()
        elif line.startswith("copy to "):
            current.new_path = line[len("copy to "):].strip()
            current.is_new = True
        elif line.startswith("old mode "):
            old_mode = line[len("old mode "):].strip()
        elif line.startswith("new mode "):
            new_mode = line[len("new mode "):].strip()
            if old_mode:
                current.mode_change = (old_mode, new_mode)
        elif line.startswith("Binary files ") or line == "GIT binary patch":
            current.binary = True
        elif _HUNK_RE.match(line):
            current.hunks += 1
            in_hunk = True
        elif in_hunk:
            if line.startswith("+"):
                current.additions += 1
            elif line.startswith("-"):
                current.deletions += 1
            elif line.startswith("\\"):
                pass  # "\ No newline at end of file"
            # Context lines (leading space, or empty) count for neither.

    finish()
    return stats


def format_summary(stats: DiffStats, top: int = 5) -> str:
    """Human-readable summary, modelled on `git diff --stat` totals."""
    if not stats.files:
        return "No file changes found in diff."
    lines = [
        f"{len(stats.files)} file(s) changed, "
        f"{stats.additions} insertion(s)(+), "
        f"{stats.deletions} deletion(s)(-), "
        f"{stats.hunks} hunk(s)"
    ]
    for status in ("added", "deleted", "renamed", "modified"):
        count = len(stats.by_status(status))
        if count:
            lines.append(f"  {status}: {count}")
    binary = sum(1 for f in stats.files if f.binary)
    if binary:
        lines.append(f"  binary: {binary}")
    lines.append("")
    lines.append(f"Largest changes (top {min(top, len(stats.files))}):")
    for f in stats.largest(top):
        label = f.path
        if f.is_rename and f.old_path:
            label = f"{f.old_path} -> {f.new_path}"
        marker = " (binary)" if f.binary else ""
        lines.append(
            f"  {label}: +{f.additions} -{f.deletions} "
            f"({f.hunks} hunk(s)){marker}"
        )
    return "\n".join(lines)


def format_table(stats: DiffStats) -> str:
    """One row per file, sorted by churn descending."""
    if not stats.files:
        return "No file changes found in diff."
    rows = [
        (f.status, f.path, f"+{f.additions}", f"-{f.deletions}", str(f.hunks))
        for f in sorted(stats.files, key=lambda f: (-f.churn, f.path))
    ]
    header = ("STATUS", "PATH", "ADD", "DEL", "HUNKS")
    widths = [
        max(len(header[i]), *(len(r[i]) for r in rows)) for i in range(len(header))
    ]

    def render(row: tuple[str, ...]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()

    return "\n".join([render(header), *(render(r) for r in rows)])
