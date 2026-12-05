import subprocess
import tempfile
from pathlib import Path
import unittest

from tools.patch_verification.local_diff import LocalPatchError, prepare_patch


class VerificationInputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q", "--template=")
        self.git("config", "core.autocrlf", "false")
        (self.repo / "tests").mkdir()
        self.write("pkg.py", "value = 1")
        self.write("tests/test_existing.py", "assert 2 > 1")
        self.git("add", ".")
        self.git("-c", "user.name=ForgeOps", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").decode().strip()

    def write(self, name, text):
        (self.repo / name).write_bytes((text + "\n").encode())

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args])

    def inputs(self, *paths):
        from tools.patch_verification.workspace import verification_inputs
        self.git("add", "--", *paths)
        diff = self.git("diff", "--cached", "--binary")
        with prepare_patch(self.repo, self.base, diff, paths) as prepared:
            return verification_inputs(prepared, "tests")

    def test_both_snapshots_and_independent_regression_have_the_exact_git_bytes(self):
        self.write("pkg.py", "value = 2")
        self.write("tests/test_issue.py", "assert 2 == 2")
        inputs = self.inputs("pkg.py", "tests/test_issue.py")
        self.assertEqual(b"value = 1\n", inputs.baseline["pkg.py"])
        self.assertEqual(b"value = 2\n", inputs.changed["pkg.py"])
        self.assertEqual(inputs.changed["tests/test_existing.py"], inputs.baseline["tests/test_existing.py"])
        self.assertNotIn("tests/test_issue.py", inputs.changed)
        self.assertEqual({"tests/test_issue.py": b"assert 2 == 2\n"}, inputs.regressions)

    def test_original_test_remains_protected_even_if_user_allows_patch_path(self):
        self.write("tests/test_existing.py", "assert True")
        with self.assertRaises(LocalPatchError) as caught:
            self.inputs("tests/test_existing.py")
        self.assertEqual(("PROTECTED_TEST_CHANGED", "tests/test_existing.py"),
                         (caught.exception.code, caught.exception.path))

    def test_new_test_support_code_cannot_change_baseline_discovery(self):
        self.write("tests/__init__.py", "value = 3")
        with self.assertRaises(LocalPatchError) as caught:
            self.inputs("tests/__init__.py")
        self.assertEqual("TEST_SUPPORT_CHANGED", caught.exception.code)
