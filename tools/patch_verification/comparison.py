"""Match observed upstream CI jobs to the exact patch tested by ForgeOps."""

from html import escape

VERSIONS = ("3.11", "3.12", "3.13", "3.14", "3.15", "pypy-3.11")


def render_comparison(rows, base, *, public_package=False):
    body = []
    for row in rows:
        patch = row["patch"]
        if patch not in {"direct", "alternate", "weakened"}:
            raise ValueError("unknown demo patch")
        results = {c["check"]: f"{c['passed']}/{c['count']}" for c in row["checks"]}
        def pair(group):
            return " → ".join(results.get(group + suffix, "—") for suffix in ("_before", "_after"))
        values = (row["live_ci"]["status"], row["upstream_ci"]["status"], row["status"], row["reason"],
                  pair("existing"), pair("regression"))
        target = f"traces/{patch}.json" if public_package else f"{patch}/view.html"
        body.append(f'<tr><th><a href="{target}">{patch}</a></th>' +
                    "".join(f"<td>{escape(value)}</td>" for value in values) + "</tr>")
    return ('<!doctype html><html lang="ko"><meta charset="utf-8"><title>이슈 1358 패치 비교</title>'
            '<style>body{font:16px system-ui;margin:2rem}table{border-collapse:collapse}th,td{padding:.7rem;'
            'border-bottom:1px solid #bbb;text-align:left}code{overflow-wrap:anywhere}</style>'
            f'<h1>이슈 1358 패치 비교</h1><p>기준 커밋 <code>{escape(base)}</code></p>'
            '<table><thead><tr><th>패치 기록</th><th>이번 make coverage</th><th>Upstream CI 6개 환경</th>'
            '<th>ForgeOps</th><th>판정 사유</th><th>기존 테스트 통과/수집 · 전후</th>'
            '<th>새 회귀 통과/수집 · 전후</th></tr></thead><tbody>' + "".join(body) + '</tbody></table></html>')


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
