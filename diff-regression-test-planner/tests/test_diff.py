import unittest

from tests import _util  # noqa: F401  (puts scripts/ on sys.path)
from _diff import DiffError, parse_diff


class ParseDiffTest(unittest.TestCase):
    def test_added_and_removed_line_numbers(self):
        diff = (
            "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n"
            "@@ -10,3 +10,4 @@ def pay(amount):\n"
            " a = 1\n-b = 2\n+b = 3\n+c = 4\n d = 5\n"
        )
        [f] = parse_diff(diff)
        self.assertEqual(f.path, "x.py")
        self.assertEqual(f.removed, [(11, "b = 2")])
        self.assertEqual(f.added, [(11, "b = 3"), (12, "c = 4")])
        self.assertEqual(f.hunk_headers, ["def pay(amount):"])

    def test_removed_sql_comment_is_not_a_file_header(self):
        # "--- old" inside a hunk is a removed "-- old" line, not the next file.
        diff = (
            "diff --git a/m.sql b/m.sql\n--- a/m.sql\n+++ b/m.sql\n"
            "@@ -1,2 +1,2 @@\n--- old comment\n+-- new comment\n SELECT 1;\n"
        )
        [f] = parse_diff(diff)
        self.assertEqual(f.removed, [(1, "-- old comment")])
        self.assertEqual(f.added, [(1, "-- new comment")])

    def test_new_deleted_renamed_and_binary(self):
        diff = (
            "diff --git a/new.py b/new.py\nnew file mode 100644\n--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+x = 1\n"
            "diff --git a/old.py b/old.py\ndeleted file mode 100644\n--- a/old.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-y = 2\n"
            "diff --git a/a.py b/b.py\nsimilarity index 100%\nrename from a.py\nrename to b.py\n"
            "diff --git a/logo.png b/logo.png\nBinary files a/logo.png and b/logo.png differ\n"
        )
        new, old, ren, binary = parse_diff(diff)
        self.assertTrue(new.is_new)
        self.assertEqual(new.path, "new.py")
        self.assertTrue(old.is_deleted)
        self.assertEqual(old.path, "old.py")
        self.assertEqual((ren.old_path, ren.new_path), ("a.py", "b.py"))
        self.assertTrue(binary.is_binary)

    def test_plain_unified_diff_without_git_headers(self):
        diff = (
            "--- a/one.txt\t2026-12-01\n+++ b/one.txt\t2026-12-02\n@@ -1 +1 @@\n-a\n+b\n"
            "--- a/two.txt\n+++ b/two.txt\n@@ -1 +1 @@\n-c\n+d\n"
        )
        one, two = parse_diff(diff)
        self.assertEqual((one.path, two.path), ("one.txt", "two.txt"))
        self.assertEqual(two.added, [(1, "d")])

    def test_no_newline_marker_is_ignored(self):
        diff = "diff --git a/f b/f\n--- a/f\n+++ b/f\n@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+b\n"
        [f] = parse_diff(diff)
        self.assertEqual(f.added, [(1, "b")])

    def test_not_a_diff(self):
        with self.assertRaises(DiffError):
            parse_diff("hello world\n")


if __name__ == "__main__":
    unittest.main()
