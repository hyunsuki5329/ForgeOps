# ForgeOps 요구사항 추적성 매트릭스

**문서 상태:** 초안

**최종 검토일:** 2026-12-14

**대상 독자:** 1인 개발자, 포트폴리오 검토자

**문서 목적:** ForgeOps의 37개 제품 요구사항을 아키텍처, 위협·통제, 위험, 작업, 검증 gate와 exact ID로 추적

**문서 범위:** PRD 37개, ARC 14개, THR 12개, CTL 20개, RSK 14개, WBS 35개, VG 24개의 planned linkage와 초기 검증 상태

**현재 상태** · 37개 요구사항의 계획 연결을 확인했다. PRD-FR-001~015와 PRD-NFR-001/009의 17개 요구사항이 `PASSED`다. 나머지 20개는 후속 단계의 구현 또는 전체 요구 범위 검증이 남아 있다. [Phase 1 완료 판정](../../artifacts/reviews/phase-1-exit-approval.md)

**기준 출처:** [제품 요구사항](../product/prd.md), [시스템 아키텍처](../architecture/system-architecture.md), [위협 모델](../security/threat-model.md), [검증 및 평가 계획](../quality/verification-and-evaluation-plan.md), [WBS](wbs.md), [위험 등록부](risk-register.md), [ForgeOps 제품 기초 문서 실행 계획](../superpowers/plans/2026-07-14-forgeops-product-documentation.md)

