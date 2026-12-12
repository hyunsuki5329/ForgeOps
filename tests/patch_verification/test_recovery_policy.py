import unittest

from tools.patch_verification.local_diff import LocalPatchError
from tools.patch_verification.recovery_policy import RecoveryPolicy


class RecoveryPolicyTests(unittest.TestCase):
    def test_cycle_of_content_or_diagnosis_stops_before_dispatch(self):
        gate = RecoveryPolicy(2)
        gate.register_tree("a" * 40)
        gate.observe_failure("1" * 64)
        gate.accept_candidate("Fix the lower bound", "b" * 40)
        gate.observe_failure("2" * 64)
        with self.assertRaisesRegex(LocalPatchError, "NO_PROGRESS"):
            gate.accept_candidate("Change it back", "a" * 40)
        with self.assertRaisesRegex(LocalPatchError, "REPEATED_HYPOTHESIS"):
            gate.accept_candidate("  FiX the lower   bound", "c" * 40)
        gate.accept_candidate("Correct negative inputs", "c" * 40)
        with self.assertRaisesRegex(LocalPatchError, "REPEATED_FAILURE"):
            gate.observe_failure("1" * 64)
        with self.assertRaisesRegex(LocalPatchError, "BUDGET_REPAIR_EXCEEDED"):
            gate.observe_failure("3" * 64)
