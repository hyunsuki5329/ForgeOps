"""Offline registration at the boundary between audited corpora and trial plans."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.benchmark_corpus.corpus import product_contract
from tools.benchmark_corpus.wasi import ARCHIVE_SHA256, WASI_PROFILE
from tools.benchmark_trials.runner import describe


class DatasetIdentityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = {"dataset_id": "quixbugs-python-json-v1", "dataset_sha256": "a" * 64,
                         "evaluator_sha256": "b" * 64, "tasks": []}
        # The real inventory lock requires all 131 tasks and the real model is multi-GB.
        self.enterContext(patch("tools.benchmark_corpus.evaluate.audit_corpus"))
        self.enterContext(patch("tools.benchmark_corpus.evaluate.load_manifest", return_value=self.manifest))
        self.enterContext(patch("tools.benchmark_trials.runner.file_hash", return_value=ARCHIVE_SHA256))
        self.model_identity = self.enterContext(patch("tools.benchmark_trials.runner.model_identity", return_value={}))
        self.add_task("quixbugs-gcd", "gcd")

    def add_task(self, task_id, name, *, profile=None, commands=6):
        task = {"task_id": task_id, "function": name, "split": "test", "task_type": "python-library-repair",
                "risk": "T0", "snapshot_sha256": hashlib.sha256(name.encode()).hexdigest()}
        problem = {"schema_version": 1, "task_id": task_id, "function": name, "title": "Fix " + name,
                   "target": "solution.py", "instruction": "Repair", "specification": "Return one",
                   "source": f"def {name}(): return 2", "visible_example": {"args": [], "expected": 1}}
        contract = product_contract(problem)
        contract["budget"]["max_shell_commands"] = commands
        if profile:
            contract["verification_policy"]["profile_id"] = profile
        for kind, data in (("problem", problem), ("contract", contract)):
            path = self.root / f"{task_id}-{kind}.json"
            raw = json.dumps(data).encode()
            path.write_bytes(raw)
            task["input_path" if kind == "problem" else "contract_path"] = path.name
            task[kind + "_sha256"] = hashlib.sha256(raw).hexdigest()
        self.manifest["tasks"].append(task)

    def describe(self):
        return describe({"archive": "local.zip"}, self.root)

    def test_quixbugs_keeps_legacy_profile_digest_and_evaluator_version(self):
        description = self.describe()
        fields = description["plan_fields"]
        self.assertEqual(fields["evaluator"], {"version": "calibrated-quixbugs-v1", "sha256": "b" * 64})
        legacy = json.dumps(["b" * 64, WASI_PROFILE, description["execution_sources"]],
                            sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(fields["verification_profile"], {"version": "quixbugs-visible-and-operator/1",
                                                          "sha256": hashlib.sha256(legacy).hexdigest()})

    def test_mixed_corpus_binds_both_profiles_even_with_shared_evaluator_bytes(self):
        legacy = self.describe()["plan_fields"]
        self.manifest["dataset_id"] = "quixbugs-humanevalpack-python-v1"
        self.add_task("humanevalpack-python-12", "longest")
        self.manifest["tasks"][-1].update(oracle_path="private-sentinel", oracle_sha256="c" * 64)
        description = self.describe()
        fields = description["plan_fields"]
        self.assertEqual(fields["evaluator"], {"version": "calibrated-quixbugs-humanevalpack-v1",
                                               "sha256": "b" * 64})
        self.assertEqual(fields["verification_profile"]["version"], "quixbugs-humanevalpack-visible-and-operator/1")
        self.assertNotEqual(fields["verification_profile"]["sha256"], legacy["verification_profile"]["sha256"])
        profiles = {"quixbugs": "quixbugs-visible-and-operator/1",
                    "humanevalpack": "humanevalpack-visible-and-operator/1"}
        inputs = ["b" * 64, WASI_PROFILE, description["execution_sources"], profiles]
        raw = json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(fields["verification_profile"]["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertNotIn("private-sentinel", json.dumps(description))
        for case, task in zip(fields["cases"], self.manifest["tasks"], strict=True):
            self.assertEqual(set(case), {"id", "split", "task_type", "risk_stratum", "contract_sha256",
                                         "snapshot_sha256", "visible_input_sha256"})
            self.assertEqual(case["contract_sha256"], task["contract_sha256"])
            self.assertEqual(case["snapshot_sha256"], task["snapshot_sha256"])
            self.assertEqual(case["visible_input_sha256"], task["problem_sha256"])

    def test_mixed_contract_profile_drift_blocks_registration(self):
        self.manifest["dataset_id"] = "quixbugs-humanevalpack-python-v1"
        self.add_task("humanevalpack-python-12", "longest", profile="quixbugs-visible-and-operator/1")
        with self.assertRaisesRegex(ValueError, "profile"):
            self.describe()

    def test_combined_profile_requires_both_task_families(self):
        self.manifest["dataset_id"] = "quixbugs-humanevalpack-python-v1"
        with self.assertRaisesRegex(ValueError, "profile"):
            self.describe()

    def test_budget_excess_blocks_description_before_registration(self):
        self.add_task("quixbugs-wrap", "wrap", commands=3)
        with self.assertRaisesRegex(ValueError, "budget"):
            self.describe()
        self.model_identity.assert_not_called()

    def test_unknown_dataset_cannot_borrow_quixbugs_identity(self):
        self.manifest["dataset_id"] = "unregistered-v1"
        with self.assertRaisesRegex(ValueError, "dataset"):
            self.describe()
