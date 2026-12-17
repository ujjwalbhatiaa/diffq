"""Command-line interface for diffq."""

from __future__ import annotations

import argparse
import json
import sys

from .core import format_summary, format_table, parse_diff


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="diffq",
        description=(
            "Summarise a unified diff (git diff / diff -u): files changed, "
            "additions, deletions, hunks, renames, and binary files."
        ),
    )
    parser.add_argument(
        "file",
        nargs="?",
        help="diff file to read (default: stdin, e.g. `git diff | diffq`)",
    )
    parser.add_argument(
        "--json", action="store_true", help="emit machine-readable JSON"
    )
    parser.add_argument(
        "--table",
        action="store_true",
        help="one row per file, sorted by churn (instead of the summary)",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=5,
        metavar="N",
        help="how many largest changes to list in the summary (default: 5)",
    )
    parser.add_argument(
        "--fail-over",
        type=int,
        metavar="N",
        default=None,
        help="exit 1 if total churn exceeds N (handy as a PR-size check)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.top < 0:
        print("diffq: --top must be >= 0", file=sys.stderr)
        return 2
    try:
        if args.file:
            with open(args.file, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        else:
            text = sys.stdin.read()
    except OSError as exc:
        print(f"diffq: cannot read input: {exc}", file=sys.stderr)
        return 2

    stats = parse_diff(text)
    if args.json:
        print(json.dumps(stats.to_dict(), indent=2))
    elif args.table:
        print(format_table(stats))
    else:
        print(format_summary(stats, top=args.top))

    if args.fail_over is not None and stats.churn > args.fail_over:
        print(
            f"diffq: churn {stats.churn} exceeds limit {args.fail_over}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
