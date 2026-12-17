# diffq

A small command-line tool that summarises a unified diff — the output of
`git diff`, `git log -p`, or `diff -u` — into the numbers you actually
want before reviewing or merging: files changed, insertions, deletions,
hunks, renames, new/deleted files, mode changes, and binary files.

I built it because `git diff --stat` is great inside a repo, but I kept
getting handed raw `.diff`/`.patch` files (from reviews, CI artifacts,
and email) with no quick way to see how big a change really was, or
which files carried most of the churn.

Zero dependencies. Python 3.10+.

## Usage

Pipe a diff in:

```bash
git diff | python -m diffq
git log -p -1 | python -m diffq
diff -u old.txt new.txt | python -m diffq
```

Or pass a file:

```bash
python -m diffq changes.patch
```

Example output:

```
3 file(s) changed, 42 insertion(s)(+), 17 deletion(s)(-), 9 hunk(s)
  added: 1
  renamed: 1
  modified: 1

Largest changes (top 3):
  src/app.py: +30 -12 (5 hunk(s))
  old_name.py -> new_name.py: +2 -2 (1 hunk(s))
  notes.md: +10 -0 (3 hunk(s))
```

### Options

- `--table` — one row per file (status, path, additions, deletions,
  hunks), sorted by churn, largest first.
- `--json` — machine-readable output for scripts and CI.
- `--top N` — how many of the largest changes to list (default 5).
- `--fail-over N` — exit with status 1 if total churn (additions +
  deletions) exceeds N. Handy as a lightweight PR-size check in CI:

  ```bash
  git diff origin/main...HEAD | python -m diffq --fail-over 500
  ```

Exit codes: `0` success, `1` churn limit exceeded, `2` unreadable input.

## What it parses

- Git diffs: `diff --git` headers, renames/copies, new and deleted
  files, mode changes, `Binary files ... differ` / `GIT binary patch`.
- Plain `diff -u` output, including the tab-and-timestamp suffix on
  `---`/`+++` lines.
- `git log -p` output — commit messages between diffs are ignored.
- `\ No newline at end of file` markers (not counted as changes).

Header lines (`---`, `+++`) are never counted as deletions/additions.

## Install

```bash
pip install .
diffq --help
```

Or just run it from the repo root with `python -m diffq` — there is
nothing to install.

## Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).

By Ujjwal Bhatia.
