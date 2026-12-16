"""The first candidate and public outcome must inform subsequent repairs."""
import json
import unittest
from unittest.mock import Mock

from tools.benchmark_trials.agent import act, DEFAULT_BUDGET
from tools.benchmark_trials.monitor import Monitor


def submit(value, hypothesis):
    return json.dumps({"action": "submit", "source": f"def f(x): return {value}",
                       "hypothesis": hypothesis})


class DiagnosisTests(unittest.TestCase):
    def test_initial_guess_is_not_charged_as_a_repair(self):
        model = Mock()
        model.generate.side_effect = [submit(0, "fix index"), submit(2, "adjust bounds")]
        result = act("full", 1, {"source": "def f(x): return x"}, model,
                     Mock(side_effect=["FAIL", "FAIL", "PASS"]),
                     {**DEFAULT_BUDGET, "repairs": 1}, Monitor())
        self.assertEqual("SUBMITTED", result["reason"])
        self.assertEqual(1, result["usage"]["repairs"])

    def test_visible_check_uses_the_calibrated_comparator(self):
        from tools.benchmark_trials.public import public_result
        runtime = Mock()
        runtime.observe.return_value = {"state": "RETURN", "value": 2.0001}
        result = public_result(runtime, "code", "sqrt", {"args": [4, 0.001], "expected": 2})
        self.assertEqual("PASS", result.status)
        self.assertEqual({}, result.details)
        runtime.observe.assert_called_once_with(b"code", "sqrt", [4, 0.001])
        for state in ("ERROR", "LIMIT", "INFRA_FAILURE"):
            runtime.observe.return_value = {"state": state}
            self.assertEqual(state, public_result(runtime, "code", "f", {"args": []}).status)

    def test_cannot_reuse_first_hypothesis_with_different_code(self):
        model = Mock()
        model.generate.side_effect = [submit(0, "fix index"), submit(2, " FIX  index ")]
        check = Mock(side_effect=["FAIL", "FAIL", "PASS"])
        result = act("full", 1, {"source": "def f(x): return x"}, model, check, DEFAULT_BUDGET, Monitor())
        self.assertEqual("REPEATED_HYPOTHESIS", result["reason"])
        self.assertEqual("def f(x): return 0", result["candidate"])
        self.assertEqual(0, result["usage"]["repairs"])
        self.assertEqual(2, check.call_count)

    def test_public_failure_sends_bounded_actual_value_in_both_arms(self):
        from tools.benchmark_trials.public import public_result
        for arm in ("full", "tool_only"):
            guest = Mock()
            guest.observe.return_value = {"state": "RETURN", "value": 7}
            example = {"args": [1], "expected": 2}
            def probe(source):
                return public_result(guest, source, "f", example)
            model = Mock()
            model.generate.side_effect = ['{"action":"check"}', submit(2, "fix constant"),
                                          submit(2, "second idea")]
            monitor = Monitor()
            result = act(arm, 1, {"source": "def f(x): return 7", "visible_example": example},
                         model, probe, DEFAULT_BUDGET, monitor)
            feedback = [e["value"] for e in monitor.trace if e["kind"] == "tool_feedback"]
            self.assertTrue(feedback)
            for reply in feedback:
                self.assertEqual({"actual": 7, "expected": 2}, reply["mismatch"])
            self.assertEqual(result["usage"]["commands"], guest.observe.call_count)
            self.assertEqual(2 if arm == "full" else 1, guest.observe.call_count)

    def test_guest_text_and_nested_objects_never_become_instructions(self):
        from tools.benchmark_trials.public import public_result
        runtime = Mock()
        for value in ("private guest text", ["private guest text"], {"x": 1}, 10 ** 500):
            runtime.observe.return_value = {"state": "RETURN", "value": value}
            observed = public_result(runtime, "code", "example", {"args": [], "expected": 3})
            self.assertEqual("FAIL", observed.status)
            self.assertNotIn("private guest text", json.dumps(observed.details))
            self.assertLess(len(json.dumps(observed.details)), 150)
