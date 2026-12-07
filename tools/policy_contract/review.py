"""Inspect a policy request or reopen a decision in the terminal and an offline HTML page."""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import sys

from tools.lifecycle_trace.model import canonical_hash
from tools.policy_contract import verify
from tools.secret_artifact_security.verify import SecretArtifactError, validate_public_projection


REASONS = {
    "CONDITIONS_MATCH": "입력된 정책 조건이 일치합니다. 실행할 때 현재 권한과 일회용 승인 사용 여부를 확인합니다.",
    "PASSED": "검증 시점의 정책 조건이 일치했고 일회용 승인이 사용됐습니다.",
    "AUTHORITY_CAPABILITY_DENIED": "실행 모드·권한·후보·리비전과 사전 검사 결과를 확인하세요.",
    "EFFECT_GATE_DENIED": "외부 효과나 파괴적 변경에 필요한 권한이 없습니다. 해당 권한을 먼저 확인하세요.",
    "APPROVAL_MISSING": "이 작업에 대한 승인을 요청하세요.",
    "APPROVAL_REJECTED": "검토자가 거절했습니다. 대상을 확인하고 새 승인을 요청하세요.",
    "APPROVAL_EXPIRED": "승인 유효 기간 밖입니다. 시작·만료 시각을 확인하세요. 만료됐다면 다시 승인받으세요.",
    "APPROVAL_AUDIENCE_INVALID": "발급자 또는 수신자가 일치하지 않습니다. 올바른 발급 경로로 다시 승인받으세요.",
    "APPROVAL_TENANT_INVALID": "승인과 요청의 테넌트가 다릅니다. 해당 테넌트에서 다시 승인받으세요.",
    "APPROVAL_SIGNATURE_INVALID": "서명 또는 검토자 신원을 확인할 수 없습니다. 신원을 검증하고 다시 승인받으세요.",
    "APPROVAL_BINDING_MISMATCH": "요청과 승인 범위가 일치하지 않습니다. 현재 후보와 변경 내용을 다시 승인받으세요.",
    "APPROVAL_NONCE_REUSED": "이미 사용한 승인입니다. 같은 작업도 실행하려면 다시 승인받으세요.",
    "APPROVAL_NONCE_CONSUME_FAILED": "일회용 승인 사용 여부를 확정할 수 없습니다. 승인 저장소를 확인하세요.",
}
LABELS = {
    "mode": "기록 종류", "observed_at": "검토 시각 (UTC)", "reason": "정책 결과",
    "target": "요청 대상", "approved_target": "승인 기록의 대상", "risk": "작업 영향",
    "candidate": "요청 후보", "approved_candidate": "승인 기록의 후보", "revision": "기준 리비전",
    "action": "요청 작업", "approved_action": "승인 기록의 작업",
    "not_before": "승인 시작 (UTC)", "expires_at": "승인 만료 (UTC)",
}
MODES = {"preview": "검토 시각의 요청 미리보기", "decision": "실행 시점의 결정", "example": "예시 실행의 결정"}
REAPPROVE = "후보·작업·대상·테넌트·작업 영향·리비전·계약·계획·정책·diff·요청 내용이 바뀌면 다시 승인받으세요."
EXAMPLES = {"accepted": "POSITIVE_LOCAL_NON_DESTRUCTIVE", "denied": "NEGATIVE_APPROVAL_REJECTED",
            "changed-target": "NEGATIVE_BIND_TARGET", "expired": "NEGATIVE_EXPIRED", "used": "NEGATIVE_NONCE_REUSE"}


def _action(identity):
    if not isinstance(identity, dict):
        return "정보 없음"
    kind = identity.get("identity_kind")
    if kind == "COMMAND":
        return f"COMMAND · {identity['command_id']} · {identity['command']} · cwd={identity['cwd']}"
    if kind == "RESOURCE":
        return "RESOURCE · " + identity["resource_ref"]
    if kind == "NETWORK":
        return "NETWORK · " + identity["network_host"]
    return "정보 없음"


