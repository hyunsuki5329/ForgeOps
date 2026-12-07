import json
import unittest


class OracleTests(unittest.TestCase):
    def setUp(self):
        self.spec = {"module": "prices", "function": "total", "cases": [{
            "id": "negative", "args": [3, 5], "kwargs": {}, "expected": {"return": 8, "remaining": {}}}]}

    def test_only_inputs_cross_runtime_boundary_and_verdict_is_computed_here(self):
        from tools.patch_verification.oracle import Oracle
        oracle = Oracle(json.dumps(self.spec).encode())
        request = oracle.request()
        self.assertNotIn("expected", request["cases"][0])
        wrong = {"negative": {"return": -2, "remaining": {}}}
        right = {"negative": {"return": 8, "remaining": {}}}
        self.assertEqual({"negative": "FAIL"}, oracle.grade(wrong))
        self.assertEqual({"negative": "PASS"}, oracle.grade(right))
        self.assertEqual({"negative": "UNAVAILABLE"}, oracle.grade({"negative": "PASS"}))
        self.assertEqual({"negative": "UNAVAILABLE"}, oracle.grade({}))
        self.assertEqual({"negative": "FAIL"}, oracle.grade({"negative": {"return": True, "remaining": {}}}))

    def test_policy_requires_unique_case_ids_and_project_callable(self):
        from tools.patch_verification.oracle import Oracle
        from tools.patch_verification.local_diff import LocalPatchError
        for edits in ({"function": "__getattr__"}, {"module":"../private"}, {"cases":[]},
                      {"cases": self.spec["cases"] * 2}, {"expected": True}):
            with self.subTest(edits=edits), self.assertRaises(LocalPatchError):
                Oracle(json.dumps({**self.spec, **edits}).encode())
