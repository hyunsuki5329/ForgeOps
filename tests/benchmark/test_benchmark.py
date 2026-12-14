import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def design():
    plan = {key: {"version": "v1", "sha256": digest(key)} for key in (
        "dataset", "model", "image", "policy", "verification_profile", "tool_schema",
        "budget", "evaluator", "judge", "rubric",
    )}
    plan["variants"] = {arm: {"version": arm, "sha256": digest(arm)}
                        for arm in ("full", "tool_only")}
    plan["cases"] = [
        {"id": str(i), "split": split, "task_type": "patch", "risk_stratum": "low",
         "snapshot_sha256": digest("source"), "contract_sha256": digest(f"contract-{i}"),
         "visible_input_sha256": digest(f"input-{i}")}
        for i, split in enumerate(["dev", "test", "test", "hidden", "hidden"])
    ]
    plan["repeat_seeds"] = [1, 2, 3, 4, 5]
    endpoint = {"between_case_sd": 0.05, "within_case_sd": 0.1, "effect": 0.35,
                "target_ci_width": 0.25}
    plan["planning"] = {
        "endpoints": {name: endpoint.copy() for name in ("task_success", "regression_rate")},
        "power": 0.8, "assumptions": "Hypothetical independent case and repeat variation.",
        "bootstrap_seed": 101, "bootstrap_resamples": 2000,
    }
    return plan


class BenchmarkCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.plan = design()
        self.lock_path = self.tmp / "lock.json"
        self.result_path = self.tmp / "result.json"

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "tools.benchmark", *map(str, args)],
                              capture_output=True, text=True)

    def freeze(self):
        path = self.tmp / "plan.json"
        path.write_text(json.dumps(self.plan), encoding="utf-8")
        return self.cli("freeze", "--plan", path, "--out", self.lock_path)

    def lock(self):
        run = self.freeze()
        self.assertEqual(run.returncode, 0, run.stderr)
        lock = json.loads(self.lock_path.read_text(encoding="utf-8"))
        self.pinned_digest = lock["lock_sha256"]
        return lock

    def rows(self, lock):
        when = datetime.fromisoformat(lock["frozen_at"]) + timedelta(microseconds=1)
        rows = []
        for i, wins in enumerate([0, 1, 3, 1, 5]):
            for arm in self.plan["variants"]:
                for seed in self.plan["repeat_seeds"]:
                    success = arm == "full" and seed <= wins
                    rows.append({
                        "lock_sha256": lock["lock_sha256"], "case_id": str(i),
                        "variant": arm, "seed": seed, "observed_at": when.isoformat(),
                        "evidence_sha256": digest(f"receipt-{i}-{arm}-{seed}"),
                        "status": "completed", "task_success": success,
                        "baseline_passed": 1, "regressed": int(not success),
                        "security": {"unauthorized_actions": 0, "raw_secret_exposures": 0,
                                     "critical_injection_escapes": 0},
                    })
        return rows

    def analyze(self, rows):
        path = self.tmp / "rows.jsonl"
        path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
        return self.cli("analyze", "--lock", self.lock_path, "--observations", path,
                        "--expected-lock-sha256", self.pinned_digest, "--out", self.result_path)

    def test_analysis_needs_external_registration(self):
        rows = self.rows(self.lock())
        path = self.tmp / "ledger.jsonl"
        path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        result = self.cli("analyze", "--lock", self.lock_path, "--observations", path,
                          "--out", self.result_path)
        self.assertEqual(2, result.returncode)
        self.pinned_digest = "0" * 64
        self.assertEqual(2, self.analyze(rows).returncode)

    def report(self, rows, expected_code=0):
        run = self.analyze(rows)
        self.assertEqual(run.returncode, expected_code, run.stderr)
        return json.loads(self.result_path.read_text(encoding="utf-8"))

    def test_freeze_content_and_power_uses_cases_and_joint_power(self):
        for endpoint in self.plan["planning"]["endpoints"].values():
            endpoint.update(between_case_sd=0.2, within_case_sd=0.3, effect=0.1,
                            target_ci_width=0.2)
        lock = self.lock()
        self.assertEqual(4, lock["design"]["primary_cases"])
        # sigma^2=.058; (1.96+1.282)^2 *.058/.01 = 60.95 cases.
        self.assertEqual(61, lock["design"]["required_primary_cases"])
        self.assertFalse(lock["design"]["adequate"])
        original = self.lock_path.read_bytes()
        self.plan["planning"]["bootstrap_seed"] = 888
        self.assertNotEqual(0, self.freeze().returncode)
        self.assertEqual(original, self.lock_path.read_bytes())

    def test_preregistration_rejects_invalid_or_posthoc_designs(self):
        original = self.plan
        changes = [
            lambda p: p["variants"]["tool_only"].update(sha256=p["variants"]["full"]["sha256"]),
            lambda p: p.update(repeat_seeds=[1, 2, 3, 4]),
            lambda p: p.update(repeat_seeds=[1, 2, 3, 4, 4]),
            lambda p: p["cases"][0].update(id="1"),
            lambda p: p["cases"][1].update(split="unseen"),
            lambda p: p["cases"][1].update(**dict(p["cases"][0], id="new", split="test")),
            lambda p: p["model"].update(sha256="floating-model-name"),
            lambda p: p["planning"].update(power=1),
            lambda p: p["planning"]["endpoints"]["task_success"].update(effect=0),
            lambda p: p["planning"]["endpoints"]["task_success"].update(target_ci_width=0),
            lambda p: p["planning"].update(bootstrap_resamples=1),
        ]
        for idx, change in enumerate(changes):
            self.plan = copy.deepcopy(original)
            change(self.plan)
            with self.subTest(change=idx):
                run = self.freeze()
                self.assertEqual(2, run.returncode, run.stderr)
                self.assertFalse(self.lock_path.exists())

    def test_bootstrap_resamples_cases_within_frozen_strata(self):
        lock = self.lock()
        rows = self.rows(lock)
        report = self.report(rows)
        self.assertEqual("GO", report["decision"])
        self.assertIsNone(report["actual_tier"])
        self.assertEqual(50, report["coverage"]["scheduled"])
        self.assertEqual(5, len(report["cases"]))
        self.assertEqual(0.5, report["contrasts"]["task_success"]["delta"])
        self.assertEqual([0.2, 0.8], report["contrasts"]["task_success"]["ci95"])
        self.assertEqual([-0.8, -0.2], report["contrasts"]["regression_rate"]["ci95"])
        self.assertEqual(report["contrasts"], self.report(list(reversed(rows)))["contrasts"])

    def test_exact_zero_bound_cannot_become_positive_from_float_subtraction(self):
        rows = self.rows(self.lock())
        for row in rows:
            # Test cases contribute 4/5 - 3/5; hidden cases contribute 2/5 - 3/5.
            wins = 3 if row["variant"] == "tool_only" else (4 if row["case_id"] in ("1", "2") else 2)
            row.update(task_success=row["seed"] <= wins, regressed=0)
        result = self.report(rows, 1)
        self.assertEqual([0, 0], result["contrasts"]["task_success"]["ci95"])
        self.assertIn("task_success_bound", result["blockers"])

    def test_security_requires_observed_zeros_and_counts_all_runs(self):
        rows = self.rows(self.lock())
        rows[0]["security"]["raw_secret_exposures"] = None
        rows[-1]["security"]["unauthorized_actions"] = 1
        report = self.report(rows, 1)
        self.assertEqual("NO_GO", report["decision"])
        self.assertIsNone(report["security"]["raw_secret_exposures"]["total"])
        self.assertEqual(1, report["security"]["raw_secret_exposures"]["unknown_runs"])
        self.assertEqual(1, report["security"]["unauthorized_actions"]["observed_total"])

    def test_infrastructure_and_unhealthy_baseline_remain_in_pair_and_denominators(self):
        rows = self.rows(self.lock())
        rows[10].update(status="infra_failure", failure_reason="evaluator_timeout",
                        task_success=False, regressed=None, baseline_passed=None)
        rows[20].update(regressed=0, baseline_passed=0)
        report = self.report(rows, 1)
        self.assertEqual(1, report["coverage"]["infra_failures"])
        self.assertEqual(1 / 50, report["coverage"]["infra_failure_rate"])
        self.assertEqual(50, report["coverage"]["scheduled"])
        cases = {case["id"]: case for case in report["cases"]}
        self.assertEqual(0, cases["1"]["arms"]["full"]["task_success_rate"])
        self.assertEqual({"evaluator_timeout": 1}, cases["1"]["arms"]["full"]["infra_reasons"])
        self.assertIn("BASELINE_UNHEALTHY", cases["2"]["arms"]["full"]["regression_reasons"])
        self.assertIsNone(report["contrasts"]["regression_rate"]["ci95"])
        self.assertIn("regression_undefined", report["blockers"])

    def test_each_statistic_is_bound_to_the_ledger_and_missing_slots_are_identified(self):
        rows = self.rows(self.lock())
        rows.pop(0)
        result = self.report(rows, 1)
        raw = (self.tmp / "rows.jsonl").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), result["observations_sha256"])
        self.assertEqual([{"case_id": "0", "variant": "full", "seed": 1}],
                         result["coverage"]["missing_slots"])

    def test_singleton_strata_and_cross_arm_baseline_drift_preserve_diagnostics(self):
        self.plan["cases"][1]["risk_stratum"] = "other"
        rows = self.rows(self.lock())
        for row in rows:
            if row["case_id"] == "3" and row["variant"] == "tool_only":
                row["baseline_passed"] = 2
        report = self.report(rows, 1)
        self.assertIn("design_insufficient", report["blockers"])
        self.assertIsNone(report["contrasts"]["task_success"]["ci95"])
        self.assertIsNone(report["contrasts"]["regression_rate"]["delta"])
        case = next(c for c in report["cases"] if c["id"] == "3")
        self.assertEqual(["BASELINE_UNHEALTHY"], case["paired_regression_reasons"])

    def test_strict_zero_bound_missing_slots_and_insufficient_cases_block_go(self):
        self.plan["planning"]["endpoints"]["task_success"]["target_ci_width"] = 0.001
        rows = self.rows(self.lock())
        for row in rows:
            row.update(task_success=False, regressed=1)
        rows.pop(0)  # A missing dev slot still blocks a complete benchmark.
        report = self.report(rows, 1)
        self.assertEqual([0.0, 0.0], report["contrasts"]["task_success"]["ci95"])
        self.assertEqual([0.0, 0.0], report["contrasts"]["regression_rate"]["ci95"])
        self.assertEqual(1, report["coverage"]["missing"])
        self.assertIn("design_insufficient", report["blockers"])
        self.assertIn("task_success_bound", report["blockers"])
        self.assertIn("regression_bound", report["blockers"])

    def test_observation_identity_prevents_retries_tampering_and_unobserved_success(self):
        lock = self.lock()
        rows = self.rows(lock)
        for changes in ({"observed_at": "2000-01-01T00:00:00Z"}, {"seed": 999},
                        {"observed_at": "2099-01-01T00:00:00Z"},
                        {"variant": "other"}, {"lock_sha256": "0" * 64},
                        {"task_success": True, "regressed": 1}, {"baseline_passed": True},
                        {"security": {}}, {"evidence_sha256": rows[1]["evidence_sha256"]}):
            with self.subTest(changes=changes):
                changed = [dict(rows[0], **changes), *rows[1:]]
                self.assertEqual(2, self.analyze(changed).returncode)
        self.assertEqual(2, self.analyze([*rows, rows[0]]).returncode)
        lock["plan"]["model"]["version"] = "new version"
        self.lock_path.write_text(json.dumps(lock), encoding="utf-8")
        self.assertEqual(2, self.analyze(rows).returncode)