def _review(request, mode, reason):
    approval = request.get("approval") or {}
    effect = request["effect"]
    risk = [label for field, label in (("external", "외부 효과"), ("destructive", "파괴적 변경")) if effect[field]]
    data = {"mode": mode, "observed_at": request["validation_time"], "reason": reason,
            "candidate": request["candidate_id"], "revision": str(request["base_revision"]),
            "action": _action(request["action_identity"]), "target": request["target"],
            "risk": " · ".join(risk) if risk else "로컬 · 비파괴",
            "approved_candidate": approval.get("candidate_id", "정보 없음"),
            "approved_action": _action(approval.get("action_identity")), "approved_target": approval.get("target", "정보 없음"),
            "not_before": approval.get("not_before", "정보 없음"), "expires_at": approval.get("expires_at", "정보 없음")}
    # Restrict display to the review fields. Credential material stays with the policy engine.
    markers = tuple(filter(None, (approval.get("nonce"), approval.get("signature_ref"),
                                  request.get("trusted_signature_ref"))))
    for key, value in data.items():
        if key not in {"mode", "reason"}:
            try:
                validate_public_projection(value, markers)
                if key in {"candidate", "approved_candidate", "action", "approved_action", "target", "approved_target"}:
                    # Keep literal backslashes distinct from escaped control characters.
                    data[key] = "".join(ch if ch.isprintable() and ch != "\\" else
                                        ch.encode("unicode_escape").decode("ascii") for ch in value)
                    validate_public_projection(data[key], markers)
            except SecretArtifactError:
                data[key] = "민감 정보 · 표시 제한"
    return validate_record(data)


def validate_record(data):
    if (not isinstance(data, dict) or set(data) != set(LABELS)
            or any(not isinstance(v, str) or not v or len(v) > 4096 or not v.isprintable() for v in data.values())
            or data["mode"] not in MODES or data["reason"] not in REASONS
            or (data["mode"] == "preview" and data["reason"] == "PASSED")
            or (data["mode"] != "preview" and data["reason"] == "CONDITIONS_MATCH")):
        raise ValueError("승인 검토 기록 형식 오류")
    datetime.strptime(data["observed_at"], "%Y-%m-%dT%H:%M:%SZ")
    for value in data.values():
        validate_public_projection(value, ())
    return data


def _at(request, now):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("UTC 오프셋이 필요한 시각")
    value = deepcopy(request)
    if not isinstance(value, dict):
        raise ValueError("정책 요청 형식 오류")
    value["validation_time"] = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    verify.validate_approval_request_schema(value)
    return value


def preview(request, now=None):
    request = _at(request, now)
    try:
        verify.check_approval_binding(request)
        reason = "CONDITIONS_MATCH"
    except verify.PolicyError as error:
        reason = error.code
    return _review(request, "preview", reason)


def decide_and_record(request, ledger, *, now=None):
    """For a trusted policy caller with verified context and its actual nonce ledger."""
    request = _at(request, now)
    # Make presentation errors fail before an approval can be consumed.
    record = _review(request, "decision", "APPROVAL_MISSING")
    try:
        record["reason"] = verify.validate_approval(request, ledger)
    except verify.PolicyError as error:
        record["reason"] = error.code
    return record


def _rows(data, reopened):
    validate_record(data)
    for key, label in LABELS.items():
        value = data[key]
        if key == "mode":
            if reopened and value == "preview":
                value = "저장된 미리보기 · 검토 시각 기준"
            elif reopened and value == "decision":
                value = "로컬 파일에 기록된 판정 · 발급자 미검증"
            else:
                value = MODES[value]
        yield label, value
        if key == "reason":
            advice = REASONS[data[key]]
            if reopened and data["mode"] == "decision" and data[key] == "PASSED":
                advice = "기록에 따르면 당시 일회용 승인이 소비됐습니다. 새 실행에는 현재 권한과 승인이 필요합니다."
            yield "다음 행동", advice
    yield "재승인 조건", REAPPROVE


