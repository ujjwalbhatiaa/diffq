import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from diffq.cli import main
from diffq.core import format_summary, format_table, parse_diff

GIT_DIFF = """\
diff --git a/src/app.py b/src/app.py
index 1234567..89abcde 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1,3 +1,4 @@
 import os
-print("old")
+print("new")
+print("extra")
 # done
@@ -10,2 +11,1 @@ def main():
-    return 1
     return 0
diff --git a/README.md b/README.md
index 1111111..2222222 100644
--- a/README.md
+++ b/README.md
@@ -1 +1 @@
-# Old title
+# New title
"""

NEW_AND_DELETED = """\
diff --git a/new.txt b/new.txt
new file mode 100644
index 0000000..e69de29
--- /dev/null
+++ b/new.txt
@@ -0,0 +1,2 @@
+hello
+world
diff --git a/gone.txt b/gone.txt
deleted file mode 100644
index e69de29..0000000
--- a/gone.txt
+++ /dev/null
@@ -1 +0,0 @@
-bye
"""

RENAME_AND_BINARY = """\
diff --git a/old_name.py b/new_name.py
similarity index 90%
rename from old_name.py
rename to new_name.py
--- a/old_name.py
+++ b/new_name.py
@@ -1 +1 @@
-x = 1
+x = 2
diff --git a/logo.png b/logo.png
index 1234567..89abcde 100644
Binary files a/logo.png and b/logo.png differ
"""

PLAIN_DIFF = """\
--- a/foo.txt\t2026-12-17 08:00:00
+++ b/foo.txt\t2026-12-17 09:00:00
@@ -1,2 +1,2 @@
 keep
-before
+after
--- /dev/null
+++ b/bar.txt
@@ -0,0 +1 @@
+brand new
"""


