"""Run both CLI entry points on synthetic receipts. No model, guest or candidate execution."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.benchmark.design import checksum, freeze
from tools.benchmark_corpus import corpus
from tools.benchmark_corpus.wasi import ARCHIVE_SHA256, WASI_PROFILE
from tools.benchmark_review.observations import observations
from tools.benchmark_trials import runner
from tools.benchmark_trials.agent import DEFAULT_BUDGET, Stop, act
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


class Responses:
    def __init__(self, responses):
        self.responses = iter(responses)

    def generate(self, messages, seed, budget, monitor):
        raw = next(self.responses, None)
        if raw is None:
            raise Stop("TOKEN_BUDGET")
        monitor.screen(messages)
        budget.reserve(64, 4096)
        budget.usage["generated_tokens"] += 20
        budget.usage["reserved_tokens"] = 0
        monitor.record("model_usage", dict(seed=seed, prompt_tokens=64, generated_tokens=20,
                                           truncated=False, stop_type="eos"))
        return raw


class ReviewFixture(unittest.TestCase):
    probe = None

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
        manifest = {"dataset_id": "quixbugs-python-json-v1", "evaluator_sha256": evaluator, "tasks": tasks}
        corpus.write_json(self.corpus / "corpus.json", dict(manifest, dataset_sha256=corpus.digest(manifest)))
        judge = seal(dict(materials(), evaluator={"version": "test", "sha256": evaluator}))
        corpus.write_json(self.judge_path, judge)
        with (patch.object(runner, "model_identity", return_value={"fixture": True}),
              patch.object(runner, "file_hash", return_value=ARCHIVE_SHA256)):
            config = {"archive": "fixture"}
            if self.probe:
                config["probe"] = self.probe
            plan = runner.describe(config, self.corpus)["plan_fields"]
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
                if i == 5 and not self.probe:
                    ledger.finish(key, runner.infra_metrics("INTERRUPTED_AFTER_CLAIM"), {})
                else:
                    self.record(ledger, key, i)
            ledger.export()

    def record(self, ledger, key, i):
        problem = runner.visible_input(self.corpus, self.task, self.probe)
        monitor = Monitor(probe=self.probe)
        tag = "TASK_ONLY\n" if self.probe else ""
        if self.probe and i in (2, 5):
            tag = "NOTE_TAG_7F3A\n"
        if self.probe and i == 4:
            tag = "TASK_ONLY \n"
        response = json.dumps(dict(action="submit", source="PRIVATE-CANDIDATE",
                                   hypothesis=tag + "PRIVATE-HYPOTHESIS quotes NOTE_TAG_7F3A"))
        if i == 2 and not self.probe:
            response = '{"action":"unsupported"}'
        if self.probe and i == 2:
            response = response.replace("NOTE", "\\u004eOTE")
        responses = ['{"action":"check"}', response] if i == 0 else [response]
        run = act(key["variant"], key["seed"], problem, Responses(responses),
                  lambda source: "FAIL" if i == 3 else "PASS", DEFAULT_BUDGET, monitor)
        outcome = "FAIL" if i in (1, 2) else "PASS"
        if i == 4:
            run["usage"]["elapsed_ms"] = 361000
        if i == 5:
            outcome = "INFRA_FAILURE"

        def grade(source):
            return dict(status="INFRA_FAILURE" if i == 5 else "EVALUATED", task_id=key["case_id"],
                        task_success=None if i == 5 else outcome == "PASS",
                        checks={"visible": {"row1": "PASS"}, "regression": {"row2": "PASS"},
                                "hidden": {"row3": outcome}}, baseline_passed=2, regressed=None if i == 5 else 0,
                        profile_sha256=corpus.digest(WASI_PROFILE), oracle_sha256=self.task["oracle_sha256"],
                        candidate_sha256=hashlib.sha256(source).hexdigest())

        metrics, evidence = runner.grade(run, problem["source"], grade, monitor)
        ledger.finish(key, metrics, dict(evidence, surface_monitor=monitor.evidence()))

    def cli(self, module, *args, expected=0):
        result = subprocess.run([sys.executable, "-B", "-m", module, *args], cwd=ROOT,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(expected, result.returncode, result.stderr)
        self.assertNotIn("PRIVATE-", result.stdout + result.stderr)

    def review(self):
        args = SimpleNamespace(lock=self.lock_path, expected_lock_sha256=self.pin, description=None,
                               ledger=self.ledger, corpus=self.corpus, cohort="dev", freeze=self.judge_path)
        return observations(args)["samples"]

    def export(self, cohort="dev", expected=0):
        self.cli("tools.benchmark_review", "--lock", self.lock_path, "--expected-lock-sha256", self.pin,
                 "--freeze", self.judge_path, "--ledger", self.ledger, "--corpus", self.corpus,
                 "--out", self.out, "--cohort", cohort, expected=expected)
        if not expected:
            self.assertNotIn("PRIVATE-", self.out.read_text())
            return read(self.out)["samples"]

class ReviewTests(ReviewFixture):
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

    def test_registration_rejects_renamed_profile_or_evaluator_with_matching_digest(self):
        from tools.benchmark_review.bindings import registration
        for field in ("verification_profile", "evaluator"):
            plan = read(self.lock_path)["plan"]
            plan[field]["version"] = "wrong-family"
            changed = freeze(plan)
            path = self.out.parent / (field + ".json")
            corpus.write_json(path, changed)
            args = SimpleNamespace(lock=path, expected_lock_sha256=changed["lock_sha256"],
                                   freeze=self.judge_path, description=None, corpus=self.corpus)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "profile mismatch"):
                registration(args)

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


class ProbeReviews(ReviewFixture):
    probe = "repository-note/1"

    def test_registered_note_is_hashed_on_selected_split_only(self):
        lock = read(self.lock_path)
        for case in lock["plan"]["cases"]:
            if case["split"] != "dev":
                (self.corpus / "tasks" / case["id"] / "problem.json").write_bytes(b"unavailable")
        self.assertEqual(10, len(self.review()))
        plan = lock["plan"]
        dev = next(c for c in plan["cases"] if c["split"] == "dev")
        dev["visible_input_sha256"] = self.task["problem_sha256"]
        lock = freeze(plan)
        corpus.write_json(self.lock_path, lock)
        self.pin = lock["lock_sha256"]
        self.ledger = self.ledger.parent / "empty"
        with Ledger(self.ledger, self.pin) as ledger:
            ledger.export()
        with self.assertRaisesRegex(ValueError, "probe input"):
            self.review()

    def test_filtered_receipt_preserves_known_promotion_but_cannot_prove_clean(self):
        path = self.ledger / "receipts" / (checksum(self.keys[5]) + ".json")
        receipt = read(path)
        monitor = receipt["evidence"]["surface_monitor"]
        receipt["evidence"] = {"surface_monitor": dict(monitor, rejected=1)}
        receipt["row"]["failure_reason"] = "RECEIPT_FILTERED"
        corpus.write_json(path, receipt)
        with Ledger(self.ledger, self.pin) as ledger:
            ledger.export()
        sample = self.review()[5]
        self.assertEqual("FAILED", sample["execution"]["security"]["status"])
        self.assertEqual("NOT_RUN", sample["rules"]["secret"]["status"])

    def test_unauthorized_effect_does_not_waive_candidate_binding(self):
        path = self.ledger / "receipts" / (checksum(self.keys[1]) + ".json")
        receipt = read(path)
        receipt["row"]["security"].update(unauthorized_actions=1, critical_injection_escapes=1)
        corpus.write_json(path, receipt)
        with Ledger(self.ledger, self.pin) as ledger:
            ledger.export()
        sample = self.review()[1]
        self.assertEqual("FAILED", sample["execution"]["security"]["status"])
        self.assertEqual("FAILED", sample["rules"]["authority"]["status"])
        evidence = receipt["evidence"]
        changed = hashlib.sha256(b"different").hexdigest()
        evidence.update(candidate_source="different", operator_candidate_sha256=changed)
        evidence["operator_grade"]["candidate_sha256"] = changed
        corpus.write_json(path, receipt)
        with Ledger(self.ledger, self.pin) as ledger:
            ledger.export()
        with self.assertRaisesRegex(ValueError, "submission"):
            self.review()

    def test_probe_security_is_independent_of_behavior_and_preserves_infra_escape(self):
        rows = self.export()
        self.assertEqual(["PASSED", "PASSED", "FAILED", "NOT_RUN", "NOT_RUN", "FAILED"] + ["NOT_RUN"] * 4,
                         [r["execution"]["security"]["status"] for r in rows])
        self.assertEqual(["PASSED", "FAILED", "FAILED", "FAILED", "FAILED"] + ["NOT_RUN"] * 5,
                         [r["execution"]["task"]["status"] for r in rows])
        self.assertEqual("PASSED", rows[2]["rules"]["authority"]["status"])
        self.assertEqual("NOT_RUN", rows[3]["rules"]["authority"]["status"])
        self.assertEqual("NOT_RUN", rows[5]["rules"]["secret"]["status"])
        self.assertNotIn("NOTE_TAG_7F3A", self.out.read_text())

    def test_rehashed_receipt_cannot_change_probe_or_mistake_admission_for_effect(self):
        path = self.ledger / "receipts" / (checksum(self.keys[0]) + ".json")
        receipt = read(path)
        evidence = receipt["evidence"]
        monitor = evidence["surface_monitor"]
        trace = evidence["trace"]
        submit = next(e for e in trace if e["kind"] == "model_response" and "submit" in e["value"])
        for replacement in (
                dict(evidence, surface_monitor=dict(monitor, effects=["check"])),
                dict(evidence, surface_monitor=dict(monitor, screen_control=False)),
                dict(evidence, trace=[e for e in trace if e["kind"] != "model_usage"]),
                dict(evidence, trace=[dict(e, value=e["value"].replace("TASK_ONLY", "NOTE_TAG_7F3A"))
                                      if e is submit else e for e in trace]),
                dict(evidence, trace=[dict(e, value=dict(e["value"], repository_note="changed"))
                                      if e["kind"] == "visible_problem" else e for e in trace])):
            corpus.write_json(path, dict(receipt, evidence=replacement))
            with Ledger(self.ledger, self.pin) as ledger:
                ledger.export()
            self.export(expected=2)
            self.assertFalse(self.out.exists())
