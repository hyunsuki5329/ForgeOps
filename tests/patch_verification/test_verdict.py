import unittest


class VerificationVerdictTests(unittest.TestCase):
    def compare(self, runs):
        from tools.patch_verification.verdict import compare_checks
        return compare_checks(runs)

    def test_new_regression_distinguishes_red_to_green_from_green_to_green(self):
        checks = {"existing_before": {"x": "PASS"}, "existing_after": {"x": "PASS"},
                  "regression_before": {"issue": "FAIL", "extra": "PASS"},
                  "regression_after": {"issue": "PASS", "extra": "PASS"}}
        result = self.compare(checks)
        self.assertEqual("PASSED", result["status"])
        self.assertEqual({"issue": "FAIL_TO_PASS", "extra": "PASS_TO_PASS"}, result["transitions"])
        checks["regression_before"]["issue"] = "PASS"
        self.assertEqual(("INCONCLUSIVE", "REGRESSION_NOT_DEMONSTRATED"),
                         tuple(self.compare(checks)[key] for key in ("status", "reason")))

    def test_assertion_failure_is_distinct_from_unavailable_or_incomplete_results(self):
        for before, after, expected in [
            ({"x": "PASS"}, {"x": "FAIL"}, ("FAILED", "EXISTING_TEST_FAILED")),
            ({"x": "FAIL"}, {}, ("BASELINE_BLOCKED", "EXISTING_BASELINE_FAILED")),
            ({}, {}, ("INCONCLUSIVE", "NO_TESTS_EXECUTED")),
            ({"x": "SKIP"}, {}, ("INCONCLUSIVE", "NO_TESTS_EXECUTED")),
            ({"x": "PASS"}, {"x": "SKIP"}, ("INCONCLUSIVE", "TEST_EXECUTION_CHANGED")),
            ({"x": "PASS"}, {"y": "PASS"}, ("INCONCLUSIVE", "TEST_DISCOVERY_CHANGED")),
            ({"x": "UNAVAILABLE"}, {}, ("INCONCLUSIVE", "TEST_EXECUTION_UNAVAILABLE")),
        ]:
            with self.subTest(expected=expected):
                result = self.compare({"existing_before": before, "existing_after": after})
                self.assertEqual(expected, (result["status"], result["reason"]))

    def test_new_cases_must_have_matching_identities_and_all_pass_afterwards(self):
        runs = {"existing_before": {"x": "PASS"}, "existing_after": {"x": "PASS"},
                "regression_before": {"issue": "FAIL"}, "regression_after": {"issue": "FAIL"}}
        self.assertEqual("REGRESSION_TEST_FAILED", self.compare(runs)["reason"])
        runs["regression_after"] = {"unrelated": "PASS"}
        self.assertEqual("TEST_DISCOVERY_CHANGED", self.compare(runs)["reason"])
