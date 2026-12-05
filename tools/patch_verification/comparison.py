"""Match observed upstream CI jobs to the exact patch tested by ForgeOps."""

VERSIONS = ("3.11", "3.12", "3.13", "3.14", "3.15", "pypy-3.11")


def upstream_commands(version: str) -> list[str]:
    commands = ["make coverage"]
    if version == "3.11":
        commands += ["make requirements check", "make docs", "make package"]
    return commands


def ci_summary(rows, patch, base, tree, digest):
    missing = {"status": "NOT_RUN", "reason": "MATCHING_CI_MATRIX_UNAVAILABLE"}
    selected = [row for row in rows if row.get("patch") == patch]
    if len(selected) != len(VERSIONS) or {r.get("matrix_python") for r in selected} != set(VERSIONS):
        return missing
    identities = {(r.get("run_id"), r.get("attempt")) for r in selected}
    if len(identities) != 1:
        return missing
    run_id, attempt = identities.pop()
    if not all(isinstance(v, str) and v.isdecimal() for v in (run_id, attempt)):
        return missing
    failed = []
    for row in selected:
        version = row["matrix_python"]
        if (row.get("base"), row.get("tree"), row.get("patch_sha256")) != (base, tree, digest):
            return missing
        checks = row.get("checks", [])
        if [c.get("command") for c in checks] != upstream_commands(version):
            return missing
        stopped = False
        for check in checks:
            code = check.get("exit_code")
            if stopped:
                if code is not None:
                    return missing
            elif type(code) is not int:
                return missing
            elif code:
                failed.append({"version": version, "command": check["command"], "exit_code": code})
                stopped = True
    return {"status": "FAILED" if failed else "PASSED", "jobs": len(selected), "failed": failed,
            "evidence": f"https://github.com/hyunsuki5329/ForgeOps/actions/runs/{run_id}/attempts/{attempt}"}
