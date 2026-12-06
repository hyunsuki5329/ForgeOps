import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


WORKER = Path(__file__).resolve().parents[2] / "tools/patch_verification/unittest_worker.py"


class WorkerTests(unittest.TestCase):
    def test_each_selected_regression_module_must_collect_a_test(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests/test_good.py").write_text("import unittest\nclass T(unittest.TestCase):\n def test_one(self): pass\n")
            (root / "tests/test_empty.py").write_text("pass\n")
            proc = subprocess.run([sys.executable, "-I", "-S", "-B", str(WORKER), "tests",
                                   "tests/test_empty.py", "tests/test_good.py"], cwd=root, capture_output=True)
            self.assertEqual(0, proc.returncode)
            self.assertEqual(["tests/test_empty.py"], json.loads(proc.stdout)["empty_modules"])
    def run_fixture(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests/test_example.py").write_text(text, encoding="utf-8")
            # Only this test's own fixed fixtures execute on the host.
            result = subprocess.run([sys.executable, "-I", "-S", "-B", str(WORKER),
                                     "tests"], cwd=root, capture_output=True)
            self.assertEqual(0, result.returncode, result.stderr)
            return json.loads(result.stdout)

    def test_assertions_skips_and_passes_are_bound_to_individual_test_ids(self):
        result = self.run_fixture("import unittest\nclass Numbers(unittest.TestCase):\n"
                                  " def test_a(self): self.assertEqual(1, 2)\n"
                                  " def test_b(self): self.skipTest('fixture')\n"
                                  " def test_c(self): print('private test output')\n")
        self.assertEqual({"test_example.Numbers.test_a": "FAIL",
                          "test_example.Numbers.test_b": "SKIP",
                          "test_example.Numbers.test_c": "PASS"}, result["cases"])
        self.assertEqual("AssertionError", result["diagnostics"]["test_example.Numbers.test_a"]["exception"])

    def test_missing_dependency_is_distinct_from_failed_assertion(self):
        result = self.run_fixture("import forgeops_absent_dependency\n")
        self.assertEqual(["UNAVAILABLE"], list(result["cases"].values()))

    def test_empty_suite_reports_zero(self):
        self.assertEqual({}, self.run_fixture("pass\n")["cases"])
