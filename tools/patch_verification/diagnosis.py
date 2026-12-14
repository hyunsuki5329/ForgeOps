"""Classify terminal verification evidence without executing candidate code."""

from tools.lifecycle_trace.model import canonical_hash


ENVIRONMENT = {
    "RUNTIME_UNAVAILABLE", "RUNTIME_SETUP_FAILED", "RUNTIME_START_FAILED",
    "VERIFIER_IMAGE_UNAVAILABLE", "CHECK_TIMEOUT", "CLEANUP_UNCONFIRMED",
    "GIT_UNAVAILABLE", "LOCAL_IO_UNAVAILABLE",
}
TEST = {
    "NO_TESTS_EXECUTED", "TEST_DISCOVERY_CHANGED", "TEST_EXECUTION_CHANGED",
    "REGRESSION_TEST_MISSING", "REGRESSION_MODULE_EMPTY", "REGRESSION_NOT_DEMONSTRATED",
    "TRUSTED_EXPECTATIONS_REQUIRED", "ORACLE_REGRESSION_NOT_DEMONSTRATED",
}
IMPLEMENTATION = {"EXISTING_TEST_FAILED", "REGRESSION_TEST_FAILED", "CALL_EXPECTATION_FAILED"}


def _category(report, details):
    status, reason = report["status"], report["reason"]
    if status == "CANCELLED":
        return "CANCELLED"
    if status == "POLICY_BLOCKED":
        return "POLICY"
    if (reason in ENVIRONMENT or report["cleanup"]["git_workspace"] == "CLEANUP_UNCONFIRMED"
            or any(c["cleanup"] == "CLEANUP_UNCONFIRMED" for c in report["checks"])):
        return "ENVIRONMENT"
    if status == "PASSED":
        return "NONE"
    if status == "BASELINE_BLOCKED":
        return "BASELINE"
    if reason == "TEST_EXECUTION_UNAVAILABLE":
        if any(d.get("reason") == "THREAD_UNAVAILABLE" or d.get("exception") == "MemoryError" for d in details):
            return "ENVIRONMENT"
        if any(d.get("exception") in ("ModuleNotFoundError", "ImportError") for d in details):
            return "DEPENDENCY"
    if status == "FAILED" and reason in IMPLEMENTATION:
        return "IMPLEMENTATION"
    if reason in TEST:
        return "TEST"
    return "UNKNOWN"


def diagnose(report, previous=None):
    """Separate the repeatable failure identity from evidence specific to this attempt."""
    checks = report["checks"]
    last = checks[-1] if checks else {}
    failures = {}
    details = []
    for name, outcome in last.get("cases", {}).items():
        if outcome in {"FAIL", "UNAVAILABLE"}:
            diagnostic = last.get("diagnostics", {}).get(name, {})
            failures[name] = {"outcome": outcome, "exception": diagnostic.get("exception")}
            details.append(diagnostic)
    category = _category(report, details)
    identity = {"category": category, "reason": report["reason"], "profile": report["profile"],
                "stage": last.get("check"), "failed_cases": failures}
    # A repeated check or a new trace ID alone is not new diagnostic information.
    signals = [{"check": c["check"], "reason": c["reason"], "cases": c["cases"],
                "diagnostics": c.get("diagnostics", {}), "cleanup": c["cleanup"]} for c in checks]
    return {"category": category, "reason": report["reason"], "signature": canonical_hash(identity),
            "signal_sha256": canonical_hash(signals),
            "repairable": category == "IMPLEMENTATION" and last.get("check") in {"existing_after", "regression_after"},
            "evidence": {"baseline_commit": report["base"], "baseline_tree": report.get("base_tree"),
                         "changed_tree": report.get("changed_tree"), "diff": report.get("last_diff"),
                         "diff_sha256": report.get("patch_sha256"), "trace_sha256": report.get("trace_hash"),
                         "checks": [c["evidence_ref"] for c in checks], "previous": previous}}
