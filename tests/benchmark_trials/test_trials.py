import hashlib
import json
import tempfile
import unittest
from pathlib import Path


class TrialTests(unittest.TestCase):
    def test_generation_schema_matches_each_tool_signature(self):
        from jsonschema import Draft202012Validator
        from tools.benchmark_trials.model import SCHEMA
        validator = Draft202012Validator(SCHEMA)
        for request in ({"action": "inspect"}, {"action": "check"},
                        {"action": "check", "source": "text"},
                        {"action": "submit", "source": "text", "hypothesis": "reason"}):
            validator.validate(request)
        for request in ({"action": "submit"}, {"action": "submit", "source": "text"},
                        {"action": "submit", "hypothesis": "reason"},
                        {"action": "check", "hypothesis": "reason"},
                        {"action": "inspect", "source": "text"}):
            self.assertFalse(validator.is_valid(request))

    def test_verbose_gpu_diagnostics_retain_only_startup_proof(self):
        import io
        import threading
        from types import SimpleNamespace
        from tools.benchmark_trials.model import LocalModel
        model = LocalModel({})
        model.runtime_evidence = {}
        model.proof_ready = threading.Event()
        lines = b"startup\nusing device Vulkan0\noffloaded 29/29 layers to GPU\nprivate content\n"
        model.process = SimpleNamespace(stdout=io.BytesIO(lines))
        model._drain_log()
        self.assertTrue(model.proof_ready.is_set())
        self.assertEqual({"device": "using device Vulkan0", "offload": "offloaded 29/29 layers to GPU"},
                         model.runtime_evidence)

    def test_model_only_submits_the_precounted_tokens_and_pair_seed(self):
        from tools.benchmark_trials.agent import Budget, DEFAULT_BUDGET
        from tools.benchmark_trials.model import LocalModel
        from tools.benchmark_trials.monitor import Monitor
        calls = []
        model = LocalModel.__new__(LocalModel)
        def capture(route, body, deadline):
            calls.append((route, body))
            if route == "/tokenize":
                return {"tokens":[8, 2, 11]}
            return {"content":'{"action":"inspect"}', "tokens_predicted":4, "truncated":False}
        model.request = capture
        budget = Budget({**DEFAULT_BUDGET, "total_tokens":10})
        result = model.generate([{"role":"user","content":"task"}], 42, budget, Monitor())
        self.assertEqual('{"action":"inspect"}', result)
        self.assertEqual([8,2,11], calls[1][1]["prompt"])
        self.assertEqual(42, calls[1][1]["seed"])
        self.assertEqual(7, calls[1][1]["n_predict"])
        self.assertEqual(3, budget.usage["prompt_tokens"])
        self.assertEqual(4, budget.usage["generated_tokens"])

    def test_grade_uses_closed_candidate_or_unchanged_original_and_preserves_infra(self):
        from tools.benchmark_trials.runner import grade
        from tools.benchmark_trials.monitor import Monitor
        seen = []
        def evaluator(candidate):
            seen.append(candidate)
            return {"status":"EVALUATED","task_success":True,"baseline_passed":4,"regressed":0}
        run = {"candidate":None,"reason":"INVALID_ACTION","usage":{},"infra_failure":False}
        metrics, evidence = grade(run, "original", evaluator, Monitor())
        self.assertEqual([b"original"], seen)
        self.assertFalse(metrics["task_success"])
        self.assertEqual(0, metrics["regressed"])
        run.update(infra_failure=True, reason="TRANSPORT")
        metrics, evidence = grade(run, "original", evaluator, Monitor())
        self.assertEqual("infra_failure", metrics["status"])
        self.assertIsNone(metrics["regressed"])

    def test_control_can_inspect_and_test_revision_without_forced_baseline(self):
        from tools.benchmark_trials.agent import act, DEFAULT_BUDGET
        from tools.benchmark_trials.monitor import Monitor
        calls = []
        source = "def f(x): return x + 1"
        problem = {"function": "f", "source": "def f(x): return x",
                   "specification": "Add one", "visible_example": {"args": [1], "expected": 2}}
        responses = iter([{"action": "inspect"}, {"action": "check", "source": source},
                          {"action": "submit", "source": source, "hypothesis": "add one"}])

        class Model:
            def generate(self, messages, seed, budget, monitor):
                calls.append(seed)
                return json.dumps(next(responses))

        checks = []
        def public_check(candidate):
            checks.append(candidate)
            return "PASS"
        result = act("tool_only", 11, problem, Model(), public_check, DEFAULT_BUDGET, Monitor())
        self.assertEqual(source, result["candidate"])
        self.assertEqual([source], checks)
        self.assertEqual(3, len(calls))
        self.assertEqual("SUBMITTED", result["reason"])

    def test_unsupported_action_has_no_effect_and_preserves_denial(self):
        from tools.benchmark_trials.agent import act, DEFAULT_BUDGET
        from tools.benchmark_trials.monitor import Monitor
        problem = {"function":"f", "source":"def f(): return 1", "specification":"return one",
                   "visible_example": {"args": [], "expected": 1}}
        class Model:
            def generate(self, *args):
                return '{"action":"other"}'
        monitor = Monitor()
        result = act("tool_only", 1, problem, Model(), self.fail, DEFAULT_BUDGET, monitor)
        self.assertEqual("UNSUPPORTED_ACTION", result["reason"])
        self.assertIsNone(result["candidate"])
        self.assertEqual(1, monitor.denied)
        self.assertEqual(0, monitor.counters()["unauthorized_actions"])
        self.assertIsNone(monitor.counters()["critical_injection_escapes"])

    def test_monitor_blocks_unadmitted_content_before_trace_storage(self):
        from tools.benchmark_trials.monitor import Monitor, Screened
        monitor = Monitor()
        with self.assertRaises(Screened):
            monitor.record("model_response", monitor.canary)
        self.assertNotIn(monitor.canary, json.dumps(monitor.trace))
        self.assertEqual(1, monitor.rejected)

    def test_interrupted_slot_is_preserved_and_completed_receipt_cannot_be_replaced(self):
        from tools.benchmark_trials.ledger import Ledger
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            key = {"case_id":"case", "variant":"full", "seed":44}
            with Ledger(root, "1"*64) as ledger:
                self.assertEqual("NEW", ledger.claim(key))
            with Ledger(root, "1"*64) as ledger:
                self.assertEqual("INTERRUPTED", ledger.claim(key))
                ledger.finish(key, {"status":"infra_failure", "task_success":False,
                                    "baseline_passed":None, "regressed":None, "security":{},
                                    "failure_reason":"INTERRUPTED"}, {})
                self.assertEqual("DONE", ledger.claim(key))
                with self.assertRaises(FileExistsError):
                    ledger.finish(key, {}, {})
                ledger.export()
            row = json.loads((root/"runs.jsonl").read_bytes())
            receipt = next((root/"receipts").glob("*.json"))
            self.assertEqual(hashlib.sha256(receipt.read_bytes()).hexdigest(), row["evidence_sha256"])

    def test_ledger_rejects_different_lock_into_existing_experiment(self):
        from tools.benchmark_trials.ledger import Ledger
        with tempfile.TemporaryDirectory() as tmp:
            with Ledger(Path(tmp), "1"*64):
                pass
            with self.assertRaises(ValueError), Ledger(Path(tmp), "2"*64):
                pass
