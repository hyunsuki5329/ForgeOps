import io
from pathlib import Path
import tempfile
import unittest


class CheckEntryPointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.suite = self.root / "tests" / "example"
        self.suite.mkdir(parents=True)
        self.output = io.StringIO()

    def run_checks(self):
        from tools.check import run_checks
        return run_checks(self.root, ("example",), self.output)

    def test_missing_registered_group_fails_with_group_name(self):
        self.suite.rmdir()
        self.assertNotEqual(self.run_checks(), 0)
        self.assertIn("missing: example", self.output.getvalue())

    def test_empty_group_fails_with_group_name(self):
        self.assertNotEqual(self.run_checks(), 0)
        self.assertIn("empty: example", self.output.getvalue())

    def test_real_group_runs_and_new_groups_are_included(self):
        (self.suite / "test_add.py").write_text("def test_add(): assert 2 + 2 == 4\n")
        self.assertEqual(self.run_checks(), 0)
        self.assertIn("example: 1 collected", self.output.getvalue())
        extra = self.root / "tests" / "unexpected"
        extra.mkdir()
        (extra / "test_new.py").write_text("def test_new(): assert False\n")
        self.assertNotEqual(self.run_checks(), 0)
        self.assertIn("unexpected: 1 collected", self.output.getvalue())
