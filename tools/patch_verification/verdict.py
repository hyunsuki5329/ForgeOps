"""Compare test identities and observed outcomes across immutable snapshots."""


def compare_checks(runs: dict[str, dict[str, str]]) -> dict:
    transitions = {}

    def result(status: str, reason: str):
        return {"status": status, "reason": reason, "transitions": transitions}

    for group in ("existing", "regression"):
        before = runs.get(group + "_before", {})
        after = runs.get(group + "_after", {})
        if "UNAVAILABLE" in before.values() or "UNAVAILABLE" in after.values():
            return result("INCONCLUSIVE", "TEST_EXECUTION_UNAVAILABLE")
        if not {"PASS", "FAIL"}.intersection(before.values()):
            return result("INCONCLUSIVE", "NO_TESTS_EXECUTED")
        if group == "existing" and "FAIL" in before.values():
            return result("BASELINE_BLOCKED", "EXISTING_BASELINE_FAILED")
        if before.keys() != after.keys():
            return result("INCONCLUSIVE", "TEST_DISCOVERY_CHANGED")
        for name, previous in before.items():
            current = after[name]
            if group == "regression":
                transitions[name] = previous + "_TO_" + current
            if group == "existing" and previous == current == "SKIP":
                continue
            if previous not in {"PASS", "FAIL"} or current not in {"PASS", "FAIL"}:
                return result("INCONCLUSIVE", "TEST_EXECUTION_CHANGED")
        if "FAIL" in after.values():
            reason = "EXISTING_TEST_FAILED" if group == "existing" else "REGRESSION_TEST_FAILED"
            return result("FAILED", reason)
    if "FAIL_TO_PASS" not in transitions.values():
        return result("INCONCLUSIVE", "REGRESSION_NOT_DEMONSTRATED")
    return result("PASSED", "REGRESSION_DEMONSTRATED")
