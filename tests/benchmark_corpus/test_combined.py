"""Integrity, leakage and reproducibility checks for the second frozen cohort."""
from collections import Counter
import json
import os
from pathlib import Path
import tempfile
import unittest

from tools.benchmark_corpus import combined, corpus, evaluate, humanevalpack as hep


class AdapterTests(unittest.TestCase):
    def test_committed_calibration_matches_wasi_profile_and_guest(self):
        record = json.loads(hep.pinned(corpus.HERE / "humanevalpack-baseline.json", hep.BASELINE_SHA256))
        identity = corpus.evaluator_identity()
        self.assertEqual(record["guest_sha256"], identity["source_hashes"]["guest_worker.txt"])
        self.assertEqual(record["profile"], identity["wasi_profile"])
        self.assertEqual(record["sha256"], hep.JSONL_SHA256)
        self.assertEqual(record["commit"], hep.COMMIT)
        self.assertEqual(len(record["observations"]), 164)
        self.assertEqual(sum(len(t["rows"]) for t in record["observations"].values()), 1033)

    def test_only_direct_positional_json_equality_assertions_are_admitted(self):
        task = {
            "task_id": "Python/0", "entry_point": "foo",
            "example_test": "assert foo([1]) == 3",
            "test": (
                "assert foo([1]) == 3\nassert foo(42) == 2\nassert foo(x=3) == 4\n"
                "assert foo(5) > 0\nassert foo(6) == object()\nassert foo((1,)) == 7\n"
                "assert other(9) == 7\nassert foo(__import__('sys').exit(1)) == 0"
            ),
        }
        rows = hep.literal_rows(task)
        self.assertEqual([r["id"] for r in rows], ["example_test-1", "test-2"])
        task["test"] += "\nassert foo([1]) == 4"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            hep.literal_rows(task)

    def test_all_prompt_examples_removed(self):
        for marker in ["Examples:", "for example", "Example 1:", ">>>", "foo(3) == 6"]:
            task = {"task_id": "Python/0", "entry_point": "foo",
                    "docstring": f"Double the input.\n{marker}\nfoo(3) == 6"}
            self.assertEqual(hep.specification(task), "Double the input.")

    def test_changed_input_is_rejected_before_parsing(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "humanevalpack.jsonl").write_bytes(b"untrusted")
            with self.assertRaisesRegex(ValueError, "digest"):
                hep.load(Path(temp))


@unittest.skipUnless(os.getenv("FORGEOPS_QUIXBUGS_CHECKOUT") and os.getenv("FORGEOPS_HEP_COHORT"),
                     "set FORGEOPS_QUIXBUGS_CHECKOUT and FORGEOPS_HEP_COHORT")
class CombinedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name) / "dataset"
        cls.checkout = os.environ["FORGEOPS_QUIXBUGS_CHECKOUT"]
        cls.cohort = Path(os.environ["FORGEOPS_HEP_COHORT"])
        cls.manifest = combined.materialize(cls.checkout, cls.cohort, cls.root)

    def test_reproducible_and_complete(self):
        second = combined.materialize(self.checkout, self.cohort, self.root.with_name("second"))
        self.assertEqual(self.manifest, second)
        self.assertEqual(second["dataset_sha256"], "16054f4a0fb30e683278688ab81e004e5e6bd0e0c86ae28f5e48e83483ac6151")
        self.assertEqual(evaluate.audit_corpus(self.root, second["dataset_sha256"])["verified_tasks"], 131)
        tasks = self.manifest["tasks"]
        self.assertEqual(len({t["function"] for t in tasks}), 131)
        self.assertEqual(Counter(t["split"] for t in tasks), {"dev": 5, "test": 63, "hidden": 63})
        original = {t["function"]: t["split"] for t in tasks if t["task_id"].startswith("quixbugs-")}
        self.assertEqual(original, corpus.split_assignments(original))
        self.assertEqual(len(self.manifest["excluded_tasks"]), 9 + 64)
        for task in tasks:
            problem = json.loads((self.root / task["input_path"]).read_bytes())
            oracle = evaluate.load_oracle(self.root, task)
            cases = [r for group in corpus.CHECK_GROUPS for r in oracle[group]]
            self.assertEqual(len(cases), len({corpus.digest(r["args"]) for r in cases}))
            self.assertEqual(task["counts"]["baseline_passed"], len(corpus.baseline_pass_ids(oracle)))
            self.assertTrue(all(oracle["baseline_observations"][r["id"]]["reference"] == "PASS" for r in cases))
            self.assertTrue(all(oracle["baseline_observations"][r["id"]]["original"] != "PASS"
                                for r in oracle["hidden"]))
            self.assertTrue(all(r["id"] in corpus.baseline_pass_ids(oracle) for r in oracle["regression"]))
            self.assertEqual(len(oracle["visible"]), 1)
            self.assertTrue(oracle["hidden"] and oracle["regression"])
            self.assertNotRegex(problem["specification"], r"(?i)>>>|\bexamples?\b|==>|=>")
            if task["task_id"].startswith("humanevalpack-"):
                self.assertNotIn("Add more test cases", problem["source"])
                contract = json.loads((self.root / task["contract_path"]).read_bytes())
                self.assertEqual(contract["repository"]["snapshot_commit"], hep.COMMIT)
                self.assertEqual(contract["repository"]["id"], "bigcode/humanevalpack")
                self.assertNotRegex(problem["specification"], rf"\b{task['function']}\([^)]")

    def test_dictionary_order_and_integral_float_alias(self):
        tasks = {task["task_id"]: task for task in self.manifest["tasks"]}
        order = evaluate.load_oracle(self.root, tasks["humanevalpack-python-95"])
        self.assertEqual(list(order["hidden"][0]["args"][0]), ["p", "A", "B"])
        oracle = evaluate.load_oracle(self.root, tasks["humanevalpack-python-133"])
        self.assertTrue(all(r["args"] != oracle["visible"][0]["args"] for r in oracle["hidden"]))
        self.assertEqual(oracle["excluded_upstream_rows"][0]["reason"], "equivalent-numeric-input")

    def test_resealed_assignment_drift_is_rejected(self):
        data = json.loads((self.root / "corpus.json").read_bytes())
        data["tasks"][-1]["split"] = "dev"
        del data["dataset_sha256"]
        data["dataset_sha256"] = corpus.digest(data)
        with tempfile.TemporaryDirectory() as temp:
            corpus.write_json(Path(temp) / "corpus.json", data)
            with self.assertRaisesRegex(ValueError, "cohort lock"):
                evaluate.audit_corpus(temp)

    def test_extra_agent_file_fails_audit(self):
        file = self.root / "tasks" / self.manifest["tasks"][-1]["task_id"] / "answers.json"
        file.write_bytes(b"{}")
        try:
            with self.assertRaisesRegex(ValueError, "inventory"):
                evaluate.audit_corpus(self.root)
        finally:
            file.unlink()
