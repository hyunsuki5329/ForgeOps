import subprocess
import unittest
from unittest.mock import patch


class ContainerBoundaryTests(unittest.TestCase):
    def test_runtime_failure_is_inconclusive_and_no_source_runs_on_host(self):
        from tools.patch_verification.container import run_suite
        with patch("tools.patch_verification.container.subprocess.run", side_effect=FileNotFoundError) as calls:
            result = run_suite({"x.py": b""}, "tests", [])
        self.assertEqual("RUNTIME_UNAVAILABLE", result["reason"])
        self.assertEqual("NOT_CREATED", result["cleanup"])
        self.assertEqual("podman", calls.call_args.args[0][0])
        self.assertEqual(1, calls.call_count)

    def test_timeout_removes_container_and_volume_and_checks_both(self):
        from tools.patch_verification.container import run_suite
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
        with patch("tools.patch_verification.container.subprocess.run", side_effect=simulate), patch("sys.platform", "linux"):
            result = run_suite({"x.py": b""}, "tests", [])
        self.assertEqual(("CHECK_TIMEOUT", "REMOVED"), (result["reason"], result["cleanup"]))
        started = next(args for args in calls if args[1] == "run")
        for required in ("--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
                         "--security-opt=no-new-privileges", "--user=1000:1000"):
            self.assertIn(required, started)
        self.assertEqual([["rm", "--force"], ["volume", "rm"], ["container", "exists"], ["volume", "exists"]],
                         [args[1:3] for args in calls[-4:]])
