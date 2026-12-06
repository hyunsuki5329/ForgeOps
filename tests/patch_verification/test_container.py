import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class ContainerBoundaryTests(unittest.TestCase):
    def test_threaded_profile_has_an_explicit_bounded_pid_and_memory_budget(self):
        from tools.patch_verification.container import PROFILES, PIN_WORKER_CPU
        self.assertEqual(("64", "256m"), PROFILES["python-unittest"])
        self.assertEqual(("128", "512m"), PROFILES["python-unittest-threads"])
        with patch("os.sched_getaffinity", return_value={2, 4, 6}, create=True), patch(
                "os.sched_setaffinity", create=True) as set_mask:
            exec(PIN_WORKER_CPU, {})
            set_mask.assert_called_once_with(0, {2})

    def test_failed_observation_survives_a_cleanup_failure(self):
        from tools.patch_verification.__main__ import _checks
        from tools.patch_verification.workspace import VerificationInputs
        from tools.lifecycle_trace.budget import BudgetLimits, BudgetController
        from tools.lifecycle_trace.lifecycle import LifecycleRun
        runtime = [{"reason": "CHECK_EXECUTED", "cases": {"test_x": "PASS"}, "cleanup": "REMOVED"},
                   {"reason": "CHECK_EXECUTED", "cases": {"test_x": "FAIL"},
                    "cleanup": "CLEANUP_UNCONFIRMED", "cleanup_resource": "forgeops-example"}]
        report = {"checks": []}
        budget = BudgetController(BudgetLimits(1000, 1, 8, 4, 0, 0), clock_ms=lambda: 0)
        with patch("tools.patch_verification.__main__.run_suite", side_effect=runtime):
            result = _checks(VerificationInputs({}, {}, {}), "tests", report, LifecycleRun(budget))
        self.assertEqual("CLEANUP_UNCONFIRMED", result["reason"])
        failed = report["checks"][1]
        self.assertEqual("FAILED", failed["status"])
        self.assertEqual(["test_x"], failed["failed_tests"])
        self.assertEqual("forgeops-example", failed["cleanup_resource"])
        self.assertEqual(0, budget.usage.repair_attempts)
        self.assertEqual(0, budget.usage.cost_microunits)

    def test_runtime_failure_is_inconclusive_and_no_source_runs_on_host(self):
        from tools.patch_verification.container import run_suite
        from tools.patch_verification.workspace import SourceFile
        with patch("tools.patch_verification.container.subprocess.run", side_effect=FileNotFoundError) as calls:
            result = run_suite({"x.py": SourceFile(b"", False)}, "tests", [])
        self.assertEqual("RUNTIME_UNAVAILABLE", result["reason"])
        self.assertEqual("NOT_CREATED", result["cleanup"])
        self.assertEqual("podman", calls.call_args.args[0][0])
        self.assertEqual(1, calls.call_count)

    def test_timeout_removes_container_and_volume_and_checks_both(self):
        from tools.patch_verification.container import run_suite
        from tools.patch_verification.workspace import SourceFile
        calls = []
        def simulate(args, **kwargs):
            calls.append(args)
            op = args[1:]
            if op[0] == "info":
                return subprocess.CompletedProcess(args, 0, b"true\n", b"")
            if op[0] == "run":
                raise subprocess.TimeoutExpired(args, 60)
            absent = op[:2] in (["container", "exists"], ["volume", "exists"])
            return subprocess.CompletedProcess(args, int(absent), b"", b"")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("tools.patch_verification.container.subprocess.run", side_effect=simulate),
            patch("sys.platform", "linux"),
            patch("tempfile.TemporaryFile", wraps=tempfile.TemporaryFile) as captured,
        ):
            result = run_suite({"x.py": SourceFile(b"", False)}, "tests", [], scratch=Path(tmp))
            captured.assert_called_once_with(dir=Path(tmp))
        self.assertEqual(("CHECK_TIMEOUT", "REMOVED"), (result["reason"], result["cleanup"]))
        started = next(args for args in calls if args[1] == "run")
        for required in ("--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
                         "--security-opt=no-new-privileges", "--user=1000:1000"):
            self.assertIn(required, started)
        self.assertEqual([["rm", "--force"], ["volume", "rm"], ["container", "exists"], ["volume", "exists"]],
                         [args[1:3] for args in calls[-4:]])
