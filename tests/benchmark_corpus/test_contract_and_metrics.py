"""Offline corpus checks using a tiny upstream with one public baseline pass."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from jsonschema import Draft202012Validator

from tools.benchmark_corpus import corpus, evaluate


class TinyUpstream:
    def blob(self, path):
        return b'def echo(n): return n\n"""Return the argument."""\n'

    def rows(self, name):
        return b"fixture", [
            {"id": f"row{i}", "source_line": i, "args": [i], "expected": i, "origin": "upstream"}
            for i in (1, 2, 3)
        ]


class CorpusChecks(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        observations = {f"row{i}": {"original": status, "reference": "PASS"}
                        for i, status in enumerate(("PASS", "PASS", "FAIL"), 1)}
        self.task = corpus.build_task(self.root, TinyUpstream(), "echo", "dev", observations, b"license")
        self.seal()

    def seal(self):
        manifest = {"tasks": [self.task], "evaluator_sha256": corpus.digest(corpus.evaluator_identity())}
        manifest["dataset_sha256"] = corpus.digest(manifest)
        corpus.write_json(self.root / "corpus.json", manifest)

    def test_visible_pass_counts_once_even_when_candidate_breaks_only_that_case(self):
        calls = []

        class Runtime:
            profile = {}

            def observe(self, source, function, args):
                calls.append(args[0])
                return {"state": "RETURN", "value": 0 if args == [1] else args[0]}

        score = evaluate.evaluate_candidate(self.root, self.task["task_id"], b"candidate", Runtime())
        self.assertEqual(calls, [1, 2, 3])
        self.assertEqual(score["checks"], {"visible": {"row1": "FAIL"}, "regression": {"row2": "PASS"},
                                           "hidden": {"row3": "PASS"}})
        self.assertFalse(score["task_success"])
        self.assertEqual((score["baseline_passed"], score["regressed"]), (2, 1))
        self.assertEqual(self.task["counts"]["baseline_passed"], 2)

    def test_podman_rejects_missing_visible_baseline_pass_before_grading(self):
        class Drift(evaluate.PodmanRuntime):
            def __init__(self):
                self.profile = {}
                self.verified_baselines = set()

            def observe(self, source, function, args):
                return {"state": "RETURN", "value": 2}

        runtime = Drift()
        score = evaluate.evaluate_candidate(self.root, self.task["task_id"], b"candidate", runtime)
        self.assertEqual(score["status"], "INFRA_FAILURE")
        self.assertIsNone(score["regressed"])
        self.assertFalse(runtime.verified_baselines)

    def test_public_failure_and_unused_passing_probe_do_not_count_as_healthy(self):
        oracle = evaluate.load_oracle(self.root, self.task)
        oracle["baseline_observations"]["row1"]["original"] = "FAIL"
        oracle["baseline_observations"]["edge"] = {"original": "PASS", "reference": "PASS"}
        self.assertEqual(corpus.baseline_pass_ids(oracle), {"row2"})

    def test_audit_rejects_omitted_visible_pass_in_manifest(self):
        self.task["counts"]["baseline_passed"] = 1
        self.seal()
        with self.assertRaisesRegex(ValueError, "baseline pass count"):
            evaluate.audit_corpus(self.root)

    def test_contract_is_a_pinned_product_task_with_local_runner_limits(self):
        raw = (self.root / self.task["contract_path"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), self.task["contract_sha256"])
        schema = Path(__file__).resolve().parents[2] / "contracts/product-task-contract/1.0/schema.json"
        contract = json.loads(raw)
        Draft202012Validator(json.loads(schema.read_bytes())).validate(contract)
        self.assertEqual(contract["task_id"], self.task["task_id"])
        self.assertEqual(contract["repository"]["snapshot_commit"], corpus.COMMIT)
        self.assertEqual(contract["budget"], {
            "max_runtime_seconds": 360, "max_repair_attempts": 2, "max_tool_calls": 12,
            "max_shell_commands": 6, "max_model_cost_usd": 0,
        })
        self.assertEqual(evaluate.audit_corpus(self.root)["verified_tasks"], 1)

    def test_audit_rejects_changed_contract_even_if_resealed(self):
        path = self.root / self.task["contract_path"]
        contract = json.loads(path.read_bytes())
        path.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "contract hash"):
            evaluate.audit_corpus(self.root)
        for field, value in (("schema_version", 1), ("task_id", "wrong"), ("budget", {})):
            with self.subTest(field=field):
                altered = {**contract, field: value}
                corpus.write_json(path, altered)
                self.task["contract_sha256"] = corpus.digest(altered)
                self.seal()
                with self.assertRaisesRegex(ValueError, "contract"):
                    evaluate.audit_corpus(self.root)
