"""diffq — summarise unified diffs from the command line."""

from .core import DiffStats, FileDiff, format_summary, format_table, parse_diff

__version__ = "1.0.0"
__all__ = [
    "DiffStats",
    "FileDiff",
    "format_summary",
    "format_table",
    "parse_diff",
    "__version__",
]
