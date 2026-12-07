"""Persist the lifecycle trace and a static local view of a verification."""

from html import escape
from pathlib import Path

from tools.lifecycle_trace.model import atomic_write_bytes, atomic_write_json, canonical_hash
from tools.lifecycle_trace.trace import NEXT_ACTIONS, TraceManifest, render_trace_html


def write_view(directory: Path, report: dict) -> None:
    handoffs = report["handoffs"]
    evidence = {ref: "EVID-" + canonical_hash(record).upper() for ref, record in handoffs.items()}
    artifacts = ("ART-LAST-DIFF",) if report["last_diff"] else ()
    budget = report["budget"]
    report["decision_ref"] = "EVID-DECISION"
    trace = TraceManifest(report["identities"], evidence_catalog=(*evidence, *evidence.values()), artifact_catalog=(*artifacts, "ART-RESULT"),
                          budget={"state": budget["state"], "limits": budget["limits"],
                                  "usage": {"time_ms": budget["elapsed_ms"], **budget["usage"]}},
                          observed_at=report["finished_at"].replace("+00:00", "Z"))
    for revision, (ref, record) in enumerate(handoffs.items(), 1):
        trace.append(record["actor"], record["code"], revision, evidence_refs=(ref, evidence[ref]),
                     artifact_refs=("ART-RESULT",), observed_at=record["observed_at"])
    rows = []
    for check in report["checks"]:
        ref = check["evidence_ref"]
        fields = [ref, check["check"], check["status"], check["reason"], len(check["cases"]),
                  ", ".join(check["failed_tests"]), check["cleanup"], check.get("cleanup_resource", "")]
        rows.append("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in fields) + "</tr>")
    receipt = handoffs["EVID-CLEANUP"]["facts"]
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
