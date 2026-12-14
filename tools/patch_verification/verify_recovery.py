"""Run the registered VG-016 checks and print a public E2 receipt."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from .container import WORKER


ROOT = Path(__file__).resolve().parents[2]
# All tests in each module run. Pin required cases so deleting just one cannot
# silently narrow the evidence while the rest of that module stays green.
COMMANDS = {
    "failure-classification": {
        "test_failure_diagnosis": (
            "FailureDiagnosisTests.test_same_failed_check_across_attempts_has_stable_signature_and_linked_evidence",
            "FailureDiagnosisTests.test_causal_stage_classifies_five_categories_without_using_prior_expected_failures",
            "FailureDiagnosisTests.test_cleanup_evidence_blocks_further_repair_even_if_verdict_is_failed",
        ),
    },
    "bounded-repair": {
        "test_recovery_policy": (
            "RecoveryPolicyTests.test_cycle_of_content_or_diagnosis_stops_before_dispatch",
        ),
        "test_repair_proposal": (
            "RepairProposalTests.test_local_origin_only",
            "RepairProposalTests.test_file_edits_keep_regression_patch_mode_and_developer_tree",
        ),
        "test_recovery": (
            "RecoveryTests.test_success_links_new_attempt_with_changed_diff_and_hypothesis",
            "RecoveryTests.test_no_changed_tree_prevents_repeat_dispatch",
            "RecoveryTests.test_same_result_after_changed_tree_stops_before_next_model_call",
            "RecoveryTests.test_zero_repair_budget_preserves_initial_failure_and_makes_no_model_call",
            "RecoveryTests.test_held_out_failure_terminates_without_model_feedback",
            "RecoveryTests.test_child_process_timeout_uses_remaining_wall_budget_but_teardown_still_runs",
        ),
        "test_linux_recovery": (
            "LinuxRecoveryTests.test_local_proposal_repairs_failing_candidate_and_main_regrades",
        ),
    },
}


def verify(command):
    modules = COMMANDS[command]
    required = {f"tests.patch_verification.{module}.{case}"
                for module, names in modules.items() for case in names}
    paths = [f"tests/patch_verification/{module}.py" for module in modules]
    # The adapter isolates native and Python output. Never forward diagnostics,
    # exception text, paths or arbitrary test names to the public log.
    try:
        result = subprocess.run([sys.executable, "-B", str(WORKER), "tests", *paths],
                                cwd=ROOT, capture_output=True, check=True, timeout=240)
        record = json.loads(result.stdout)
        if not isinstance(record, dict) or not isinstance(record.get("cases"), dict):
            raise ValueError
    except (OSError, ValueError, subprocess.SubprocessError):
        record = {"cases": {}}
    cases = record["cases"]
    passed = sum(status == "PASS" for status in cases.values())
    skipped = sum(status == "SKIP" for status in cases.values())
    missing = len(required - cases.keys())
    complete = bool(required and not missing and record.get("empty_modules") == [])
    return {
        "gate_id": "VG-016", "profile_id": "forgeops-recovery", "command_id": command,
        "evidence_tier": "E2",
        "observed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "PASSED" if complete and passed == len(cases) else "FAILED",
        "summary": {"total": len(cases), "passed": passed, "skipped": skipped, "missing": missing,
                    "failed": len(cases) - passed - skipped},
        "modules": {module: sum(name.startswith(f"tests.patch_verification.{module}.") for name in cases)
                    for module in modules},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=COMMANDS)
    receipt = verify(parser.parse_args(argv).command)
    print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