def render_text(data, *, reopened=False):
    return "\n".join(f"{label}  {value}" for label, value in _rows(data, reopened))


def render_html(data, *, reopened=False):
    rows = "".join(f"<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>" for k, v in _rows(data, reopened))
    return ('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width, initial-scale=1"><title>ForgeOps 승인 검토</title>'
            '<style>body{font:1rem/1.6 system-ui;color:#17232d;background:#f6f7f5;margin:0}'
            'main{max-width:50rem;margin:2rem auto;padding:0 1.25rem}dl{background:white;padding:.5rem 1.5rem}'
            'dl div{display:grid;grid-template-columns:minmax(9rem,1fr) 2fr;gap:1rem;padding:.65rem 0;'
            'border-bottom:1px solid #ddd}dt{color:#435260}dd{margin:0;overflow-wrap:anywhere;white-space:pre-wrap}'
            '@media(max-width:34rem){dl div{display:block}dt{font-weight:bold}}</style>'
            '<main><h1>승인 검토</h1><dl>' + rows + '</dl></main></html>')


def example(name):
    suite = verify.load_json(verify.ROOT / verify.APPROVAL_SUITE_REF)
    case = next(c for c in suite["cases"] if c["id"] == EXAMPLES[name])
    request = verify.materialize_approval_case(suite, case)
    ledger = verify.MemoryNonceLedger()
    if case["scenario"] == "nonce_reuse":
        ledger.consume_once(request["approval"]["nonce"])
    clock = datetime.fromisoformat(request["validation_time"].replace("Z", "+00:00"))
    return {**decide_and_record(request, ledger, now=clock), "mode": "example"}


def _read(path):
    with path.open("rb") as handle:
        content = handle.read(262145)
    if len(content) > 262144:
        raise ValueError("입력 크기 초과")
    return json.loads(content)


def read_record(path):
    envelope = _read(path)
    if not isinstance(envelope, dict):
        raise ValueError("승인 검토 기록 형식 오류")
    digest = envelope.pop("review_sha256", None)
    if digest != canonical_hash(envelope):
        raise ValueError("승인 검토 기록 해시 불일치")
    return validate_record(envelope)


def write_outputs(data, page, receipt, *, reopened=False):
    validate_record(data)
    outputs = []
    if page is not None:
        outputs.append((page, render_html(data, reopened=reopened).encode("utf-8")))
    if receipt is not None:
        envelope = {**data, "review_sha256": canonical_hash(data)}
        outputs.append((receipt, (json.dumps(envelope, ensure_ascii=False, indent=2) + "\n").encode("utf-8")))
    created = []
    try:
        for path, content in outputs:
            with path.open("xb") as handle:
                created.append(path)
                handle.write(content)
    except OSError:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--request", type=Path, help="preview a local control-plane request at the current time")
    source.add_argument("--record", type=Path, help="reopen a saved review")
    source.add_argument("--example", choices=tuple(EXAMPLES))
    parser.add_argument("--html", type=Path, help="write a new offline HTML view")
    parser.add_argument("--save-record", type=Path, help="save the displayed fields to a new file")
    args = parser.parse_args()
    try:
        if args.request:
            data = preview(_read(args.request))
        elif args.record:
            data = read_record(args.record)
        else:
            data = example(args.example)
        reopened = args.record is not None
        write_outputs(data, args.html, args.save_record, reopened=reopened)
        print(render_text(data, reopened=reopened))
        return 0 if data["reason"] in ("PASSED", "CONDITIONS_MATCH") else 1
    except (OSError, ValueError, verify.PolicyError, SecretArtifactError, RecursionError):
        print("승인 검토 입력 또는 출력 오류. 입력 형식과 새 출력 경로를 확인하세요.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