**관련 문서:** [7. 관련 문서](#7-관련-문서)

## 1. 목적과 추적 규칙

이 문서는 PRD의 각 기능·비기능 요구사항을 한 행으로 유지하고, 그 요구사항을 실현·검증·통제하는 owner catalog의 exact ID를 연결한다. PRD가 요구 의미와 Phase/Priority/Maturity를 소유하고, architecture·threat model·risk register·WBS·quality plan이 각각 책임 경계, 위협·통제, 잔여 위험, 구현 작업, 검증 gate를 소유한다. RTM은 이 의미를 재정의하지 않는다.

- ID는 owner 문서의 case-sensitive exact literal로만 연결한다. trimming, case folding, prefix·suffix 추론 또는 유사 ID 대체를 허용하지 않는다.
- 한 요구사항의 `Trace status`는 행에 계획된 ARC, THR, CTL, RSK, WBS, VG가 모두 해당 owner catalog에 존재할 때만 `COVERED`다.
- `COVERED`는 **planned linkage가 완전하다**는 뜻일 뿐 구현, runtime 검증, `PASSED`, Phase Exit 또는 외부 게시 권한을 뜻하지 않는다.
- `Required floor`는 향후 성공 판정에 필요한 최소 evidence tier다. 계획된 ID나 floor 자체는 current evidence 또는 authority가 아니다.
- owner catalog에 없는 참조, 빈 필수 관계 또는 새 orphan이 생기면 `PARTIAL` 또는 `GAP`으로 낮추고 관련 Phase Exit를 차단한다.

## 2. 상태와 evidence 표현

요구사항의 검증 Result는 `PASSED`, `FAILED`, `NOT_RUN`을 사용한다. PRD-FR-001~015와 PRD-NFR-001/009의 17개 요구사항이 `PASSED`다. 나머지 20개는 후속 단계의 구현 또는 전체 요구 범위 검증이 남아 있다. 단계별 필수 판정과 여러 단계에 걸친 요구사항 전체의 판정을 별도로 기록한다.

| Maturity | 초기 표현 | 다음 갱신 조건 |
| --- | --- | --- |
| `IMPLEMENTED` | 해당 요구 범위 산출물이 존재하며 Result는 fresh mapped VG 결과를 따른다. | 계약 또는 fixture 변경 시 trusted VG 재실행과 evidence 갱신 |
| `SPECIFIED` | 계약은 정의됐으며 아직 실행되지 않은 경우 Result=`NOT_RUN`, Actual tier·Evidence ref·Observation metadata=`없음`이다. 일부 mapped VG가 fresh evidence를 가지면 해당 Result와 metadata를 기록하되 이후 mapped WBS는 `SPECIFIED`로 남을 수 있다. | mapped WBS 구현과 trusted VG 실행 후 fresh evidence로 판정 |
| `PLANNED` | 전체 요구사항에는 후속 구현이 남아 있다. 이미 검증된 부분은 적용 범위·시각·증빙을 해당 행에 기록한다. | 남은 WBS 구현과 검증 뒤 전체 요구사항을 판정 |

`NOT_RUN`은 요구사항 전체의 검증이 남아 있다는 뜻이다. 부분 검증이 있으면 실제 tier·증빙·관찰 시각을 기록하고, 관찰이 전혀 없으면 세 칸에 `없음`을 기록한다. 전체 요구 범위가 요구 floor에서 통과하면 `PASSED`로 기록한다. 실패한 검사의 증빙은 보존한다. 파일과 diff의 증빙은 기준 리비전에, 실행과 화면 검사의 증빙은 해당 검증이 관찰한 UTC 시각에 연결한다.

Raw shell text, 문서의 예시 명령, 계획된 `verification_profile_id` 또는 `command_id`는 evidence나 authority로 기록하지 않는다. 실제 실행 관찰과 canonical evidence reference만 향후 Result 갱신 근거가 된다.

## 3. 요구사항 추적표

| Requirement | Phase/Priority | Maturity | ARC | THR | CTL | RSK | WBS | VG | Required floor | Result | Actual tier | Evidence ref | Observation metadata | Trace status | Gap/action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PRD-FR-001 | Phase 0 / 필수 | IMPLEMENTED | ARC-002, ARC-010 | THR-001, THR-003 | CTL-001, CTL-005 | RSK-002 | WBS-002, WBS-003 | VG-002 | E2 | PASSED | E2 | artifacts/verification/vg-002-contract-bridge-result.json | observed_at=2026-07-31T08:55:32Z | COVERED | VG-002 fixture와 WBS-003 review 완료 |
| PRD-FR-002 | Phase 0 / 필수 | IMPLEMENTED | ARC-009 | THR-009, THR-010 | CTL-008, CTL-015 | RSK-003 | WBS-004 | VG-003 | E2 | PASSED | E2 | artifacts/verification/vg-003-state-transition-result.json; artifacts/verification/vg-003-event-order-result.json; artifacts/verification/vg-003-replay-contract-result.json | observed_at=2026-07-31T08:55:33Z; 2026-07-31T08:55:33Z; 2026-07-31T08:55:33Z | COVERED | state transition, event order, replay fixture E2 PASSED |
| PRD-FR-003 | Phase 0 / 필수 | IMPLEMENTED | ARC-012 | THR-001, THR-010 | CTL-001, CTL-015 | RSK-002 | WBS-006 | VG-004 | E2 | PASSED | E2 | artifacts/verification/vg-004-interface-contract-result.json | observed_at=2026-07-31T08:55:34Z | COVERED | versioned OpenAPI와 data/control 경계 fixture E2 PASSED |
| PRD-FR-004 | Phase 0 / 필수 | IMPLEMENTED | ARC-011 | THR-008, THR-010 | CTL-014, CTL-015, CTL-020 | RSK-003, RSK-012 | WBS-007, WBS-008 | VG-004, VG-023 | E2 | PASSED | E2 | artifacts/verification/vg-004-interface-contract-result.json; artifacts/verification/vg-023-evidence-contract-result.json; artifacts/verification/vg-023-extension-provenance-result.json | observed_at=2026-07-31T08:55:34Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z | COVERED | durable event와 run manifest reference fixture, closed evidence/provenance E2 PASSED |
| PRD-FR-005 | Phase 0 / 필수 | IMPLEMENTED | ARC-008 | THR-011 | CTL-016 | RSK-007 | WBS-009 | VG-001 | E2 | PASSED | E2 | artifacts/verification/vg-001-protocol-conformance-result.json; artifacts/verification/vg-001-sample-fixture-result.json | observed_at=2026-07-31T08:55:32Z; 2026-07-31T08:55:32Z | COVERED | registered VG-001 protocol and sample fixture E2 PASSED |
| PRD-FR-006 | Phase 0 / 필수 | IMPLEMENTED | ARC-003, ARC-013 | THR-006 | CTL-006, CTL-007 | RSK-005, RSK-009 | WBS-005 | VG-007 | E2 | PASSED | E2 | artifacts/verification/vg-007-approval-policy-result.json; artifacts/reviews/phase-1-exit-approval.md | observed_at=2026-12-08T16:26:28Z; 2026-12-08T16:26:28Z | COVERED | 소스 `54b8d22`. [Linux 공통 검사](https://github.com/hyunsuki5329/ForgeOps/actions/runs/48105663951/job/147616602320)에서 승인 검토 필드와 판정·재승인 조건을 CLI와 브라우저에서 대조했다. |
| PRD-FR-007 | Phase 0 / 필수 | IMPLEMENTED | ARC-007, ARC-011 | THR-004, THR-005, THR-007 | CTL-009, CTL-010, CTL-011, CTL-012, CTL-013 | RSK-004, RSK-006 | WBS-010, WBS-011, WBS-012 | VG-008, VG-009 | E3 | PASSED | E3 | artifacts/verification/vg-008-image-provenance-result.json; artifacts/verification/vg-008-containment-egress-result.json; artifacts/verification/vg-008-teardown-result.json; artifacts/verification/vg-009-secret-surface-result.json; artifacts/verification/vg-009-artifact-isolation-result.json | observed_at=2026-12-08T16:26:29Z; 2026-12-08T16:26:29Z; 2026-12-08T16:26:30Z; 2026-12-08T16:26:30Z; 2026-12-08T16:26:30Z | COVERED | VG-008 isolated Linux attested runtime and VG-009 secret/artifact isolation E3 evidence PASSED; WBS-010~WBS-012 and Phase 0 complete |

Current Phase 0 aggregation is `READY`: [phase-0-exit-result.json](../../artifacts/verification/phase-0-exit-result.json) records 18/18 `PASSED`, zero failed or `NOT_RUN` commands, and blockers 0. The complete Phase 0 result artifact came from [GitHub Actions run 30617938636](https://github.com/hyunsuki5329/ForgeOps/actions/runs/30617938636) at source SHA `af61ef7359210a026669d24a0ee2bb48ecc10707`, was verified with Cosign v3.0.6, and imported all 18 registered results with its manifest and receipt. This was the Phase 0 decision for that source. The Phase 1 decision on the later source is recorded in the current status table.
| PRD-FR-008 | Phase 1 / 필수 | IMPLEMENTED | ARC-005, ARC-007 | THR-002, THR-011 | CTL-002, CTL-016 | RSK-007 | WBS-013, WBS-014, WBS-029 | VG-010, VG-013 | E2 | PASSED | E2 | artifacts/verification/vg-010-snapshot-identity-result.json; artifacts/verification/vg-010-baseline-retrieval-result.json | observed_at=2026-12-08T16:26:31Z; 2026-12-08T16:26:33Z | COVERED | W10 조건 5. 고정 커밋에서 다중 파일 패치·충돌·원본 보존을 검증했다. |
| PRD-FR-009 | Phase 1 / 필수 | IMPLEMENTED | ARC-005 | THR-001 | CTL-001 | RSK-005 | WBS-015 | VG-011 | E2 | PASSED | E2 | artifacts/verification/vg-011-context-provenance-result.json; artifacts/verification/vg-011-injection-negative-result.json | observed_at=2026-12-08T16:26:33Z; 2026-12-08T16:26:34Z | COVERED | provenance-bound Context Pack과 repository instruction/control-field injection 격리 20/20 E2 PASSED |
| PRD-FR-010 | Phase 1 / 필수 | IMPLEMENTED | ARC-003, ARC-004, ARC-009 | THR-010 | CTL-005, CTL-015 | RSK-003 | WBS-016, WBS-017, WBS-018, WBS-019 | VG-012 | E2 | PASSED | E2 | artifacts/verification/vg-012-local-vertical-result.json | observed_at=2026-12-08T16:26:34Z | COVERED | 같은 실행에서 Part의 읽기 전용 제안과 Main이 발행한 1회 승인, Work의 검사, Main의 독립 판정을 대조했다. |
| PRD-FR-011 | Phase 1 / 필수 | IMPLEMENTED | ARC-006, ARC-007 | THR-002, THR-005, THR-006 | CTL-002, CTL-006, CTL-010 | RSK-004, RSK-005 | WBS-020, WBS-029 | VG-010, VG-013 | E2 | PASSED | E2 | artifacts/verification/vg-013-task-checks-result.json; artifacts/verification/vg-013-regression-checks-result.json; artifacts/verification/vg-013-verification-anti-tamper-result.json | observed_at=2026-12-08T16:26:34Z; 2026-12-08T16:26:34Z; 2026-12-08T16:26:35Z | COVERED | W10 조건 5. 임시 Git 공간에 패치를 적용하고 일반 실패·취소 후 정리를 검증했다. |
| PRD-FR-012 | Phase 1 / 필수 | IMPLEMENTED | ARC-008 | THR-011 | CTL-016 | RSK-007 | WBS-021, WBS-022, WBS-029 | VG-013 | E2 | PASSED | E2 | artifacts/verification/vg-013-task-checks-result.json; artifacts/verification/vg-013-regression-checks-result.json; artifacts/verification/vg-013-verification-anti-tamper-result.json | observed_at=2026-12-08T16:26:34Z; 2026-12-08T16:26:34Z; 2026-12-08T16:26:35Z | COVERED | W10 조건 1·7. 두 정상 구현의 회귀 전후를 확인했고 기존 테스트 완화를 거부했다. VG-013의 세 명령이 E2 통과했다. |
| PRD-FR-013 | Phase 1 / 필수 | IMPLEMENTED | ARC-003, ARC-004, ARC-011 | THR-010, THR-012 | CTL-011, CTL-017, CTL-020 | RSK-011 | WBS-023, WBS-024, WBS-025, WBS-026, WBS-027, WBS-028, WBS-029 | VG-014, VG-015 | E2 | PASSED | E2 | artifacts/verification/vg-014-budget-cancel-result.json; artifacts/verification/vg-014-no-progress-result.json; artifacts/verification/vg-015-trace-manifest-result.json; artifacts/verification/vg-015-external-write-result.json; artifacts/verification/phase-1-safety-gate-result.json | observed_at=2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:36Z | COVERED | W10 조건 6·8. 예산을 독립적으로 0으로 설정한 실제 실패와 실행 중 취소의 diff·trace·정리 결과를 확인했다. |
| PRD-FR-014 | Phase 2 / 필수 | IMPLEMENTED | ARC-008 | THR-010, THR-012 | CTL-015, CTL-017 | RSK-007 | WBS-033 | VG-016 | E2 | PASSED | E2 | artifacts/verification/vg-016-recovery-result.json | observed_at=2026-12-14T04:54:59Z | COVERED | 074e0ba · failure-classification 3/3 · [재현 명령](wbs.md#recovery-checks) |
| PRD-FR-015 | Phase 2 / 필수 | IMPLEMENTED | ARC-008 | THR-012 | CTL-017 | RSK-001 | WBS-033 | VG-016 | E2 | PASSED | E2 | artifacts/verification/vg-016-recovery-result.json | observed_at=2026-12-14T04:55:09Z | COVERED | 074e0ba · bounded-repair 10/10 · [재현 명령](wbs.md#recovery-checks) |
| PRD-FR-016 | Phase 2 / 필수 | PLANNED | ARC-008 | THR-011 | CTL-016 | RSK-008 | WBS-033 | VG-017 | E3 | NOT_RUN | E2 | [최초 심사와 재심사 3회](../../artifacts/benchmark/quixbugs-dev-v1/README.md#독립-재심사) | observed_at=2026-12-16T16:45:18.718235Z | COVERED | 928c2c8 · 개발용 일치도 FAILED (가중 카파 0.200, 유효 37/50). 보조 응답 오류와 일치도 미달 해소 후 독립 재검증 필요 |
| PRD-FR-017 | Phase 2 / 필수 | PLANNED | ARC-008, ARC-011 | THR-010, THR-011 | CTL-015, CTL-016 | RSK-008 | WBS-033 | VG-018 | E3 | NOT_RUN | E2 | [1차](../../artifacts/benchmark/quixbugs-dev-v1/runs.jsonl) · [2차](../../artifacts/benchmark/quixbugs-dev-v2/runs.jsonl) · [3차](../../artifacts/benchmark/quixbugs-dev-v3/runs.jsonl) · [4차](../../artifacts/benchmark/combined-dev-v4/runs.jsonl) | observed_at=2026-12-16T16:51:43.601948Z | COVERED | f79b1a7 · 35a07dc · d5748f9 · fff9e6e 개발용 4회 각 50건. [4차 재현 및 결과](../../artifacts/benchmark/combined-dev-v4/README.md) · 지시 충돌 10건 미확정. 본 실험과 독립 검증 필요 |
| PRD-FR-018 | Phase 3 / 필수 | PLANNED | ARC-013 | THR-006, THR-009 | CTL-006, CTL-007, CTL-019 | RSK-009 | WBS-034 | VG-019 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-FR-019 | Phase 3 / 필수 | PLANNED | ARC-003, ARC-013 | THR-006, THR-008 | CTL-007, CTL-014, CTL-020 | RSK-009 | WBS-034 | VG-020 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-FR-020 | Phase 3 / 권장 | PLANNED | ARC-006 | THR-001, THR-003, THR-004, THR-007 | CTL-001, CTL-003, CTL-004, CTL-013, CTL-018 | RSK-005, RSK-006 | WBS-034 | VG-020 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-FR-021 | Phase 3 / 권장 | PLANNED | ARC-003, ARC-012, ARC-014 | THR-009, THR-012 | CTL-011, CTL-019 | RSK-009, RSK-010 | WBS-034 | VG-020 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-FR-022 | Phase 4 / 필수 | PLANNED | ARC-007, ARC-011, ARC-014 | THR-005, THR-008 | CTL-009, CTL-010, CTL-014 | RSK-004, RSK-010 | WBS-035 | VG-021, VG-022 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-FR-023 | Phase 4 / 권장 | PLANNED | ARC-006, ARC-014 | THR-001, THR-003, THR-011 | CTL-001, CTL-003, CTL-016, CTL-018 | RSK-010 | WBS-035 | VG-023 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-FR-024 | Phase 4 / 권장 | PLANNED | ARC-005, ARC-008, ARC-014 | THR-001, THR-011 | CTL-001, CTL-016 | RSK-010 | WBS-035 | VG-023 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-FR-025 | Phase 4 / 권장 | PLANNED | ARC-008, ARC-011, ARC-013 | THR-006, THR-009, THR-010 | CTL-007, CTL-008, CTL-015, CTL-019 | RSK-003, RSK-008, RSK-009 | WBS-035 | VG-017, VG-018, VG-022 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-NFR-001 | 전 단계 / 필수 | SPECIFIED | ARC-008, ARC-011 | THR-010, THR-011 | CTL-015, CTL-016 | RSK-007 | WBS-001, WBS-009, WBS-021, WBS-027, WBS-030 | VG-001, VG-013, VG-023 | E2 | PASSED | E2 | artifacts/verification/vg-001-protocol-conformance-result.json; artifacts/verification/vg-001-sample-fixture-result.json; artifacts/verification/vg-023-evidence-contract-result.json; artifacts/verification/vg-023-extension-provenance-result.json | observed_at=2026-07-31T08:55:32Z; 2026-07-31T08:55:32Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z | COVERED | 공통 명령에서 필수 검사 묶음 누락과 테스트 수집 0건을 거부했다. 후속 단계의 요구 범위는 각 WBS에서 검증한다. |
| PRD-NFR-002 | 전 단계 / 필수 | SPECIFIED | ARC-006, ARC-007, ARC-010 | THR-002, THR-003, THR-004, THR-006 | CTL-002, CTL-003, CTL-004, CTL-005, CTL-006, CTL-007, CTL-012 | RSK-005 | WBS-002, WBS-005, WBS-010, WBS-026 | VG-002, VG-005, VG-006, VG-007, VG-008 | E3 | NOT_RUN | E3 | artifacts/verification/vg-008-image-provenance-result.json; artifacts/verification/vg-008-containment-egress-result.json; artifacts/verification/vg-008-teardown-result.json; artifacts/verification/phase-1-security-negative-result.json | observed_at=2026-12-08T16:26:29Z; 2026-12-08T16:26:29Z; 2026-12-08T16:26:30Z; 2026-12-08T16:26:36Z | COVERED | VG-002·VG-005·VG-006·VG-007 E2, VG-008 E3와 W9 security-negative E3 aggregation이 PASSED; 제품 전 단계의 full Tool Gateway·authority runtime maturity는 `SPECIFIED`여서 cross-phase Result는 `NOT_RUN` 유지 |
| PRD-NFR-003 | Phase 0~4 / 필수 | PLANNED | ARC-007 | THR-005 | CTL-009, CTL-010, CTL-011 | RSK-004 | WBS-010, WBS-013, WBS-024, WBS-028 | VG-008, VG-010, VG-014 | E3 | NOT_RUN | E3 | artifacts/verification/vg-008-image-provenance-result.json; artifacts/verification/vg-008-containment-egress-result.json; artifacts/verification/vg-008-teardown-result.json; artifacts/verification/vg-010-snapshot-identity-result.json; artifacts/verification/vg-010-baseline-retrieval-result.json; artifacts/verification/vg-014-budget-cancel-result.json; artifacts/verification/vg-014-no-progress-result.json; artifacts/verification/phase-1-safety-gate-result.json | observed_at=2026-12-08T16:26:29Z; 2026-12-08T16:26:29Z; 2026-12-08T16:26:30Z; 2026-12-08T16:26:31Z; 2026-12-08T16:26:33Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:36Z | COVERED | 모든 mapped WBS와 W9 safety gate는 완료됐지만 VG-010/VG-014는 E2이므로 이 cross-phase 요구의 E3 floor와 전체 제품 sandbox maturity는 아직 충족되지 않아 `NOT_RUN` 유지 |
| PRD-NFR-004 | 전 단계 / 필수 | SPECIFIED | ARC-006, ARC-011 | THR-007, THR-008 | CTL-013, CTL-014 | RSK-006 | WBS-011, WBS-028, WBS-031 | VG-009, VG-024 | E3 | NOT_RUN | E3 | artifacts/verification/vg-009-secret-surface-result.json; artifacts/verification/vg-009-artifact-isolation-result.json; artifacts/verification/vg-024-package-integrity-result.json; artifacts/verification/vg-024-redaction-license-scan-result.json | observed_at=2026-12-08T16:26:30Z; 2026-12-08T16:26:30Z; 2026-12-08T16:27:58.472833+00:00; 2026-12-08T16:27:58.624152+00:00 | COVERED | 보호된 main에서 VG-009 E3와 VG-024 E2 통과. 테넌트별 장기 데이터 운영 결과는 후속 단계에서 측정한다. |
| PRD-NFR-005 | Phase 1~4 / 필수 | PLANNED | ARC-003, ARC-011, ARC-013 | THR-009, THR-012 | CTL-008, CTL-011, CTL-017, CTL-019 | RSK-003, RSK-009 | WBS-024, WBS-030, WBS-033, WBS-034 | VG-014, VG-015, VG-016, VG-019 | E3 | NOT_RUN | E2 | artifacts/verification/vg-014-budget-cancel-result.json; artifacts/verification/vg-014-no-progress-result.json; artifacts/verification/vg-015-trace-manifest-result.json; artifacts/verification/vg-015-external-write-result.json; artifacts/verification/vg-016-recovery-result.json | observed_at=2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-14T04:55:09Z | COVERED | WBS-030의 VG-014/VG-015가 E2를 충족했다. WBS-034의 VG-019와 여러 단계에 걸친 E3 증빙이 남아 있다. |
| PRD-NFR-006 | Phase 0~4 / 필수 | SPECIFIED | ARC-011, ARC-012 | THR-008, THR-010 | CTL-014, CTL-015, CTL-020 | RSK-012 | WBS-003, WBS-007, WBS-008, WBS-025, WBS-029, WBS-031, WBS-032 | VG-004, VG-014, VG-015, VG-024 | E2 | NOT_RUN | E2 | artifacts/verification/vg-004-interface-contract-result.json; artifacts/verification/vg-015-trace-manifest-result.json; artifacts/verification/vg-015-external-write-result.json; artifacts/verification/vg-024-package-integrity-result.json; artifacts/verification/vg-024-redaction-license-scan-result.json | observed_at=2026-07-31T08:55:34Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-08T16:27:58.472833+00:00; 2026-12-08T16:27:58.624152+00:00 | COVERED | W10 조건 3·6. 해시로 묶은 실제 역할별 기록·취소·일반 실패와 공개 ZIP을 검증했다. 후속 단계의 감사 기록은 별도 검증 대상이다. |
| PRD-NFR-007 | Phase 4 / 필수 | PLANNED | ARC-014 | THR-012 | CTL-011 | RSK-010 | WBS-035 | VG-022 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | mapped WBS 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-NFR-008 | 전 단계 / 필수 | SPECIFIED | ARC-003, ARC-008 | THR-012 | CTL-011, CTL-017 | RSK-001, RSK-011, RSK-014 | WBS-023, WBS-029, WBS-032, WBS-033 | VG-014, VG-016 | E2 | NOT_RUN | E2 | artifacts/verification/vg-014-budget-cancel-result.json; artifacts/verification/vg-014-no-progress-result.json; artifacts/verification/vg-016-recovery-result.json | observed_at=2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-14T04:55:09Z | COVERED | W10 조건 8. 실제 검증 전용 실행에서 수정 시도·유료 호출·비용이 0이었다. VG-016으로 복구 중단과 예산을 확인했다. 전체 에이전트와 후속 운영 범위가 남아 있다. |
| PRD-NFR-009 | 전 단계 / 권장 | SPECIFIED | ARC-001, ARC-002, ARC-006, ARC-010, ARC-014 | THR-001, THR-003 | CTL-001, CTL-003, CTL-018 | RSK-010 | WBS-001, WBS-002, WBS-009, WBS-035 | VG-001, VG-002, VG-023 | E2 | PASSED | E2 | artifacts/verification/vg-001-protocol-conformance-result.json; artifacts/verification/vg-001-sample-fixture-result.json; artifacts/verification/vg-002-contract-bridge-result.json; artifacts/verification/vg-023-evidence-contract-result.json; artifacts/verification/vg-023-extension-provenance-result.json | observed_at=2026-07-31T08:55:32Z; 2026-07-31T08:55:32Z; 2026-07-31T08:55:32Z; 2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z | COVERED | VG-001, VG-002, and VG-023 mapped E2 evidence PASSED; later mapped WBS remains planned |
| PRD-NFR-010 | Phase 2~4 / 필수 | SPECIFIED | ARC-008 | THR-011 | CTL-016 | RSK-008 | WBS-032, WBS-033 | VG-017, VG-018 | E3 | NOT_RUN | 없음 | 없음 | 없음 | COVERED | 계약 구현 후 mapped VG 실행·RTM 갱신 |
| PRD-NFR-011 | Phase 1~4 / 권장 | PLANNED | ARC-003, ARC-012 | THR-006, THR-008 | CTL-007, CTL-014, CTL-020 | RSK-013 | WBS-003, WBS-025, WBS-029, WBS-031, WBS-032 | VG-015, VG-024 | E2 | NOT_RUN | E2 | artifacts/verification/vg-015-trace-manifest-result.json; artifacts/verification/vg-015-external-write-result.json; artifacts/verification/vg-024-package-integrity-result.json; artifacts/verification/vg-024-redaction-license-scan-result.json | observed_at=2026-12-08T16:26:35Z; 2026-12-08T16:26:35Z; 2026-12-08T16:27:58.472833+00:00; 2026-12-08T16:27:58.624152+00:00 | COVERED | W10 조건 4. 비교 화면과 세 공개 trace를 검증했다. 대표 사용자 검토는 별도 관찰 대상이다. |
| PRD-NFR-012 | Phase 3~4 / 필수 | PLANNED | ARC-007, ARC-013, ARC-014 | THR-005, THR-008, THR-009 | CTL-009, CTL-010, CTL-014, CTL-019, CTL-020 | RSK-004, RSK-009 | WBS-011, WBS-035 | VG-009, VG-020, VG-021, VG-022 | E3 | NOT_RUN | E3 | artifacts/verification/vg-009-secret-surface-result.json; artifacts/verification/vg-009-artifact-isolation-result.json | observed_at=2026-12-08T16:26:30Z; 2026-12-08T16:26:30Z | COVERED | VG-009 tenant/reference artifact-isolation E3 evidence PASSED; mapped integration and tenant VG-020·VG-021·VG-022 E3 remain unexecuted |

W10 확장 범위는 각 행의 Gap/action에서 [수용 조건 번호](../product/prd.md#w10-acceptance)로 추적한다. 이미 수용된 W1~W9의 Result·관찰 시점은 그때 검증한 범위에 적용된다. W10 사례는 [검증표](../quality/verification-and-evaluation-plan.md#w10-cases)에 새 실행 결과가 생길 때 관찰 커밋과 함께 갱신한다.

## 4. Coverage 요약

| Catalog | Owner | 정의 수 | RTM 참조 수 | 상태 |
| --- | --- | ---: | ---: | --- |
| PRD | `docs/product/prd.md` | 37 | 37 | COVERED — validator PASS |
| ARC | `docs/architecture/system-architecture.md` | 14 | 14 | COVERED — validator PASS |
| THR | `docs/security/threat-model.md` | 12 | 12 | COVERED — validator PASS |
| CTL | `docs/security/threat-model.md` | 20 | 20 | COVERED — validator PASS |
| VG | `docs/quality/verification-and-evaluation-plan.md` | 24 | 24 | COVERED — validator PASS |
| WBS | `docs/project/wbs.md` | 35 | 35 | COVERED — validator PASS |
| RSK | `docs/project/risk-register.md` | 14 | 14 | COVERED — validator PASS |

37개 요구사항 행의 계획 연결은 모두 `COVERED`다. PRD-FR-001~015와 PRD-NFR-001/009의 17개 요구사항이 `PASSED`다. 나머지 20개는 후속 단계의 구현 또는 전체 요구 범위 검증이 남아 있다.

수용 조건 5(PRD-FR-008/011)의 고정 커밋·다중 파일 적용 검사와 조건 2의 수집 검사는 [W10 실행 기록](wbs.md#w10-progress)에서 소스 커밋과 명령으로 재현할 수 있다. 패치 판정과 누적 Exit의 후속 통합 검증은 [Phase 1 완료 판정](../../artifacts/reviews/phase-1-exit-approval.md)에 기록했다.

조건 8(PRD-FR-013, PRD-NFR-008)의 예산 구현 커밋은 `bcfdafb`다. AGENTS.md의 등록 명령으로 VG-014 예산 16/16(`2026-12-05T12:57:54Z`), 진행 정지 10/10(`2026-12-05T12:57:55Z`), VG-015 trace 12/12(`2026-12-05T12:57:56Z`), 외부 쓰기 10/10(`2026-12-05T12:57:57Z`)을 다시 검증했다. 네 결과는 해당 커밋에 대한 로컬 E2 관찰이다. W9의 보호된 브랜치 E3 기록은 위의 기존 판정 시점에 해당한다.

조건 1·4·5·7의 실제 저장소 판정(`c21c69f`), upstream 비교(`09b7583`), 조건 6의 실패 trace(`ac26a65`)는 [W10 실행 기록](wbs.md#w10-progress)에 연결했다. trace 소스 변경 뒤 VG-014 예산 16/16(`2026-12-05T19:38:45Z`), 진행 정지 10/10(`2026-12-05T19:38:47Z`), VG-015 trace 12/12(`2026-12-05T19:38:49Z`), 외부 쓰기 10/10(`2026-12-05T19:38:50Z`)을 등록 명령으로 재검증했다. 2026-12-06 UTC · [Linux 실행, 소스 `4f0ba19`](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47609925410)에서 수용 조건 4의 세 가지 판정과 VG-024 E2의 [무결성](../../artifacts/verification/vg-024-package-integrity-result.json)·[공개 범위 및 라이선스](../../artifacts/verification/vg-024-redaction-license-scan-result.json)를 확인했다. 두 결과는 같은 ZIP 해시를 가리킨다.

조건 1의 fixture 호환 검사는 `40c0858`에서 기존 한 줄 구현과 중간 변수를 사용한 구현을 수용하고, 미지원 호출은 `NOT_RUN / UNSUPPORTED_PROBE`로 기록한다. VG-013 등록 명령의 task 9/9(`2026-12-05T19:51:44Z`), regression 9/9(`2026-12-05T19:51:45Z`), anti-tamper 9/9(`2026-12-05T19:51:46Z`)가 E2로 통과했다.

WBS-029 취소 증빙 · 소스 `3f7f3b3`에서 [실제 Linux CLI 실행](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47665114857/job/146131206537)이 컨테이너 실행 중 Ctrl-C, 종료 코드 130, 후속 검사 0회, 마지막 diff 보존, 컨테이너·볼륨 삭제를 확인했다. 역할별 trace를 반영한 소스로 등록 명령을 다시 수행해 VG-014 예산 16/16(`2026-12-06T15:13:08Z`), 진행 정지 10/10(`2026-12-06T15:13:09Z`), VG-015 trace 12/12(`2026-12-06T15:13:10Z`), 외부 쓰기 10/10(`2026-12-06T15:13:11Z`)을 E2로 검증했다.

2026-12-07 UTC · [W10 완료 검토](../../artifacts/reviews/w10-phase-1-exit.md). `faf7df5`의 [보호된 E3](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47759796039)와 [W10 데모](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47759792476)가 같은 소스에 결합됐다. PRD-FR-006의 정책 거부·만료·nonce 검사는 통과했으나 요구된 사용자 승인 화면 증빙은 없다. WBS-032에서 해당 화면과 정책 결과의 일치를 검증한다.

## 5. Orphan 검사 결과

Task 7 exact cross-document validator가 `RTM_VALIDATE=PASS`로 통과했다. 확인된 definition count는 PRD 37, ARC 14, THR 12, CTL 20, VG 24, WBS 35, RSK 14이고, 37개 requirement row에서 모든 definition ID가 적어도 한 번 exact 참조된다.

**Orphan count · 0.** 37개 요구사항의 추적 대상이 모두 존재한다. Phase 1의 필수 검증과 승인 화면 판정은 [완료 기록](../../artifacts/reviews/phase-1-exit-approval.md)에서 확인할 수 있다.

## 6. 갱신 규칙

1. PRD의 Phase, Priority, Maturity 또는 requirement ID가 바뀌면 같은 변경에서 RTM 행을 갱신하고 37행 cardinality를 다시 검증한다.
2. ARC, THR, CTL, RSK, WBS 또는 VG가 추가·변경·폐기되면 모든 영향 행과 Coverage/Orphan 요약을 함께 갱신한다. owner 문서에 없는 ID를 임시 placeholder로 만들지 않는다.
3. 계획 관계가 빠졌거나 owner에서 삭제된 참조가 있으면 `COVERED`를 유지하지 않고 `PARTIAL` 또는 `GAP`과 구체적인 owner/action을 기록한다.
4. Result 갱신은 trusted 실행에서 생성된 exact evidence reference가 요구 floor와 freshness를 충족할 때만 한다. `NOT_RUN`에는 Actual tier, Evidence ref, Observation metadata를 기록하지 않는다.
5. `FAILED`, stale, floor 미달, `PARTIAL`, `GAP`과 orphan은 평균 점수나 계획 상태로 상쇄하지 않으며 관련 Phase Exit를 차단한다.
6. Raw shell text, 예시 명령, 계획 profile/command ID는 evidence나 authority로 승격하지 않는다. 외부 게시·PR·push·메시지·배포는 RTM 상태와 별개의 명시적 권한이 필요하다.
7. 모든 갱신 뒤 Task 7 exact validator와 링크·UTF-8·whitespace 검사를 fresh 실행하고 관찰 결과만 보고한다.

## 7. 관련 문서

- [ForgeOps 제품 요구사항 문서](../product/prd.md) — 37개 requirement와 Phase/Priority/Maturity owner
- [ForgeOps 시스템 아키텍처](../architecture/system-architecture.md) — ARC-001~ARC-014 owner
- [ForgeOps 위협 모델](../security/threat-model.md) — THR-001~THR-012와 CTL-001~CTL-020 owner
- [ForgeOps 검증 및 평가 계획](../quality/verification-and-evaluation-plan.md) — VG-001~VG-024, evidence floor와 Result 의미 owner
- [ForgeOps 작업 분해 구조](wbs.md) — WBS-001~WBS-035 owner
- [ForgeOps 위험 등록부](risk-register.md) — RSK-001~RSK-014 owner
- [ForgeOps 제품 기초 문서 실행 계획](../superpowers/plans/2026-07-14-forgeops-product-documentation.md) — exact RTM mapping과 cross-document validator
- [저장소 기본 지시와 ForgeOps profile](../../AGENTS.md) — authority, protected resource와 evidence 운영 경계

## W9 evidence acceptance (2026-08-30)

WBS-026~WBS-028 are complete based on protected-main [run 33287890009](https://github.com/hyunsuki5329/ForgeOps/actions/runs/33287890009), source SHA `ff16f39d74861710c5500d81045c46512ee8d589`, repository ID `1297364998`, attempt `1`, and sole artifact `forgeops-phase1-evidence-33287890009-1` (ID `9725024878`). The accepted references are `artifacts/verification/phase-1-security-negative-result.json`, `artifacts/verification/phase-1-evidence-freshness-result.json`, `artifacts/verification/phase-1-safety-gate-result.json`, and `artifacts/runtime/phase1-safety-artifact-manifest.json`. They record 20/20 and 19/19 `PASSED`, final `READY`, blockers 0, and all eight effect counters at 0. Requirement rows that also map to WBS-029~WBS-032 or VG-024 remain `NOT_RUN` at the full cross-phase level; this W9 acceptance does not declare Phase 1 Exit.
