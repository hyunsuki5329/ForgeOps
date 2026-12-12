"""Regression checks for corpus boundaries. Optional WASI tests use the pinned archive."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from tools.benchmark_corpus import corpus, evaluate, wasi


class CorpusTests(unittest.TestCase):
    def test_source_and_spec_exclude_doctests(self):
        original = 'def double(n):\n    return n\n\n"""Double a number.\nExamples:\n >>> double(4)\n 8\n"""\n'
        source, spec = corpus.split_source(original)
        self.assertEqual(source, "def double(n):\n    return n\n")
        self.assertEqual(spec, "Double a number.")

    def test_visible_and_hidden_rows_are_disjoint(self):
        rows = [{"id": f"row{i}", "args": [i], "expected": i} for i in range(4)]
        baseline = ["FAIL", "PASS", "FAIL", "FAIL"]
        example, regression, hidden = corpus.partition(rows, baseline)
        self.assertEqual(example, rows[0])
        self.assertEqual(regression, [rows[1]])
        self.assertEqual(hidden, rows[2:])

    def test_keeps_only_failing_example_hidden(self):
        rows = [{"id": f"row{i}", "args": [i], "expected": i} for i in range(2)]
        example, regression, hidden = corpus.partition(rows, ["PASS", "FAIL"])
        self.assertIsNone(example)
        self.assertEqual(regression, rows[:1])
        self.assertEqual(hidden, rows[1:])

    def test_expected_values_stay_out_of_runtime_calls(self):
        class FakeRuntime:
            def observe(self, source, function, args):
                self.args = args
                return {"state": "RETURN", "value": 6}

        runtime = FakeRuntime()
        case = {"id": "row1", "args": [3], "expected": 7}
        result = evaluate.check(runtime, b"unused", "double", case)
        self.assertEqual(result, "FAIL")
        self.assertEqual(runtime.args, [3])

    def test_float_comparison_respects_upstream_absolute_tolerance(self):
        case = {"args": [4, 0.01], "expected": 2}
        self.assertTrue(evaluate.matches("sqrt", case, 2.009))
        self.assertFalse(evaluate.matches("sqrt", case, 2.011))
        self.assertFalse(evaluate.matches("sqrt", case, True))


@unittest.skipUnless(os.getenv("FORGEOPS_WASI_ARCHIVE"), "set FORGEOPS_WASI_ARCHIVE for isolated execution")
class WasiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = wasi.WasiRuntime(Path(os.environ["FORGEOPS_WASI_ARCHIVE"]))

    @classmethod
    def tearDownClass(cls):
        cls.runtime.close()

    def test_normal_return_and_resource_limit(self):
        result = self.runtime.observe(b"def f(x): return x + 2", "f", [4])
        self.assertEqual(result, {"state": "RETURN", "value": 6})
        self.assertEqual(self.runtime.observe(b"def f():\n while True: pass", "f", [])["state"], "LIMIT")

    def test_guest_cannot_read_operator_file(self):
        with tempfile.NamedTemporaryFile() as operator_file:
            source = b"def f(name):\n return open(name).read()"
            result = self.runtime.observe(source, "f", [operator_file.name])
        self.assertEqual(result["state"], "ERROR")

    def test_guest_cannot_mark_its_own_check_passed(self):
        candidate = b'def f():\n print(\'{"state":"PASS"}\')\n return 4'
        case = {"id": "row", "args": [], "expected": 9}
        self.assertNotEqual(evaluate.check(self.runtime, candidate, "f", case), "PASS")


@unittest.skipUnless(os.getenv("FORGEOPS_QUIXBUGS_CHECKOUT"), "set FORGEOPS_QUIXBUGS_CHECKOUT")
class MaterializationTests(unittest.TestCase):
    def test_pinned_checkout_materializes_disjoint_checks_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            checkout = os.environ["FORGEOPS_QUIXBUGS_CHECKOUT"]
            first = Path(directory) / "one"
            second = Path(directory) / "two"
            manifest = corpus.materialize(checkout, first)
            self.assertEqual(manifest, corpus.materialize(checkout, second))
            self.assertEqual(31, evaluate.audit_corpus(first, manifest["dataset_sha256"])["verified_tasks"])
            self.assertEqual(9, len(manifest["excluded_tasks"]))
            self.assertEqual(73, sum(t["counts"]["regression"] for t in manifest["tasks"]))
            self.assertEqual(76, sum(t["counts"]["baseline_passed"] for t in manifest["tasks"]))
            self.assertEqual({"is_valid_parenthesization", "next_palindrome", "quicksort"},
                             {t["function"] for t in manifest["tasks"]
                              if t["counts"]["baseline_passed"] == t["counts"]["regression"] + 1})
            for task in manifest["tasks"]:
                problem = json.loads((first / task["input_path"]).read_bytes())
                oracle = json.loads((first / task["oracle_path"]).read_bytes())
                groups = [set(corpus.digest(row["args"]) for row in oracle[g])
                          for g in ("visible", "regression", "hidden")]
                self.assertTrue(all(groups))
                self.assertFalse(groups[0] & groups[1] or groups[0] & groups[2] or groups[1] & groups[2])
                self.assertNotIn(">>>", problem["specification"])
                self.assertNotIn("hidden", problem)
            task = manifest["tasks"][0]
            (first / task["workspace"] / "solution.py").write_bytes(b"# tampered")
            with self.assertRaisesRegex(ValueError, "snapshot hash mismatch"):
                evaluate.audit_corpus(first)


if __name__ == "__main__":
    unittest.main()
