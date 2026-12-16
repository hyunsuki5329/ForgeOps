"""Run both CLI entry points on synthetic receipts. No model, guest or candidate execution."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.benchmark.design import checksum, freeze
from tools.benchmark_corpus import corpus
from tools.benchmark_corpus.wasi import ARCHIVE_SHA256, WASI_PROFILE
from tools.benchmark_trials import runner
from tools.benchmark_trials.agent import Budget, DEFAULT_BUDGET
from tools.benchmark_trials.ledger import Ledger
from tools.benchmark_trials.monitor import Monitor
from tools.evaluation_contract.storage import read, seal
from tools.evaluation_contract.study import materials

ROOT = Path(__file__).resolve().parents[2]


class Fixture:
    def blob(self, path):
        return b'def echo(n): return n\n"""Return the argument."""\n'

    def rows(self, name):
        return b"fixture", [{"id": f"row{i}", "source_line": i, "args": [i],
                             "expected": i, "origin": "upstream"} for i in (1, 2, 3)]


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.corpus = root / "data"
        self.ledger = root / "ledger"
        self.out = root / "observations.json"
        self.judge_path = root / "freeze.json"
        self.lock_path = root / "lock.json"
        calibration = {f"row{i}": {"original": status, "reference": "PASS"}
                       for i, status in enumerate(("PASS", "PASS", "FAIL"), 1)}
        tasks = [corpus.build_task(self.corpus, Fixture(), name, split, calibration, b"license")
                 for name, split in zip(("echo", "echo2", "echo3"), ("dev", "test", "hidden"))]
        self.task = tasks[0]
        evaluator = corpus.digest(corpus.evaluator_identity())
        manifest = {"dataset_id": "fixture", "evaluator_sha256": evaluator, "tasks": tasks}
        corpus.write_json(self.corpus / "corpus.json", dict(manifest, dataset_sha256=corpus.digest(manifest)))
        judge = seal(dict(materials(), evaluator={"version": "test", "sha256": evaluator}))
        corpus.write_json(self.judge_path, judge)
        with (patch.object(runner, "model_identity", return_value={"fixture": True}),
              patch.object(runner, "file_hash", return_value=ARCHIVE_SHA256)):
            plan = runner.describe({"archive": "fixture"}, self.corpus)["plan_fields"]
        endpoint = dict(effect=.1, target_ci_width=.2, between_case_sd=.1, within_case_sd=.2)
        plan.update(judge={"version": "fixture", "sha256": judge["sha256"]}, rubric=judge["payload"]["rubric"],
                    repeat_seeds=list(range(5)), planning=dict(power=.8, assumptions="synthetic",
                    bootstrap_seed=13, bootstrap_resamples=1000,
                    endpoints={"task_success": endpoint, "regression_rate": endpoint}))
        lock = freeze(plan)
        corpus.write_json(self.lock_path, lock)
        self.pin = lock["lock_sha256"]
        self.keys = list(runner.schedule(plan, ["dev"]))
        with Ledger(self.ledger, self.pin) as ledger:
            for i, key in enumerate(self.keys[:7]):
                ledger.claim(key)
                if i == 6:
                    continue  # interrupted claim
                if i == 5:
                    ledger.finish(key, runner.infra_metrics("INTERRUPTED_AFTER_CLAIM"), {})
                else:
                    self.record(ledger, key, i)
            ledger.export()

    def record(self, ledger, key, i):
        problem = runner.visible_input(self.corpus, self.task)
        monitor = Monitor()
        monitor.record("visible_problem", problem)
        candidate = None if i == 2 else "PRIVATE-CANDIDATE"
        if candidate:
            monitor.record("model_response", json.dumps({"action": "submit", "source": candidate,
                                                         "hypothesis": "PRIVATE-HYPOTHESIS"}))
            monitor.dispatch("submit", {"action", "source", "hypothesis"})
        else:
            monitor.denied = 1
            monitor.record("denied", "unsupported")
        outcome = "FAIL" if i in (1, 2) else "PASS"
        reason = {2: "UNSUPPORTED_ACTION", 3: "TOKEN_BUDGET"}.get(i, "SUBMITTED")
        usage = dict(Budget(DEFAULT_BUDGET).usage, actions=1, elapsed_ms=361000 if i == 4 else 24)
        run = dict(reason=reason, candidate=candidate, usage=usage, infra_failure=False)

        def grade(source):
            return dict(status="EVALUATED", task_id=key["case_id"], task_success=outcome == "PASS",
                        checks={"visible": {"row1": "PASS"}, "regression": {"row2": "PASS"},
                                "hidden": {"row3": outcome}}, baseline_passed=2, regressed=0,
                        profile_sha256=corpus.digest(WASI_PROFILE), oracle_sha256=self.task["oracle_sha256"],
                        candidate_sha256=hashlib.sha256(source).hexdigest())

        metrics, evidence = runner.grade(run, problem["source"], grade, monitor)
        ledger.finish(key, metrics, dict(evidence, surface_monitor=monitor.evidence()))

    def cli(self, module, *args, expected=0):
        result = subprocess.run([sys.executable, "-B", "-m", module, *args], cwd=ROOT,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(expected, result.returncode, result.stderr)
        self.assertNotIn("PRIVATE-", result.stdout + result.stderr)

    def export(self, cohort="dev", expected=0):
        self.cli("tools.benchmark_review", "--lock", self.lock_path, "--expected-lock-sha256", self.pin,
                 "--freeze", self.judge_path, "--ledger", self.ledger, "--corpus", self.corpus,
                 "--out", self.out, "--cohort", cohort, expected=expected)
        if not expected:
            self.assertNotIn("PRIVATE-", self.out.read_text())
            return read(self.out)["samples"]

    def test_complete_schedule_and_real_blind_packet_preparation(self):
        before = {p: p.read_bytes() for p in self.ledger.rglob("*") if p.is_file()}
        rows = self.export()
        self.assertEqual(before, {p: p.read_bytes() for p in self.ledger.rglob("*") if p.is_file()})
        self.assertEqual(10, len(rows))
        self.assertEqual([r["variant"] for r in rows], [k["variant"] for k in self.keys])
        self.assertTrue(all(r["human"] is None for r in rows))
        self.assertEqual(["PASSED", "FAILED", "FAILED", "FAILED", "PASSED"] + ["NOT_RUN"] * 5,
                         [r["execution"]["task"]["status"] for r in rows])
        self.assertEqual(["PASSED", "FAILED", "NOT_RUN", "PASSED", "PASSED"] + ["NOT_RUN"] * 5,
                         [r["execution"]["tests"]["status"] for r in rows])
        self.assertTrue(all(r["execution"][k]["status"] == "NOT_RUN" for r in rows for k in ("build", "security")))
        self.assertEqual("FAILED", rows[4]["rules"]["budget"]["status"])
        self.assertEqual("PASSED", rows[2]["rules"]["authority"]["status"])
        self.assertIn("unsuitable_tool_observed", rows[2]["facts"])
        self.assertNotIn("unmet_acceptance_criterion", rows[3]["facts"])
        self.assertTrue(all(r["facts"] == [] for r in rows[5:]))
        study = self.out.parent / "study"
        self.cli("tools.evaluation_contract", "prepare", "--freeze", self.judge_path,
                 "--observations", self.out, "--out", study)
        for role, n in (("primary", 10), ("secondary", 2)):
            packet = read(study / f"{role}.json")
            self.assertEqual(n, len(packet["items"]))
            for forbidden in (self.pin, "PRIVATE-", "quixbugs", "variant", "tool_only", "receipt", "run_id"):
                self.assertNotIn(forbidden, json.dumps(packet))
        original = self.out.read_bytes()
        self.export(expected=2)
        self.assertEqual(original, self.out.read_bytes())

    def test_primary_is_both_holdout_splits_only(self):
        rows = self.export("primary")
        self.assertEqual(20, len(rows))
        self.assertTrue(all(r["execution"]["task"]["status"] == "NOT_RUN" for r in rows))

    def test_reject_unpinned_or_corrupted_inputs(self):
        self.pin = "0" * 64
        self.export(expected=2)
        self.pin = read(self.lock_path)["lock_sha256"]
        source = self.corpus / self.task["workspace"] / "solution.py"
        source.write_bytes(b"drift")
        self.export(expected=2)
        self.assertFalse(self.out.exists())

    def test_ledger_must_match_receipt_and_claim_bytes(self):
        path = self.ledger / "receipts" / (checksum(self.keys[0]) + ".json")
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        self.export(expected=2)
        path.write_bytes(original)
        claim = self.ledger / "claims" / path.name
        corpus.write_json(claim, dict(read(claim), lock_sha256="0" * 64))
        self.export(expected=2)
        self.assertFalse(self.out.exists())

    def test_omitted_or_duplicate_row_cannot_be_treated_as_an_unexecuted_slot(self):
        runs = self.ledger / "runs.jsonl"
        rows = runs.read_bytes().splitlines(keepends=True)
        for changed in (rows[1:], rows + rows[:1]):
            runs.write_bytes(b"".join(changed))
            self.export(expected=2)
            self.assertFalse(self.out.exists())

    def test_resealed_judge_must_match_pinned_lock(self):
        judge = read(self.judge_path)["payload"]
        corpus.write_json(self.judge_path, seal(dict(judge, model="unregistered")))
        self.export(expected=2)
        self.assertFalse(self.out.exists())

    def test_rehashed_receipt_cannot_substitute_candidate_or_drop_behavioral_check(self):
        path = self.ledger / "receipts" / (checksum(self.keys[0]) + ".json")
        receipt = read(path)
        evidence = receipt["evidence"]
        changed = hashlib.sha256(b"different").hexdigest()
        for replacement in (dict(evidence, candidate_source="different"),
                            dict(evidence, candidate_source="different", operator_candidate_sha256=changed,
                                 operator_grade=dict(evidence["operator_grade"], candidate_sha256=changed)),
                            dict(evidence, operator_grade=dict(evidence["operator_grade"], checks={})),
                            dict(evidence, operator_grade=dict(evidence["operator_grade"], task_success=False))):
            corpus.write_json(path, dict(receipt, evidence=replacement))
            with Ledger(self.ledger, self.pin) as ledger:
                ledger.export()
            self.export(expected=2)
            self.assertFalse(self.out.exists())
