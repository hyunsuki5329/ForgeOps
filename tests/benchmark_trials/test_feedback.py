"""Regressions from the first paired development pilot."""
import json
import unittest
from unittest.mock import Mock

from tools.benchmark_trials.agent import Budget, DEFAULT_BUDGET, Infrastructure, SYSTEM, act
from tools.benchmark_trials.model import LocalModel
from tools.benchmark_trials.monitor import Monitor


class FeedbackTests(unittest.TestCase):
    def test_tool_directions_exclude_copyable_placeholder_values(self):
        for placeholder in ("optional whole file", "brief reasoning", '"whole Python file"'):
            self.assertNotIn(placeholder, SYSTEM)

    def test_unchanged_check_feedback_spends_no_more_guest_commands(self):
        model = Mock()
        model.generate.side_effect = [
            json.dumps({"action": "check", "source": "optional whole file"}),
            json.dumps({"action": "inspect"}),
            json.dumps({"action": "check", "source": "optional whole file"}),
            json.dumps({"action": "submit", "source": "def f(): return 2", "hypothesis": "correct return"}),
        ]
        check = Mock(side_effect=["FAIL", "ERROR", "PASS"])
        monitor = Monitor()
        run = act("full", 7, {"source": "def f(): return 1"}, model, check, DEFAULT_BUDGET, monitor)
        self.assertEqual("SUBMITTED", run["reason"])
        self.assertEqual(3, run["usage"]["commands"])
        self.assertEqual(3, check.call_count)
        self.assertTrue(any(event["kind"] == "tool_feedback" and event["value"].get("duplicate")
                            for event in monitor.trace))

    def test_repeated_failed_probe_stops_even_with_intervening_inspections(self):
        model = Mock()
        model.generate.side_effect = ['{"action":"inspect"}', '{"action":"check","source":"same"}'] * 6
        check = Mock(return_value="ERROR")
        run = act("full", 3, {"source": "original"}, model, check, DEFAULT_BUDGET, Monitor())
        self.assertEqual("NO_PROGRESS", run["reason"])
        self.assertEqual(2, check.call_count)

    def test_truncated_provider_response_is_accounted_and_cannot_be_submitted(self):
        model = LocalModel({})
        model.request = Mock(side_effect=[{"tokens": [1, 2]}, {
            "content": "partial", "tokens_predicted": 27, "truncated": True, "stop_type": "limit"}])
        budget = Budget(DEFAULT_BUDGET)
        monitor = Monitor()
        with self.assertRaisesRegex(Infrastructure, "MODEL_CONTEXT_TRUNCATED"):
            model.generate([], 3, budget, monitor)
        self.assertEqual(27, budget.usage["generated_tokens"])
        self.assertEqual(0, budget.usage["reserved_tokens"])
        self.assertTrue(monitor.trace[-1]["value"]["truncated"])
        self.assertNotIn("partial", json.dumps(monitor.trace))
