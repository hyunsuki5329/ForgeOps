import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.patch_verification import verify_recovery


class RecoveryGateTests(unittest.TestCase):
    def test_registered_commands_match_profile_and_workflow(self):
        root = Path(__file__).resolve().parents[2]
        profile = (root / "AGENTS.md").read_text(encoding="utf-8")
        workflow = (root / ".github/workflows/quick-check.yml").read_text(encoding="utf-8")
        step = workflow.split("  patch-demo:\n", 1)[1].split("      - name: Verify VG-016", 1)[1]
        step = step.split("      - name:", 1)[0]
        self.assertIn("FORGEOPS_LINUX_PATCH_TESTS: '1'", step)
        self.assertIn("        - id: forgeops-recovery\n          command_ids:\n"
                      "            - failure-classification\n            - bounded-repair\n", profile)
        for command in ("failure-classification", "bounded-repair"):
            argv = f"-m tools.patch_verification.verify_recovery {command}"
            self.assertIn(f"    - id: {command}\n      command: python {argv}\n"
                          '      cwd: "."\n      evidence_tier: E2\n      required: true\n', profile)
            self.assertIn(f"python {argv}\n", step)

    def test_real_classification_and_skipped_linux_recovery(self):
        for command, code in (("failure-classification", 0), ("bounded-repair", 1)):
            with self.subTest(command=command):
                result = subprocess.run(
                    [sys.executable, "-B", "-m", "tools.patch_verification.verify_recovery", command],
                    cwd=Path(__file__).resolve().parents[2], capture_output=True,
                    env={**os.environ, "FORGEOPS_LINUX_PATCH_TESTS": "0"}, timeout=60)
                self.assertEqual(code, result.returncode)
                receipt = json.loads(result.stdout)
                self.assertEqual("VG-016", receipt["gate_id"])
                self.assertEqual(command, receipt["command_id"])
                self.assertRegex(receipt["observed_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
                self.assertGreater(receipt["summary"]["passed"], 0)
                self.assertEqual("FAILED" if code else "PASSED", receipt["status"])
                self.assertEqual(0, receipt["summary"]["missing"])
                self.assertEqual(0, receipt["summary"]["failed"])
                if command == "bounded-repair":
                    self.assertGreater(receipt["modules"]["test_linux_recovery"], 0)
                    self.assertEqual(receipt["modules"]["test_linux_recovery"], receipt["summary"]["skipped"])
                else:
                    self.assertEqual(0, receipt["summary"]["skipped"])
                self.assertNotIn(b"result.json", result.stdout)

    def test_missing_empty_skipped_or_failed_module_cannot_hide_behind_a_pass(self):
        fixture = ("import unittest\nclass Checks(unittest.TestCase):\n"
                   " def test_required(self): print('private fixture data')\n")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tests = root / "tests/patch_verification"
            tests.mkdir(parents=True)
            (tests / "test_first.py").write_text(fixture, encoding="utf-8")
            for content in (None, "", fixture.replace("test_required", "test_other"),
                            fixture + " def test_skip(self): self.skipTest('private fixture data')\n",
                            fixture + " def test_fail(self): self.fail('private fixture data')\n"):
                with self.subTest(content=content):
                    if content is not None:
                        (tests / "test_second.py").write_text(content, encoding="utf-8")
                    expected = {"test_first": ("Checks.test_required",), "test_second": ("Checks.test_required",)}
                    output = io.StringIO()
                    with patch.object(verify_recovery, "ROOT", root), patch.dict(
                            verify_recovery.COMMANDS, {"bounded-repair": expected}), contextlib.redirect_stdout(output):
                        self.assertNotEqual(0, verify_recovery.main(["bounded-repair"]))
                    self.assertEqual("FAILED", json.loads(output.getvalue())["status"])
                    self.assertNotIn("private fixture data", output.getvalue())
