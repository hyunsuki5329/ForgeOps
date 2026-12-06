"""Persist the lifecycle trace and a static local view of a verification."""

from html import escape
from pathlib import Path
from uuid import uuid4

from tools.lifecycle_trace.model import atomic_write_bytes, atomic_write_json
from tools.lifecycle_trace.trace import NEXT_ACTIONS, TraceManifest, render_trace_html


def write_view(directory: Path, report: dict) -> None:
    identifier = uuid4().hex.upper()
    identity = {key: prefix + identifier for key, prefix in (
        ("task_id", "TASK-"), ("run_id", "RUN-"), ("correlation_id", "CORR-"))}
    evidence = tuple(f"EVID-CHECK-{i}" for i in range(1, len(report["checks"]) + 1))
    artifacts = ("ART-LAST-DIFF",) if report["last_diff"] else ()
    budget = report["budget"]
    report["decision_ref"] = "EVID-DECISION"
    trace = TraceManifest(identity, evidence_catalog=(*evidence, "EVID-DECISION"), artifact_catalog=(*artifacts, "ART-RESULT"),
                          budget={"state": budget["state"], "limits": budget["limits"],
                                  "usage": {"time_ms": budget["elapsed_ms"], **budget["usage"]}},
                          observed_at=report["finished_at"].replace("+00:00", "Z"))
    trace.append("MAIN", "TASK_ACCEPTED", 1, artifact_refs=artifacts,
                 observed_at=report["started_at"].replace("+00:00", "Z"))
    rows = []
    for i, (ref, check) in enumerate(zip(evidence, report["checks"], strict=True), 2):
        check["evidence_ref"] = ref
        event = "CHECK_FAILED" if check["status"] == "FAILED" else "CHECK_RECORDED"
        trace.append("WORK", event, i, evidence_refs=(ref,), artifact_refs=artifacts)
        fields = [ref, check["check"], check["status"], check["reason"], len(check["cases"]),
                  ", ".join(check["failed_tests"]), check["cleanup"], check.get("cleanup_resource", "")]
        rows.append("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in fields) + "</tr>")
    receipt = {**report["cleanup"], "runtime_checks": [check["cleanup"] for check in report["checks"]]}
    residue = "CLEANUP_UNCONFIRMED" in (receipt["git_workspace"], *receipt["runtime_checks"])
    if report["status"] == "CANCELLED":
        trace.append("MAIN", "RUN_CANCELLED", len(trace.events) + 1, evidence_refs=("EVID-DECISION",))
    trace.append("SYSTEM", "CLEANUP_FAILED" if residue else "CLEANUP_VERIFIED", len(trace.events) + 1,
                 evidence_refs=("EVID-DECISION",), artifact_refs=("ART-RESULT",))
    reason = {"PASSED": "SUCCESS", "CANCELLED": "USER_CANCELLED"}.get(report["status"], report["status"])
    trace.finalize(reason, NEXT_ACTIONS[reason], receipt)
    manifest = trace.validate()
    atomic_write_json(directory / "trace.json", manifest)
    report["trace_hash"] = manifest["manifest_hash"]
    details = (f"<h2>{escape(report['status'])}</h2><p>{escape(report['reason'])} "
               f"{escape(report.get('path') or '')}</p>"
               "<table><thead><tr><th>Evidence</th><th>Check</th><th>Result</th><th>Reason</th>"
               "<th>Collected</th><th>Failed tests</th><th>Cleanup</th><th>Remaining resource</th>"
               "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>")
    if artifacts:
        details += f'<p><a href="last.diff">ART-LAST-DIFF</a> · SHA-256 {escape(report["patch_sha256"])}</p>'
    html = render_trace_html(manifest, title="ForgeOps patch verification").replace("</body>", details + "</body>")
    atomic_write_bytes(directory / "view.html", html.encode("utf-8"))