class ParseTests(unittest.TestCase):
    def test_git_diff_counts(self):
        stats = parse_diff(GIT_DIFF)
        self.assertEqual(len(stats.files), 2)
        self.assertEqual(stats.additions, 3)
        self.assertEqual(stats.deletions, 3)
        self.assertEqual(stats.churn, 6)
        self.assertEqual(stats.hunks, 3)

    def test_per_file_counts(self):
        stats = parse_diff(GIT_DIFF)
        app = stats.files[0]
        self.assertEqual(app.path, "src/app.py")
        self.assertEqual((app.additions, app.deletions, app.hunks), (2, 2, 2))
        self.assertEqual(app.status, "modified")

    def test_header_lines_not_counted_as_changes(self):
        # ---/+++ lines must not inflate deletions/additions.
        stats = parse_diff(GIT_DIFF)
        self.assertEqual(stats.files[1].additions, 1)
        self.assertEqual(stats.files[1].deletions, 1)

    def test_new_and_deleted_files(self):
        stats = parse_diff(NEW_AND_DELETED)
        self.assertEqual([f.status for f in stats.files], ["added", "deleted"])
        self.assertEqual(stats.files[0].additions, 2)
        self.assertIsNone(stats.files[0].old_path)
        self.assertEqual(stats.files[1].deletions, 1)
        self.assertIsNone(stats.files[1].new_path)
        self.assertEqual(stats.files[1].path, "gone.txt")

    def test_rename_detection(self):
        stats = parse_diff(RENAME_AND_BINARY)
        renamed = stats.files[0]
        self.assertEqual(renamed.status, "renamed")
        self.assertEqual(renamed.old_path, "old_name.py")
        self.assertEqual(renamed.new_path, "new_name.py")

    def test_binary_file(self):
        stats = parse_diff(RENAME_AND_BINARY)
        logo = stats.files[1]
        self.assertTrue(logo.binary)
        self.assertEqual(logo.churn, 0)
        self.assertEqual(stats.to_dict()["binary_files"], 1)

    def test_plain_diff_u(self):
        stats = parse_diff(PLAIN_DIFF)
        self.assertEqual(len(stats.files), 2)
        self.assertEqual(stats.files[0].path, "foo.txt")
        self.assertEqual((stats.files[0].additions, stats.files[0].deletions), (1, 1))
        self.assertEqual(stats.files[1].status, "added")

    def test_empty_input(self):
        stats = parse_diff("")
        self.assertEqual(stats.files, [])
        self.assertEqual(stats.churn, 0)
        self.assertIn("No file changes", format_summary(stats))

    def test_non_diff_text_ignored(self):
        stats = parse_diff("commit abc123\nAuthor: Someone\n\n    message\n")
        self.assertEqual(stats.files, [])

    def test_git_log_p_with_commit_messages(self):
        text = "commit abc\n\n    subject\n\n" + GIT_DIFF + "\ncommit def\n\n" + PLAIN_DIFF
        stats = parse_diff(text)
        self.assertEqual(len(stats.files), 4)

    def test_no_newline_marker_ignored(self):
        text = (
            "diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n"
            "@@ -1 +1 @@\n-old\n\\ No newline at end of file\n"
            "+new\n\\ No newline at end of file\n"
        )
        stats = parse_diff(text)
        self.assertEqual((stats.additions, stats.deletions), (1, 1))

    def test_mode_change(self):
        text = (
            "diff --git a/run.sh b/run.sh\nold mode 100644\nnew mode 100755\n"
        )
        stats = parse_diff(text)
        self.assertEqual(stats.files[0].mode_change, ("100644", "100755"))

    def test_largest_orders_by_churn(self):
        stats = parse_diff(GIT_DIFF + NEW_AND_DELETED)
        largest = stats.largest(3)
        self.assertEqual(largest[0].path, "src/app.py")
        # README.md and new.txt tie at churn 2; ties break by path.
        self.assertEqual([f.path for f in largest[1:]], ["README.md", "new.txt"])

    def test_to_dict_shape(self):
        data = parse_diff(GIT_DIFF).to_dict()
        self.assertEqual(data["files_changed"], 2)
        self.assertEqual(data["additions"], 3)
        self.assertEqual(data["files"][0]["status"], "modified")

    def test_summary_and_table_render(self):
        stats = parse_diff(RENAME_AND_BINARY)
        summary = format_summary(stats)
        self.assertIn("old_name.py -> new_name.py", summary)
        self.assertIn("(binary)", summary)
        table = format_table(stats)
        self.assertIn("STATUS", table)
        self.assertIn("logo.png", table)


class CliTests(unittest.TestCase):
    def run_cli(self, argv, stdin_text=""):
        out, err = io.StringIO(), io.StringIO()
        old_stdin = sys.stdin
        sys.stdin = io.StringIO(stdin_text)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(argv)
        finally:
            sys.stdin = old_stdin
        return code, out.getvalue(), err.getvalue()

    def test_cli_stdin_summary(self):
        code, out, _ = self.run_cli([], GIT_DIFF)
        self.assertEqual(code, 0)
        self.assertIn("2 file(s) changed", out)

    def test_cli_json(self):
        code, out, _ = self.run_cli(["--json"], GIT_DIFF)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["churn"], 6)

    def test_cli_table(self):
        code, out, _ = self.run_cli(["--table"], GIT_DIFF)
        self.assertEqual(code, 0)
        self.assertIn("src/app.py", out)

    def test_cli_file_argument(self):
        with tempfile.NamedTemporaryFile(
            "w", suffix=".diff", delete=False
        ) as fh:
            fh.write(GIT_DIFF)
            path = fh.name
        try:
            code, out, _ = self.run_cli([path])
        finally:
            os.unlink(path)
        self.assertEqual(code, 0)
        self.assertIn("2 file(s) changed", out)

    def test_cli_missing_file(self):
        code, _, err = self.run_cli(["/nonexistent/nope.diff"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_cli_fail_over(self):
        code, _, err = self.run_cli(["--fail-over", "5"], GIT_DIFF)
        self.assertEqual(code, 1)
        self.assertIn("exceeds limit", err)
        code, _, _ = self.run_cli(["--fail-over", "6"], GIT_DIFF)
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
