from copy import deepcopy
import unittest

from tools.patch_verification.diagnosis import diagnose


def check(stage, cases, diagnostics=None):
    return {"check": stage, "reason": "CHECK_EXECUTED", "cases": cases,
            "diagnostics": diagnostics or {}, "cleanup": "REMOVED", "evidence_ref": "EVID-" + stage.upper()}


def report(status="FAILED", reason="EXISTING_TEST_FAILED", checks=None):
    return {"status": status, "reason": reason, "profile": "python-unittest", "base": "1" * 40,
            "base_tree": "2" * 40, "changed_tree": "3" * 40, "patch_sha256": "4" * 64,
            "last_diff": "last.diff", "trace_hash": "5" * 64, "checks": checks or [],
            "cleanup": {"git_workspace": "REMOVED"}}


class FailureDiagnosisTests(unittest.TestCase):
    def test_same_failed_check_across_attempts_has_stable_signature_and_linked_evidence(self):
        before = check("existing_before", {"tests.test_bounds": "PASS"})
        after = check("existing_after", {"tests.test_bounds": "FAIL"}, {"tests.test_bounds": {"exception": "AssertionError"}})
        first = report(checks=[before, after])
        second = deepcopy(first)
        second.update(patch_sha256="a" * 64, trace_hash="b" * 64)
        a = diagnose(first)
        b = diagnose(second, previous="attempt-0000")
        self.assertEqual("IMPLEMENTATION", a["category"])
        self.assertEqual(a["signature"], b["signature"])
        self.assertEqual(a["signal_sha256"], b["signal_sha256"])
        self.assertFalse(a["signature"] == a["signal_sha256"])
        self.assertEqual("attempt-0000", b["evidence"]["previous"])
        self.assertEqual(second["trace_hash"], b["evidence"]["trace_sha256"])
        self.assertEqual(second["patch_sha256"], b["evidence"]["diff_sha256"])
        self.assertEqual(first["base_tree"], b["evidence"]["baseline_tree"])
        self.assertEqual(["EVID-EXISTING_BEFORE","EVID-EXISTING_AFTER"], b["evidence"]["checks"])
        other = deepcopy(second)
        other["checks"][-1]["cases"] = {"tests.test_other": "FAIL"}
        self.assertNotEqual(a["signature"], diagnose(other)["signature"])

    def test_causal_stage_classifies_five_categories_without_using_prior_expected_failures(self):
        earlier = check("regression_before", {"test.issue": "FAIL"}, {"test.issue":{"exception":"AssertionError"}})
        for status, reason, checks, category in [
                ("INCONCLUSIVE","RUNTIME_UNAVAILABLE",[], "ENVIRONMENT"),
                ("INCONCLUSIVE","TEST_EXECUTION_UNAVAILABLE",
                 [earlier, check("regression_after", {"test.imports":"UNAVAILABLE"},
                                 {"test.imports":{"exception":"ModuleNotFoundError"}})], "DEPENDENCY"),
                ("INCONCLUSIVE","REGRESSION_MODULE_EMPTY",[], "TEST"),
                ("FAILED","CALL_EXPECTATION_FAILED",[earlier,check("oracle_after",{"bound":"FAIL"})], "IMPLEMENTATION"),
                ("POLICY_BLOCKED","PROTECTED_TEST_CHANGED",[], "POLICY"),
                ("BASELINE_BLOCKED","EXISTING_BASELINE_FAILED",[], "BASELINE"),
                ("INCONCLUSIVE","UNKNOWN_FUTURE_REASON",[], "UNKNOWN"),
                ("CANCELLED","USER_CANCELLED",[], "CANCELLED"),
                ("PASSED","REGRESSION_DEMONSTRATED",[], "NONE")]:
            with self.subTest(reason=reason):
                outcome=diagnose(report(status, reason, checks))
                self.assertEqual(category, outcome["category"])
                self.assertFalse(outcome["repairable"])

    def test_cleanup_evidence_blocks_further_repair_even_if_verdict_is_failed(self):
        current = report(checks=[check("existing_after", {"test.a":"FAIL"})])
        current["checks"][0]["cleanup"] = "CLEANUP_UNCONFIRMED"
        result=diagnose(current)
        self.assertEqual("ENVIRONMENT",result["category"])
        self.assertFalse(result["repairable"])
