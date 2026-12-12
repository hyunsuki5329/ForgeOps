"""Verify a local diff or reopen the record of a previous verification."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time

from tools.lifecycle_trace.budget import BudgetController, BudgetLimits
from tools.lifecycle_trace.lifecycle import LifecycleRun
from tools.lifecycle_trace.model import LifecycleError, atomic_write_bytes, atomic_write_json
from .container import IMAGE, PROFILES, run_suite
from .diagnosis import diagnose
from .local_diff import LocalPatchError, prepare_patch, source_directories
from .model import sha256_bytes
from .oracle import MAX_POLICY_BYTES, Oracle
from .report import write_view
from .roles import PatchRun, observe, propose
from .verdict import compare_checks
from .workspace import verification_inputs


POLICY_REASONS = {"PROTECTED_TEST_CHANGED", "TEST_SUPPORT_CHANGED", "VERIFICATION_PROFILE_CHANGED",
                  "PATCH_RESOURCE_UNAUTHORIZED", "PATCH_RESOURCE_INVALID"}
NEXT = {"PASSED": "REVIEW_RESULT", "FAILED": "REVIEW_FAILED_CHECK", "POLICY_BLOCKED": "REVIEW_PATCH",
        "BASELINE_BLOCKED": "REVIEW_BASELINE", "INCONCLUSIVE": "REVIEW_CHECK_ENVIRONMENT", "CANCELLED": "STOP"}


def _check_record(name, check):
    cases = check["cases"]
    failed = sorted(key for key, value in cases.items() if value == "FAIL")
    if check["reason"] != "CHECK_EXECUTED":
        status = "NOT_RUN"
    elif failed:
        status = "FAILED"
    elif "UNAVAILABLE" in cases.values() or "PASS" not in cases.values():
        status = "INCONCLUSIVE"
    else:
        status = "PASSED"
    return {"check": name, **check, "status": status, "failed_tests": failed}


def _record_check(report, name, check):
    record = _check_record(name, check)
    report["checks"].append(record)
    if "handoffs" in report:
        ref = f"EVID-CHECK-{len(report['checks'])}"
        record["evidence_ref"] = ref
        observe(report["handoffs"], ref, "WORK", "CHECK_FAILED" if record["status"] == "FAILED" else "CHECK_RECORDED",
                {"check": name, "status": record["status"], "reason": record["reason"], "cleanup": record["cleanup"]})
    if check["reason"] == "USER_CANCELLED":
        raise KeyboardInterrupt


def _checks(inputs, test_dir, report, lifecycle, profile="python-unittest", oracle=None, *, scratch=None):
    runs = {}
    stages = (("existing_before", inputs.baseline), ("existing_after", inputs.changed),
              ("regression_before", inputs.baseline), ("regression_after", inputs.changed))
    for name, snapshot in stages:
        added = inputs.regressions if name.startswith("regression_") else {}
        if name == "regression_before" and not added:
            return {"status": "INCONCLUSIVE", "reason": "REGRESSION_TEST_MISSING"}
        lifecycle.dispatch(name, {"command_calls": 1})
        check = run_suite(snapshot | added, test_dir, list(added), profile, scratch=scratch)
        _record_check(report, name, check)
        if check["cleanup"] == "CLEANUP_UNCONFIRMED":
            return {"status": "INCONCLUSIVE", "reason": "CLEANUP_UNCONFIRMED"}
        if check["reason"] != "CHECK_EXECUTED":
            return {"status": "INCONCLUSIVE", "reason": check["reason"]}
        cases = runs[name] = check["cases"]
        if "UNAVAILABLE" in cases.values():
            return {"status": "INCONCLUSIVE", "reason": "TEST_EXECUTION_UNAVAILABLE"}
        if name == "existing_before":
            if "FAIL" in cases.values():
                return {"status": "BASELINE_BLOCKED", "reason": "EXISTING_BASELINE_FAILED"}
            if "PASS" not in cases.values():
                return {"status": "INCONCLUSIVE", "reason": "NO_TESTS_EXECUTED"}
        if name == "existing_after":
            partial = compare_checks(runs)
            if partial["reason"] != "NO_TESTS_EXECUTED":
                return partial
    verdict = compare_checks(runs)
    if verdict["status"] != "PASSED":
        return verdict
    if oracle is None:
        return {**verdict, "status": "INCONCLUSIVE", "reason": "TRUSTED_EXPECTATIONS_REQUIRED"}
    observations = []
    report["oracle_policy_sha256"] = oracle.digest
    for name, files in (("oracle_before", inputs.baseline), ("oracle_after", inputs.changed)):
        lifecycle.dispatch(name, {"command_calls": 1})
        check = oracle.run(files, profile, scratch=scratch)
        _record_check(report, name, check)
        if check["cleanup"] == "CLEANUP_UNCONFIRMED":
            return {**verdict, "status": "INCONCLUSIVE", "reason": check["cleanup"]}
        if check["reason"] != "CHECK_EXECUTED":
            return {**verdict, "status": "INCONCLUSIVE", "reason": check["reason"]}
        if not check["cases"] or "UNAVAILABLE" in check["cases"].values():
            return {**verdict, "status": "INCONCLUSIVE", "reason": "ORACLE_RESPONSE_UNAVAILABLE"}
        observations.append(check["cases"])
    before, after = observations
    report["oracle_transitions"] = {key: before[key] + "_TO_" + after[key] for key in before}
    if "FAIL" in after.values():
        return {**verdict, "status": "FAILED", "reason": "CALL_EXPECTATION_FAILED"}
    if "FAIL" not in before.values():
        return {**verdict, "status": "INCONCLUSIVE", "reason": "ORACLE_REGRESSION_NOT_DEMONSTRATED"}
    return verdict


def _oracle(repo, path, inputs):
    if path is None:
        return Oracle(inputs.oracle_policy) if inputs.oracle_policy is not None else None
    if any(path.resolve().is_relative_to(root) for root in source_directories(repo)):
        raise LocalPatchError("ORACLE_MUST_BE_OUTSIDE_WORKTREE")
    with path.open("rb") as handle:
        return Oracle(handle.read(MAX_POLICY_BYTES + 1))


def _output_directory(repo, output):
    destination = output.resolve()
    if any(destination.is_relative_to(root) for root in source_directories(repo)):
        raise LocalPatchError("OUTPUT_INSIDE_SOURCE")
    destination.mkdir(mode=0o700, exist_ok=False)
    return destination


def verify(args, *, limits=None):
    limits = limits or BudgetLimits(600000, 1, 8, 6, args.max_repairs, args.max_cost_microunits)
    budget = BudgetController(limits, clock_ms=lambda: time.monotonic_ns() // 1_000_000)
    lifecycle = LifecycleRun(budget)
    destination = _output_directory(args.repo, args.output)
    roles = PatchRun(args.base, args.allow, args.profile, args.test_dir)
    report = {"profile": args.profile, "mode": "verify-only", "image": IMAGE,
              "base": args.base, "checks": [], "cleanup": {"git_workspace": "NOT_CREATED"},
              "identities": roles.identities, "handoffs": roles.handoffs,
              "started_at": datetime.now(timezone.utc).isoformat(), "last_diff": None}
    private = None
    policy = None
    try:
        with args.patch.open("rb") as handle:
            diff = handle.read(8 * 1024**2 + 1)
        if len(diff) > 8 * 1024**2:
            raise LocalPatchError("PATCH_INPUT_TOO_LARGE")
        atomic_write_bytes(destination / "last.diff", diff)
        report.update(last_diff="last.diff", patch_sha256=sha256_bytes(diff))
        with tempfile.TemporaryDirectory(prefix="forgeops-run-", dir=destination) as tmp:
            private = Path(tmp)
            with prepare_patch(args.repo, args.base, diff, args.allow, parent=private) as prepared:
                report.update(base_tree=prepared.base_tree, changed_tree=prepared.changed_tree,
                              changed_paths=list(prepared.paths))
                approval = roles.approve(propose(prepared), prepared, diff)
                roles.begin_work(approval, prepared)
                inputs = verification_inputs(prepared, approval.test_dir)
                policy = _oracle(args.repo, args.oracle, inputs)
                report.update(_checks(inputs, approval.test_dir, report, lifecycle, approval.profile, policy,
                                      scratch=private))
    except KeyboardInterrupt:
        lifecycle.cancel()
        report.update(status="CANCELLED", reason="USER_CANCELLED")
    except LocalPatchError as error:
        report.update(status="POLICY_BLOCKED" if error.code in POLICY_REASONS else "INCONCLUSIVE",
                      reason=error.code, path=error.path)
    except LifecycleError as error:
        report.update(status="INCONCLUSIVE", reason=error.code)
    except OSError:
        report.update(status="INCONCLUSIVE", reason="LOCAL_IO_UNAVAILABLE")
    roles.finish_work(report)
    if report["status"] == "CANCELLED":
        observe(roles.handoffs, "EVID-CANCEL", "MAIN", "RUN_CANCELLED", {"reason": report["reason"]})
    if private is not None:
        cleanup = "CLEANUP_UNCONFIRMED" if private.exists() else "REMOVED"
        report["cleanup"]["git_workspace"] = cleanup
        if cleanup == "CLEANUP_UNCONFIRMED":
            report["cleanup_path"] = str(private)
            if report["status"] != "CANCELLED":
                report.update(status="INCONCLUSIVE", reason=cleanup)
    receipt = {**report["cleanup"], "runtime_checks": [c["cleanup"] for c in report["checks"]]}
    residue = "CLEANUP_UNCONFIRMED" in [receipt["git_workspace"], *receipt["runtime_checks"]]
    observe(roles.handoffs, "EVID-CLEANUP", "SYSTEM", "CLEANUP_FAILED" if residue else "CLEANUP_VERIFIED", receipt)
    roles.decide(report, policy)
    if report["status"] == "FAILED":
        lifecycle.finish("FAILED")
    elif report["status"] == "PASSED":
        lifecycle.complete()
    elif lifecycle.state != "CANCELLED":
        budget.stop(report["status"])
    report.update(next_action=NEXT[report["status"]], budget=budget.snapshot(), paid_calls=0,
                  finished_at=datetime.now(timezone.utc).isoformat())
    write_view(destination, report)
    if report["status"] != "PASSED":
        report["diagnosis"] = diagnose(report)
    atomic_write_json(destination / "result.json", report)
    print(f"{report['status']} {report['reason']}  {destination / 'result.json'}")
    return {"PASSED": 0, "FAILED": 1, "POLICY_BLOCKED": 1, "CANCELLED": 130}.get(report["status"], 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    verbs = parser.add_subparsers(dest="command", required=True)
    run = argparse.ArgumentParser(add_help=False)
    run.add_argument("--repo", type=Path, required=True)
    run.add_argument("--base", required=True)
    run.add_argument("--patch", type=Path, required=True)
    run.add_argument("--allow", required=True, action="append", metavar="PATH")
    run.add_argument("--output", type=Path, required=True, help="new run directory outside the source")
    run.add_argument("--test-dir", default="tests")
    run.add_argument("--oracle", type=Path, help="trusted API expectations outside the candidate worktree")
    run.add_argument("--profile", choices=tuple(PROFILES), default="python-unittest")
    run.add_argument("--max-repairs", type=int, default=0)
    run.add_argument("--max-cost-microunits", type=int, default=0)
    verbs.add_parser("verify", parents=[run])
    repair = verbs.add_parser("recover", parents=[run], help="verify and repair from a local model")
    repair.add_argument("--task", required=True, help="visible description of the Python change")
    repair.add_argument("--edit", required=True, action="append", metavar="PATH",
                        help="implementation file that the model may read and replace")
    repair.add_argument("--model", required=True, help="local inference server model alias")
    repair.add_argument("--model-url", required=True, help="http://127.0.0.1:PORT")
    repair.add_argument("--max-seconds", type=int, default=600)
    repair.add_argument("--max-commands", type=int, default=18)
    repair.add_argument("--max-generated-tokens", type=int, default=4096)
    view = verbs.add_parser("show")
    view.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "show":
            report = json.loads((args.output / "result.json").read_text(encoding="utf-8"))
            print(json.dumps(report, ensure_ascii=True, indent=2))
            return 0
        if args.command == "recover":
            from .recovery import recover
            return recover(args, verify, _output_directory)
        return verify(args)
    except (LocalPatchError, LifecycleError) as error:
        print(error.code, file=sys.stderr)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
