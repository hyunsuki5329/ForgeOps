import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class LocalDiffTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        self.root.mkdir()
        self.git("init", "-q", "--template=")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "ForgeOps test")
        self.files = ["prices.py", "totals.py"]
        for name in self.files:
            (self.root / name).write_bytes(b"value = 1\n")
        self.git("add", ".")
        self.git("-c", "commit.gpgsign=false", "commit", "-qm", "baseline")
        self.base = self.git("rev-parse", "HEAD").decode().strip()
        for name in self.files:
            (self.root / name).write_bytes(b"value = 2\n")
        self.patch = self.git("diff", "--binary")
        (self.root / self.files[0]).write_bytes(b"# developer's pending edit\n")
        self.index_before = self.git("ls-files", "--stage")
        self.objects_before = self.git("count-objects", "-v")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", os.fspath(self.root), *args])

    def verify_source(self):
        self.assertEqual(self.git("rev-parse", "HEAD").decode().strip(), self.base)
        self.assertEqual(self.git("ls-files", "--stage"), self.index_before)
        self.assertEqual(self.git("count-objects", "-v"), self.objects_before)
        self.assertEqual((self.root / self.files[0]).read_bytes(), b"# developer's pending edit\n")
        self.assertEqual((self.root / self.files[1]).read_bytes(), b"value = 2\n")

    def test_entire_diff_staged_against_commit_and_dirty_source_preserved(self):
        from tools.patch_verification.local_diff import prepare_patch
        with prepare_patch(self.root, self.base, self.patch, self.files) as prepared:
            self.assertEqual(prepared.base_commit, self.base)
            self.assertEqual(prepared.patch_sha256, hashlib.sha256(self.patch).hexdigest())
            self.assertEqual(prepared.paths, tuple(self.files))
            self.assertNotEqual(prepared.base_tree, prepared.changed_tree)
            private = prepared.git_dir
            for name in self.files:
                contents = subprocess.check_output(["git", "--git-dir", str(private),
                                                    "show", f"{prepared.changed_tree}:{name}"])
                self.assertEqual(contents, b"value = 2\n")
        self.assertFalse(private.exists())
        self.verify_source()

    def test_second_file_conflict_reports_path_and_leaves_source_intact(self):
        from tools.patch_verification.local_diff import LocalPatchError, prepare_patch
        first, second = self.patch.split(b"diff --git a/totals.py")
        broken = first + b"diff --git a/totals.py" + second.replace(b"-value = 1", b"-value = 8")
        with self.assertRaises(LocalPatchError) as caught:
            with prepare_patch(self.root, self.base, broken, self.files):
                self.fail("partial patch accepted")
        self.assertEqual((caught.exception.code, caught.exception.path), ("PATCH_CONFLICT", "totals.py"))
        self.verify_source()

    def test_out_of_scope_path_blocks_the_entire_patch(self):
        from tools.patch_verification.local_diff import LocalPatchError, prepare_patch
        with self.assertRaises(LocalPatchError) as caught:
            with prepare_patch(self.root, self.base, self.patch, ["prices.py"]):
                self.fail("scope violation")
        self.assertEqual((caught.exception.code, caught.exception.path),
                         ("PATCH_RESOURCE_UNAUTHORIZED", "totals.py"))
        self.verify_source()

    def test_out_of_scope_file_is_named_even_when_its_hunk_conflicts(self):
        from tools.patch_verification.local_diff import LocalPatchError, prepare_patch
        first, second = self.patch.split(b"diff --git a/totals.py")
        broken = first + b"diff --git a/totals.py" + second.replace(b"-value = 1", b"-value = 9")
        with self.assertRaises(LocalPatchError) as caught:
            with prepare_patch(self.root, self.base, broken, ["prices.py"]):
                self.fail("unapproved patch accepted")
        self.assertEqual(("PATCH_RESOURCE_UNAUTHORIZED", "totals.py"), (caught.exception.code, caught.exception.path))
        self.verify_source()
