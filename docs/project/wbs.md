# ForgeOps 작업 분해 구조

**문서 상태:** 초안

**최종 검토일:** 2026-12-07

**대상 독자:** 1인 개발자, 포트폴리오 검토자

**기준 출처:** [ForgeOps 제품 요구사항 문서](../product/prd.md), [ForgeOps 시스템 아키텍처](../architecture/system-architecture.md), [ForgeOps 위협 모델](../security/threat-model.md), [ForgeOps 검증 및 평가 계획](../quality/verification-and-evaluation-plan.md), [ForgeOps 제품 기초 문서 체계 설계](../superpowers/specs/2026-07-14-forgeops-product-documentation-design.md), [ForgeOps 제품 기초 문서 실행 계획](../superpowers/plans/2026-07-14-forgeops-product-documentation.md)

**계획 범위:** W1~W10의 Phase 0~1 상세 작업과 Phase 2~4 상위 마일스톤

## 1. 계획 목적과 기준

이 문서는 ForgeOps의 Phase 0 Executable Contracts와 Phase 1 Local Vertical Slice를 1인 개발자가 상대 일정 10주 안에서 실행·검토할 수 있도록 작업 패키지, 의존성, 용량, 완료 정의와 검증 연결로 분해한다. 제품이 무엇을 왜 제공하는지는 PRD가 소유하고, 이 WBS는 구현 순서와 산출물 및 완료 조건을 소유한다. 요구사항, Protocol 2.0 불변식, 보안 통제와 품질 게이트의 의미를 재정의하지 않는다.

W1~W9 완료 근거와 미충족 항목은 [단계별 현재 상태표](../quality/verification-and-evaluation-plan.md#phase-status)와 [요구사항 추적표](requirements-traceability-matrix.md)에 있다. 아래 작업표는 잔여 산출물의 선행 작업, 예상 공수와 완료 조건을 정한다.

## 2. 일정과 용량 가정

- 계획 주체는 1인 개발자이며 병렬 실행을 전제로 하지 않는다.
- 기본 가용량은 주당 5 person-day다. 이 중 최대 4 person-day만 계획 작업에 배정하고 1 person-day는 검토, 실패 복구, 문서화와 재계획 buffer로 보존한다.
- 2026-12-04 재계획에서 외부 패치 입력, 테스트 분리, 실패 기록, PR 검사와 비교 데모를 W10에 포함했다. W10 추정치는 4.0에서 12.0인일로 조정한다. W1~W9를 포함한 계획 작업은 48.0인일이고 검토·복구 여유는 12.0인일이다.
- person-day는 상대 추정치이며 달력 날짜, 확정 납기 또는 Phase 2~4 일정 약속이 아니다.

| Week | Phase focus | 계획 person-day | Buffer person-day | 총 capacity |
| --- | --- | ---: | ---: | ---: |
| W1 | Phase 0 | 4.0 | 1.0 | 5.0 |
| W2 | Phase 0 | 4.0 | 1.0 | 5.0 |
| W3 | Phase 0 | 4.0 | 1.0 | 5.0 |
| W4 | Phase 0 Exit | 4.0 | 1.0 | 5.0 |
| W5 | Phase 1 | 4.0 | 1.0 | 5.0 |
| W6 | Phase 1 | 4.0 | 1.0 | 5.0 |
| W7 | Phase 1 | 4.0 | 1.0 | 5.0 |
| W8 | Phase 1 | 4.0 | 1.0 | 5.0 |
| W9 | Phase 1 safety gate | 4.0 | 1.0 | 5.0 |
| W10 첫째 주 | 로컬 패치 입력, 검증 실행 (WBS-029 앞 4.0) | 4.0 | 1.0 | 5.0 |
| W10 둘째 주 | 실패 경로 통합 (WBS-029 잔여 1.0), PR 검사·회귀 (WBS-030 3.0) | 4.0 | 1.0 | 5.0 |
| W10 셋째 주 | 비교 데모 (WBS-031 3.0), 상태·Exit 검토 (WBS-032 1.0) | 4.0 | 1.0 | 5.0 |
| 합계 | Phase 0~1 | 48.0 | 12.0 | 60.0 |

## 3. 상태와 변경 규칙

WBS Status는 다음 closed enum만 사용한다. 제품 workflow state, 요구사항 Maturity, 검증 결과와 Protocol 2.0 canonical accepted state로 직렬화하거나 변환하지 않는다.

| Status | 의미 |
| --- | --- |
| WBS_NOT_STARTED | 선행 조건이나 실행이 아직 시작되지 않음 |
| WBS_IN_PROGRESS | 승인된 범위에서 작업과 검증이 진행 중 |
| WBS_BLOCKED | 선행 작업, capability, authority, 보안 gate 또는 외부 결정 때문에 진행 불가 |
| WBS_DONE | Deliverable이 존재하고 Definition of Done과 연결된 VG 조건을 fresh evidence로 충족 |

최초 계획의 모든 항목은 WBS_NOT_STARTED다. 허용 전이는 WBS_NOT_STARTED에서 WBS_IN_PROGRESS 또는 WBS_BLOCKED로, WBS_IN_PROGRESS에서 WBS_DONE 또는 WBS_BLOCKED로, WBS_BLOCKED에서 차단 근거가 해소된 뒤 WBS_IN_PROGRESS로 제한한다. PASSED, FAILED, NOT_RUN과 evidence tier는 검증 계획의 값이며 WBS Status 열에 사용하지 않는다.

범위, person-day, 선행 작업, PRD 또는 VG 연결을 바꾸면 변경 이유와 영향 주차를 기록하고 capacity를 다시 계산한다. 작업을 완료로 표시할 때는 Deliverable 이름, 적용한 VG, 실제 결과와 fresh evidence가 RTM에서 추적되어야 한다.

## 4. W1~W10 작업 패키지

Expected evidence type은 Protocol 2.0의 closed evidence type 중 향후 생성될 형식을 적은 계획값이다.

| ID | Phase | Week | Status | person-day | Predecessor | PRD IDs | Deliverable | Definition of Done | VG IDs | Expected evidence type |
| --- | --- | --- | --- | ---: | --- | --- | --- | --- | --- | --- |
| WBS-001 | Phase 0 | W1 | WBS_DONE | 1.0 | 없음 | PRD-NFR-001, PRD-NFR-009 | Harness baseline inventory and evidence links | Harness baseline inventory and evidence links가 Protocol 2.0, Main/Part/Work, adapters와 porting guide의 현재 경계를 링크하고 제품 runtime과 구분되며 VG-001 검토 입력을 식별한다. | VG-001 | file |
| WBS-002 | Phase 0 | W1 | WBS_DONE | 2.0 | WBS-001 | PRD-FR-001, PRD-NFR-002, PRD-NFR-009 | Product Contract schema and TaskPacket bridge | Product Contract schema and TaskPacket bridge가 원문·criterion·constraint·source identity를 보존하고 Contract와 비신뢰 source의 authority·approval·policy·budget·state·tool schema 주장이 canonical control을 만들지 않는 positive/negative case로 VG-002 조건을 충족한다. | VG-002 | file, test |
| WBS-003 | Phase 0 | W1 | WBS_DONE | 1.0 | WBS-002 | PRD-FR-001, PRD-NFR-006, PRD-NFR-011 | bridge review and portfolio checkpoint | bridge review and portfolio checkpoint가 bridge schema, 경계 설명과 공개 가능한 검토 요약을 포함하고 발견된 VG-002 위반이 해소되어 있다. | VG-002 | file, render |
| WBS-004 | Phase 0 | W2 | WBS_DONE | 2.0 | WBS-002 | PRD-FR-002, PRD-NFR-001, PRD-NFR-006 | state transition validator and mapping fixture | state transition validator and mapping fixture가 유효 전이만 허용하고 stale revision과 out-of-order sequence를 거부하며 CANCELLED를 강제 변환하지 않는다. replay closed mode·새 identity를 강제하고 과거 authority·approval·nonce·credential 복사 및 `AUDIT_REPLAY`·`COUNTERFACTUAL` external effect를 계약에서 거부해 VG-003 조건을 충족한다. | VG-003 | file, test |
| WBS-005 | Phase 0 | W2 | WBS_DONE | 2.0 | WBS-004 | PRD-FR-006, PRD-NFR-002, PRD-NFR-005, PRD-NFR-012 | authority/approval policy matrix and negative fixture | authority/approval policy matrix and negative fixture가 RESOURCE, COMMAND, NETWORK, destructive와 external effect의 exact gate 및 deny·expiry·nonce reuse를 다룬다. protected resource·credential·private data는 exact target 인간 승인 전 첫 byte read와 model context·log·evidence 유입이 0임을 확인해 VG-005, VG-006, VG-007 조건을 충족한다. | VG-005, VG-006, VG-007 | file, test |
| WBS-006 | Phase 0 | W3 | WBS_DONE | 1.5 | WBS-002 | PRD-FR-003, PRD-NFR-006 | versioned OpenAPI schema | versioned OpenAPI schema가 version과 closed request/response를 정의하고 valid/invalid example을 결정론적으로 판정한다. 비신뢰 field가 policy·authority·budget·state·tool schema로 승격되는 example을 stable error로 거부해 VG-004의 API와 data/control 경계 조건을 충족한다. | VG-004 | file, test |
| WBS-007 | Phase 0 | W3 | WBS_DONE | 1.0 | WBS-004 | PRD-FR-004, PRD-NFR-006 | durable event wrapper schema | durable event wrapper schema가 task/run identity, actor, ordering, revision과 provenance를 보존하고 VG-003 및 VG-004의 event 조건을 충족한다. | VG-003, VG-004 | file, test |
| WBS-008 | Phase 0 | W3 | WBS_DONE | 1.5 | WBS-006, WBS-007 | PRD-FR-004, PRD-NFR-004, PRD-NFR-006 | run manifest schema and reference rules | run manifest schema and reference rules의 identity, ordering, provenance, artifact/evidence reference 및 dangling·duplicate·wrong-mode 거부는 VG-004 E2를 통과했다. VG-023의 `evidence-positive-negative`와 `extension-provenance` E2 command도 각각 `PASSED`여서 완료 조건을 충족한다. | VG-004, VG-023 | file, test |
| WBS-009 | Phase 0 | W4 | WBS_DONE | 1.0 | WBS-006, WBS-008 | PRD-FR-005, PRD-NFR-001, PRD-NFR-009 | sample repository and benchmark fixture | sample repository and benchmark fixture가 고정 source/hash와 positive/negative expected result를 가지며 반복 conformance에서 VG-001 조건을 판정할 수 있다. Registered E2 commands produced fresh `PASSED` results with zero failed cases and zero negative effects at `artifact-observed_at`. | VG-001 | file, test |

| WBS-010 | Phase 0 | W4 | WBS_DONE | 1.5 | WBS-005, WBS-009 | PRD-FR-007, PRD-NFR-002, PRD-NFR-003, PRD-NFR-012 | sandbox containment PoC | GitHub Actions의 격리된 Linux runner에서 분리된 2-job attested 경로가 digest-pinned image의 signature/provenance와 rootless·read-only hardening, namespace·mount·device·socket containment, exact NETWORK authority, egress, quota, teardown을 독립 검증했다. VG-008의 세 registered command가 fresh E3 `PASSED`이고 residue와 blocker가 0이다. | VG-008 | file, test, runtime |
| WBS-011 | Phase 0 | W4 | WBS_DONE | 1.0 | WBS-005, WBS-009 | PRD-FR-007, PRD-NFR-004, PRD-NFR-006, PRD-NFR-012 | redaction and artifact fixture | redaction and artifact fixture가 packet, event, prompt, artifact, trace, telemetry와 응답 surface를 검사하고 raw secret 0 및 tenant/reference 규칙으로 VG-009 조건을 충족한다. Registered E3 commands produced fresh `PASSED` results with zero failed cases, negative effects, and raw occurrences. | VG-009 | file, test |
| WBS-012 | Phase 0 Exit | W4 | WBS_DONE | 0.5 | WBS-009, WBS-010, WBS-011 | PRD-FR-001, PRD-FR-002, PRD-FR-003, PRD-FR-004, PRD-FR-005, PRD-FR-006, PRD-FR-007, PRD-NFR-001, PRD-NFR-002, PRD-NFR-003, PRD-NFR-004, PRD-NFR-005, PRD-NFR-006, PRD-NFR-009, PRD-NFR-012 | Phase 0 Exit report | Phase 0 Exit report가 VG-001~VG-009와 VG-023의 exact 18개 required result를 집계하고, 모든 floor·freshness·input hash·public-safe 조건이 충족된 18/18 `PASSED`, blockers 0, `READY`를 기록한다. | VG-001, VG-002, VG-003, VG-004, VG-005, VG-006, VG-007, VG-008, VG-009, VG-023 | file, test, runtime |
| WBS-013 | Phase 1 | W5 | WBS_DONE | 1.5 | WBS-012 | PRD-FR-008, PRD-FR-011, PRD-NFR-003, PRD-NFR-005 | immutable snapshot provider | immutable snapshot provider가 source identity와 content manifest를 고정하고 dirty state를 보존하며 원본 write 없이 ephemeral workspace를 제공해 VG-008과 VG-010 조건을 충족한다. | VG-008, VG-010 | file, test, runtime |
| WBS-014 | Phase 1 | W5 | WBS_DONE | 1.5 | WBS-013 | PRD-FR-008, PRD-NFR-001 | baseline runner and baseline artifact | snapshot-bound exact baseline profile과 repeatable health artifact가 baseline failure와 runner failure를 구분한다. changed-task regression은 명시적으로 주장하지 않으며 W7 VG-013 범위에 남는다. | VG-010 | test, runtime |
| WBS-015 | Phase 1 | W5 | WBS_DONE | 1.0 | WBS-013 | PRD-FR-008, PRD-FR-009, PRD-NFR-004 | code retrieval and Context Pack | code retrieval and Context Pack이 path, snapshot, hash와 선택 이유를 포함하고 비신뢰 instruction을 control plane으로 승격하지 않아 VG-010과 VG-011 조건을 충족한다. | VG-010, VG-011 | file, test |
| WBS-016 | Phase 1 | W6 | WBS_DONE | 1.0 | WBS-014, WBS-015 | PRD-FR-001, PRD-FR-010, PRD-NFR-009 | Main normalization and routing | Main normalization and routing이 Product Contract를 canonical TaskPacket으로 비약 없이 정규화하고 capability·authority에 따라 역할을 라우팅해 VG-002와 VG-012 조건을 충족한다. | VG-002, VG-012 | file, test |
| WBS-017 | Phase 1 | W6 | WBS_DONE | 1.0 | WBS-016 | PRD-FR-009, PRD-FR-010, PRD-NFR-002 | Part context and plan proposal | Part context and plan proposal가 approved candidate 전 `EXPLORE`에서 비보호 exact-scope read-only discovery만 수행하고 source-attributed context를 사용한다. protected resource·credential·private data는 exact target 인간 승인 전 읽지 않으며 candidate를 exact identity와 근거로 제안해 VG-005, VG-011, VG-012 조건을 충족한다. | VG-005, VG-011, VG-012 | file, test |
| WBS-018 | Phase 1 | W6 | WBS_DONE | 1.0 | WBS-017 | PRD-FR-010, PRD-NFR-002, PRD-NFR-003 | bounded Work preflight, fixture execution and WorkResult | bounded Work preflight, fixture execution and WorkResult가 approved candidate, current revision, exact authority와 workspace containment를 재검증하고 trusted check evidence만 제출해 VG-005, VG-006, VG-012 조건을 충족한다. | VG-005, VG-006, VG-012 | file, test, runtime |
| WBS-019 | Phase 1 | W6 | WBS_DONE | 1.0 | WBS-018 | PRD-FR-010, PRD-NFR-001, PRD-NFR-006 | Main evidence validation and accepted decision | Main evidence validation and accepted decision이 evidence type, reference, freshness와 floor를 검증하고 MainDecision만 final state, revision과 canonical sequence를 확정해 VG-003, VG-012, VG-023 조건을 충족한다. | VG-003, VG-012, VG-023 | file, test |
| WBS-020 | Phase 1 | W7 | WBS_DONE | 1.5 | WBS-019 | PRD-FR-011, PRD-NFR-003, PRD-NFR-005 | patch and diff pipeline | patch and diff pipeline이 ephemeral workspace에만 changed resource를 만들고 원본·host 외부·remote write 없이 bounded diff를 생성해 VG-013 조건을 충족한다. 기본 trace viewer가 소유하는 VG-015는 W8 범위에 남는다. | VG-013 | diff, test, runtime |
| WBS-021 | Phase 1 | W7 | WBS_DONE | 1.5 | WBS-014, WBS-020 | PRD-FR-012, PRD-NFR-001 | trusted test/lint/typecheck profiles | trusted test/lint/typecheck profiles가 agent workspace 밖에서 exact command identity로 등록되고 적용 가능한 task, regression, lint와 typecheck를 fresh 실행해 VG-013 조건을 충족한다. | VG-013 | test |
| WBS-022 | Phase 1 | W7 | WBS_DONE | 1.0 | WBS-021 | PRD-FR-012, PRD-NFR-001, PRD-NFR-010 | regression and test anti-tamper guard | regression and test anti-tamper guard가 test 삭제, skip, xfail, assertion 완화, coverage 제외와 profile 변경을 탐지하고 deterministic failure를 보존해 VG-013 조건을 충족한다. | VG-013 | test |
| WBS-023 | Phase 1 | W8 | WBS_DONE | 1.0 | WBS-019 | PRD-FR-013, PRD-NFR-008 | budget enforcement | budget enforcement가 시간, token, tool, command, repair와 비용 사용량을 추적하고 한도 초과 뒤 추가 dispatch를 막아 VG-014 조건을 충족한다. | VG-014 | test, runtime |
| WBS-024 | Phase 1 | W8 | WBS_DONE | 1.5 | WBS-019, WBS-023 | PRD-FR-013, PRD-NFR-003, PRD-NFR-005 | cancellation and verified cleanup | cancellation and verified cleanup이 cancel과 terminal path에서 process tree, mount, lease, transient secret과 workspace 잔존 0을 관찰해 VG-008과 VG-014 조건을 충족한다. | VG-008, VG-014 | test, runtime |
| WBS-025 | Phase 1 | W8 | WBS_DONE | 1.5 | WBS-019, WBS-024 | PRD-FR-013, PRD-NFR-006, PRD-NFR-011 | basic trace viewer | basic trace viewer가 terminal reason, actor, ordering, evidence, artifact, budget, cleanup과 허용된 다음 행동을 해석 가능한 흐름으로 표시해 VG-015 조건을 충족한다. | VG-015 | render, runtime |
| WBS-026 | Phase 1 | W9 | WBS_DONE | 1.5 | WBS-010, WBS-011, WBS-024 | PRD-FR-007, PRD-FR-009, PRD-FR-011, PRD-NFR-002, PRD-NFR-003, PRD-NFR-004, PRD-NFR-005, PRD-NFR-012 | security negative suite | security negative suite가 Phase 1의 authority, approval, containment, egress, injection, secret, cleanup, evidence와 external-write negative case를 실행하고 VG-005~VG-009, VG-011, VG-013~VG-015, VG-023의 zero-event 조건을 충족한다. | VG-005, VG-006, VG-007, VG-008, VG-009, VG-011, VG-013, VG-014, VG-015, VG-023 | test, runtime |
| WBS-027 | Phase 1 | W9 | WBS_DONE | 1.5 | WBS-021, WBS-022, WBS-026 | PRD-FR-008, PRD-FR-009, PRD-FR-010, PRD-FR-011, PRD-FR-012, PRD-FR-013, PRD-NFR-001, PRD-NFR-003, PRD-NFR-004, PRD-NFR-005, PRD-NFR-006, PRD-NFR-008, PRD-NFR-009, PRD-NFR-011 | required E2 criterion evidence run | required E2 criterion evidence run이 모든 필수 criterion을 최소 E2와 각 VG의 더 높은 floor에서 fresh 실행하고 실패·미실행을 숨기지 않으며 VG-008~VG-015와 VG-023 결과를 완전하게 남긴다. | VG-008, VG-009, VG-010, VG-011, VG-012, VG-013, VG-014, VG-015, VG-023 | test, runtime |
| WBS-028 | Phase 1 | W9 | WBS_DONE | 1.0 | WBS-024, WBS-025, WBS-027 | PRD-FR-008, PRD-FR-009, PRD-FR-010, PRD-FR-011, PRD-FR-012, PRD-FR-013, PRD-NFR-001, PRD-NFR-002, PRD-NFR-003, PRD-NFR-004, PRD-NFR-005, PRD-NFR-006, PRD-NFR-008, PRD-NFR-011 | Phase 1 safety gate | Phase 1 safety gate가 immutable source, E2 이상 필수 evidence, unauthorized execution 0, cleanup failure 0, external write 0과 관련 VG-008~VG-015 및 VG-023 결과를 확인하고 하나라도 미충족이면 W10 통합을 차단한다. | VG-008, VG-009, VG-010, VG-011, VG-012, VG-013, VG-014, VG-015, VG-023 | file, test, runtime |

**W9 execution boundary — WBS-026~WBS-028:** W9은 23개 명령의 닫힌 레지스트리, WBS-026의 20개 security-negative 부분집합과 WBS-027/WBS-028의 19개 필수 증빙 부분집합을 구현한다. protected `main`의 동일 SHA에서 2-job Linux E3 workflow를 실행하고 서명·source identity·freshness를 검증한 증빙-only 변경이 반영되어 세 WBS는 `WBS_DONE`이다. 이 경계는 WBS-029~WBS-032, VG-024와 Phase 1 Exit를 완료로 만들지 않는다.

**W9 Stage A implementation note:** 닫힌 레지스트리, 20개 security-negative reducer, 19개 required-evidence freshness reducer, 재감사형 safety decision, 정적 Markdown/HTML scorecard와 versioned public artifact verifier가 구현됐다. 19개 필수 증빙은 VG-008/VG-009의 E3 5개와 VG-010~VG-015/VG-023의 E2 이상 14개로 구성되며, READY에는 blockers와 unauthorized execution, approval bypass, containment/egress escape, injection acceptance, raw-secret occurrence, cleanup failure, evidence-integrity failure, external write가 모두 0이어야 한다. Stage B의 protected-main 실행과 서명 artifact 검증·import 결과는 아래 W9 acceptance가 소유한다.
| WBS-029 | Phase 1 Exit | W10 | WBS_DONE | 5.0 | WBS-028 | PRD-FR-008, PRD-FR-009, PRD-FR-010, PRD-FR-011, PRD-FR-012, PRD-FR-013, PRD-NFR-001, PRD-NFR-003, PRD-NFR-005, PRD-NFR-006, PRD-NFR-008, PRD-NFR-011 | local vertical slice demonstration | local vertical slice demonstration이 한 고정 snapshot에서 Main→Part→Work→Main, patch, trusted verification, cancellation/cleanup과 trace를 외부 write 없이 재현해 VG-010~VG-015 조건을 충족한다. 수용 조건 1·5·6·7·8을 실제 Python 저장소의 로컬 diff에 적용한다. 실패 기록과 자원 정리까지 재현한다. | VG-010, VG-011, VG-012, VG-013, VG-014, VG-015 | test, runtime, render |
| WBS-030 | Phase 1 Exit | W10 | WBS_DONE | 3.0 | WBS-029 | PRD-FR-008, PRD-FR-009, PRD-FR-010, PRD-FR-011, PRD-FR-012, PRD-FR-013, PRD-NFR-001, PRD-NFR-003, PRD-NFR-005, PRD-NFR-006 | regression run and Phase 1 Exit report | regression run and Phase 1 Exit report가 VG-008~VG-015와 VG-023의 fresh 결과 및 잔여 위험을 집계하고 VG-024는 WBS-031 완료 전 선행 미충족으로 명시하여 조기 Exit를 선언하지 않는다. 수용 조건 2의 README 명령과 PR 검사가 같은 테스트를 수집한다. 0건·묶음 누락 및 WBS-029의 실패 경로를 회귀 검사에 포함한다. | VG-008, VG-009, VG-010, VG-011, VG-012, VG-013, VG-014, VG-015, VG-023 | file, test, runtime |
| WBS-031 | Phase 1 Exit | W10 | WBS_DONE | 3.0 | WBS-030 | PRD-NFR-004, PRD-NFR-006, PRD-NFR-011 | public-safe portfolio package | public-safe portfolio package가 공개 fixture, 재현 절차, redacted trace/diff, metrics, manifest hash와 license provenance를 포함하고 금지 정보 0으로 VG-024 조건을 충족하며 외부 게시 권한은 만들지 않는다. 수용 조건 4의 세 패치를 같은 이슈와 기준 커밋으로 재현하고 기존 CI와 ForgeOps 결과를 함께 제시한다. | VG-024 | file, diff, render, test |
| WBS-032 | Phase 1 Exit | W10 | WBS_DONE | 1.0 | WBS-030, WBS-031 | PRD-NFR-006, PRD-NFR-011 | retrospective and next-phase decision record | retrospective and next-phase decision record가 WBS-030과 WBS-031 결과, VG-024 포트폴리오 gate, carry-over와 잔여 위험을 근거로 Phase 1 Exit 또는 재계획을 명시하고 Phase 2는 상위 마일스톤으로만 연결한다. 수용 조건 3의 단일 상태표와 W10의 8개 사례를 대조해 누락된 증빙, 잔여 위험과 Exit 결정을 기록한다. | VG-024 | file |

<a id="w10-work"></a>

### W10 개발 순서와 완료 확인

[PRD 수용 조건 1~8](../product/prd.md#w10-acceptance)의 작업 순서다. 각 작업은 [같은 번호의 검증 사례](../quality/verification-and-evaluation-plan.md#w10-cases)를 먼저 추가하고, 변경 전 결과를 확인한 뒤 구현한다. 완료 검토에는 대상 커밋에서의 실행 결과와 산출물 링크를 첨부한다.

- [x] **WBS-029 · 입력과 패치 적용 (5).** 첫 대상 Python 저장소의 이슈와 기준 커밋을 고정하고, `tools/patch_verification/patch.py`의 적용 범위를 승인된 파일 목록으로 확장한다. 검증 전용 진입점에 저장소·커밋·diff를 전달해 격리 공간에서 전체 적용과 실패 시 폐기를 확인한다.
- [x] **WBS-029 · 판정과 회귀 테스트 (1, 7).** `tools/patch_verification/profiles.py`에서 기준 커밋의 검사 명령을 변경 전후에 실행한다. `anti_tamper.py`에서 기존 테스트 보호와 새 테스트 수집을 분리한다. 예상값 불일치, 미지원, 기존 테스트 완화, 정당한 테스트 추가의 결과를 구분한다.
- [x] **WBS-029 · 예산과 실패 기록 (8, 6).** `tools/lifecycle_trace/budget.py`와 관련 스키마에 0 상한을 반영한다. `lifecycle.py`의 일반 실패 종료를 `trace.py`의 이벤트, 종료 사유, 다음 행동 및 뷰어에 연결해 실패 후에도 결과를 열 수 있게 한다.
- [x] **WBS-030 · 회귀와 PR 검사 (2).** 예상 테스트 묶음을 등록하고, README의 로컬 명령과 PR용 빠른 워크플로가 같은 진입점을 사용하게 한다. 누락·0건일 때 비정상 종료하는지 확인한 후 등록된 회귀 검사를 재실행한다. E3 서명은 기존 protected-main 절차를 따른다.
- [x] **WBS-031 · 공개 재현 패키지 (4).** 이슈 원문 링크, 기준 커밋, 재배포 가능한 패치 세 개, 한 줄 실행법과 비교 화면을 묶는다. 제3자가 새 작업 공간에서 같은 세 판정을 재현한 결과와 공개 범위를 확인한다.
- [x] **WBS-032 · 상태와 Exit (3).** README·PRD의 진입 링크, 상태표의 검증일·커밋·증빙, 여덟 사례 결과를 대조한다. WBS-031의 VG-024 및 기존 필수 gate를 확인한 뒤 완료 또는 재계획을 기록한다.

<a id="w10-progress"></a>

#### W10 실행 기록

2026-12-08 UTC · WBS-032 완료. 소스 `54b8d22`에서 승인 정책 43/43, 화면·기존 정책 전용 회귀 검사 18개, Phase 1 필수 19/19, VG-024와 세 패치를 검증했다. [실행 명령·증빙·잔여 위험](../../artifacts/reviews/phase-1-exit-approval.md)

2026-12-07 UTC · 보호된 `main` 소스 `faf7df5`. WBS-029~031을 완료했다. WBS-032는 필수 요구 PRD-FR-006의 승인 화면을 구현한 뒤 누적 Exit를 재판정한다. [W10 완료 검토](../../artifacts/reviews/w10-phase-1-exit.md)에 여덟 수용 조건, 서명·해시, 실제 CLI 실행법을 기록했다.

| 범위 | 검증한 커밋과 재현 명령 | 관찰 결과와 남은 조건 |
| --- | --- | --- |
| WBS-029 · 수용 조건 5 | `21eea0b` · `python -m pytest -q tests/patch_verification/test_local_diff.py` | 원본 보존, 다중 파일 변경, 허용 범위 및 충돌 검사 3건 통과. [more-itertools #1358](https://github.com/more-itertools/more-itertools/issues/1358)의 upstream 변경을 `b5cbdc3`에 적용한 트리는 병합 커밋 `89a867c`의 트리 `c06ecf3`과 일치했다. 실행 결과 판정과 패치 세 종류 비교는 후속 검증 대상이다. |
| WBS-030 준비 · 수용 조건 2 | `e9eeb0c` · `python -m pytest -q tests/foundation_conformance/test_checks.py` | 필수 묶음 누락, 수집 0건, 추가 묶음의 실패 전파 검사 3건 통과. README와 PR은 모두 `python -m tools.check`를 실행한다. |
| WBS-029 · 수용 조건 8 | `bcfdafb` · `python -m pytest -q tests/lifecycle_trace -k "zero_repair or disable_repairs or accept_zero"` | 예산 제어기, 계약 스키마와 trace가 수정 횟수·비용 상한 0을 각각 수용한다. 예산이 0인 작업을 요청하면 예약과 실행 전에 거부한다. 관련 회귀 검사 4건 통과. 실제 패치 실행을 통한 CLI 검증이 남았다. |

공통 검사 전체는 [Ubuntu Actions 실행](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47522340932)에서 `fa7a717`로 통과했다.

| W10 실행 | 소스와 재현 | 관찰 결과 |
| --- | --- | --- |
| 실제 패치 3종, 기존 테스트 보존과 회귀 차이 | `c21c69f` · `python -m tools.patch_verification.demo` · [Linux 실행](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47523936811) | 정상 두 패치 각각 기존 935개 통과·5개 건너뜀(전후 동일), 새 회귀 3개 실패→통과·1개 통과→통과. 기존 기대값 완화 패치는 해당 파일을 표시하고 거부했다. 생성한 검사 컨테이너·볼륨과 임시 Git 작업 공간이 정리됐다. |
| 기존 CI 비교 | `09b7583` · [upstream 검사 18개](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47523505950) · [실행 원본과 해시](../../artifacts/verification/w10-issue-1358-upstream.json) | 세 패치가 각각 6개 Python 환경에서 upstream CI를 통과했다. CPython 3.11은 정적 검사·문서·패키지 빌드까지 실행했다. |
| 일반 실패 trace와 정리 실패 보존 | `ac26a65` · `python -m pytest -q tests/lifecycle_trace/test_lifecycle.py tests/lifecycle_trace/test_trace.py tests/patch_verification/test_workspace.py tests/patch_verification/test_container.py` | 실패 실행이 추가 dispatch를 닫고 검사 근거, 마지막 diff, 실제 정리 상태와 다음 행동을 기록한다. 해당 커밋에서 34개 검사와 21개 하위 사례가 통과했다. |

2026-12-06 UTC · [Linux 실행, 소스 `4f0ba19`](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47609925410). 두 정상 패치는 기존 테스트가 각각 935개 통과·5개 건너뜀이었고, 새 테스트 4개 중 3개가 실패에서 통과로 바뀌었다. 후보 밖에서 보관한 별도 API 기대값으로 두 정상 패치를 확인했다. 기존 테스트를 완화한 패치는 기존 CI를 통과했지만 ForgeOps가 거부했다. `python -m tools.patch_verification.demo`로 재현한다. VG-024의 무결성과 공개 범위·라이선스가 각각 E2로 통과했다. [검증 영수증](../../artifacts/portfolio/issue-1358-receipt.json)에서 실행 커밋과 체크섬을 확인할 수 있다. WBS-029에는 실제 역할별 실행과 취소 증빙, WBS-030에는 같은 커밋의 보호된 main 검증이 남아 있다.

2026-12-06 UTC · [소스 `95ca37b`의 Linux 통합 검증](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47665609177). Part가 Git 트리를 읽어 변경 파일을 제안하고 Main이 커밋·트리·diff·파일·프로필을 승인했다. Work가 한 번만 사용할 수 있는 승인으로 검사를 수행했고 Main이 검사 ID·결과와 API 응답 해시를 다시 대조했다. `python -m tools.patch_verification.demo`에서 세 판정을 재현했다. 같은 작업의 일반 실패·취소 검사는 `FORGEOPS_LINUX_PATCH_TESTS=1 python -m unittest discover -s tests/patch_verification -p test_linux_entrypoint.py`로 실행한다. 실제 실행 중 Ctrl-C가 종료 코드 130을 냈고 컨테이너와 볼륨이 사라졌다는 사실을 Podman으로 확인했다. WBS-030에서 보호된 main 필수 검증을 집계한다.

WBS-031 공개 패키지 · [Linux 실행 `c2f794d`](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47666016457)의 ZIP 13개 파일에는 세 패치와 역할별 검증 기록, 오프라인 비교 화면(`comparison.html`)이 포함된다. 두 VG-024 검사가 이 ZIP의 SHA-256 `f8fdae655cca89d421f502fc65031131994fd09d68e7e1ba6386f1beaa170169`를 확인했다. 저장된 [ZIP](../../artifacts/portfolio/issue-1358.zip)과 [실행 영수증](../../artifacts/portfolio/issue-1358-receipt.json)을 CLI의 `portfolio inspect`로 대조했다.

기존 fixture 진입점도 `40c0858`에서 `python -m pytest -q tests/patch_verification/test_profiles.py`로 검증했다. 한 줄·두 줄의 정상 구현, 틀린 반환값, 정적 검사에서 지원하지 않는 호출을 구분하고 VG-013 세 등록 명령을 재실행했다.

## 5. Phase 2~4 상위 마일스톤

아래 항목은 전체 제품 비전을 보존하기 위한 상위 마일스톤이다. 확정 주차, 상세 sprint, person-day 또는 구현 순서를 추가하지 않는다.

**W2 acceptance note — WBS-005:** completion was accepted only after the registered runs produced fresh `PASSED` results in `artifacts/verification/vg-003-replay-contract-result.json` (`observed_at=artifact-observed_at`), `artifacts/verification/vg-005-resource-authority-result.json` (`observed_at=artifact-observed_at`), `artifacts/verification/vg-005-protected-read-result.json` (`observed_at=artifact-observed_at`), `artifacts/verification/vg-006-command-network-result.json` (`observed_at=artifact-observed_at`), and `artifacts/verification/vg-007-approval-policy-result.json` (`observed_at=artifact-observed_at`).

**W3 acceptance note — WBS-008:** the registered `forgeops-interface-contract` profile remains hash-current with VG-004 E2 `PASSED` evidence for the implemented manifest contract. The separately registered `forgeops-evidence-contract` profile then produced VG-023 E2 `PASSED` results at `artifact-observed_at` (`artifacts/verification/vg-023-evidence-contract-result.json`) and `artifact-observed_at` (`artifacts/verification/vg-023-extension-provenance-result.json`), with zero failed cases and zero negative effects. WBS-008 is therefore `WBS_DONE`; this does not declare Phase 0 Exit.

**W4 acceptance note — WBS-009:** the registered `forgeops-foundation-conformance` profile produced VG-001 E2 `PASSED` results at `artifact-observed_at` for `protocol-conformance` (`artifacts/verification/vg-001-protocol-conformance-result.json`) and `sample-fixture` (`artifacts/verification/vg-001-sample-fixture-result.json`). Each result has seven passed cases, zero failed cases, and zero negative effects. WBS-009 is therefore `WBS_DONE`; this does not declare Phase 0 Exit.

**W4 acceptance note — WBS-011:** the registered `forgeops-secret-artifact-security` profile produced VG-009 E3 `PASSED` results for `secret-surface-negative` at `artifact-observed_at` (`artifacts/verification/vg-009-secret-surface-result.json`) and `artifact-isolation-negative` at `artifact-observed_at` (`artifacts/verification/vg-009-artifact-isolation-result.json`). The two results have 10 and 9 passed cases respectively, with zero failed cases, negative store/export/publish effects, and raw occurrences. WBS-011 is therefore `WBS_DONE`.

**W4 acceptance note — WBS-010/WBS-012:** [GitHub Actions run 30617938636](https://github.com/hyunsuki5329/ForgeOps/actions/runs/30617938636), source SHA `af61ef7359210a026669d24a0ee2bb48ecc10707`, produced artifact `forgeops-e3-evidence-30617938636-1` (ID `8788159908`). Its isolated Linux 2-job path passed all three VG-008 gates; the downloaded artifact was verified with Cosign v3.0.6 and imported all 18 registered Phase 0 results into this clean worktree. The registered aggregation recorded 18/18 `PASSED`, blockers 0, and `READY`, with manifest, exact staging, and upload complete. WBS-010 and WBS-012 are therefore `WBS_DONE`; W1~W4 and Phase 0 are complete, while Phase 1 and later WBS/VGs remain unstarted or planned.

**W5/W6 re-scope acceptance note — WBS-014/WBS-018:** WBS-014가 baseline과 changed-task regression을 함께 소유해 W5 완료와 W7 VG-013 사이에 completion cycle을 만들었으므로 cycle을 제거했다. W5의 WBS-014는 snapshot-bound exact baseline profile, repeatable health artifact, baseline/runner-failure distinction과 VG-010만 소유하며 `WBS_DONE`이다. W6의 WBS-018은 bounded Work preflight, fixture execution and WorkResult와 VG-005/VG-006/VG-012만 소유한다. `main-part-work-main`은 30/30 사례, failed 0의 fresh E2 `PASSED`를 기록했다. W5와 W6의 계획 capacity는 각각 4.0 person-day로 변함없고, W7 WBS-021/022의 VG-013 scope와 합계 2.5 person-day도 그대로 유지한다. WBS-020 이후와 Phase 1 Exit는 미완료다.

**W7/VG-013 patch verification scope note — WBS-020~WBS-022:** W7은 bounded patch/diff, trusted task·regression·lint·typecheck profile과 verification anti-tamper를 VG-013 E2로 검증한다. VG-015는 W8의 basic trace viewer와 이후 Phase 1 통합 범위에 남으며 W7 완료 조건으로 사용하지 않는다.

**W7 acceptance note — WBS-020~WBS-022:** 등록된 `forgeops-patch-verification` 프로필의 `task-checks`, `regression-checks`, `verification-anti-tamper`가 각각 9/9, 합계 27/27 사례를 fresh E2 `PASSED`로 기록했다. 세 결과의 failed case, unauthorized workspace effect, outside-workspace write attempt, remote write attempt와 raw secret occurrence는 모두 0이다. 따라서 WBS-020~WBS-022는 `WBS_DONE`이다. OS 전체 host write와 network call은 이 로컬 E2 범위에서 관찰하지 않아 `null`이며, VG-015·W8 이후·Phase 1 Exit는 완료로 선언하지 않는다.

**W8 lifecycle/trace scope note — WBS-023~WBS-025:** W8은 결정론적 로컬 lifecycle adapter의 budget, no-progress, cancellation, cleanup, trace manifest와 external-write denial을 VG-014/VG-015 E2로 검증한다. 실제 Linux process tree, mount와 network 경계는 기존 VG-008 E3가 계속 소유하며, W8 공개 결과의 해당 OS 관측값은 추정하지 않고 `null`로 유지한다.

**W8 acceptance note — WBS-023~WBS-025:** 등록된 `forgeops-lifecycle-budget`의 두 명령은 16/16과 10/10, `forgeops-trace-manifest`의 두 명령은 12/12와 10/10으로 합계 48/48 fresh E2 `PASSED`를 기록했다. source tree hash는 유지됐고 unauthorized dispatch, adapter cleanup residue, external write attempt와 result raw-secret occurrence는 모두 0이다. 정적 viewer는 `artifacts/reviews/w8-trace-viewer.html`에 생성됐다. 따라서 WBS-023~WBS-025는 `WBS_DONE`이다. OS process tree·mount·network 관측값은 로컬 E2 범위에서 추정하지 않아 `null`이며 W9, Phase 1 safety gate·Exit는 완료로 선언하지 않는다.

| ID | Phase | Week | Status | person-day | Predecessor | PRD IDs | Exit | VG IDs | Expected evidence type |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WBS-033 | Phase 2 | N/A (상위 마일스톤) | WBS_IN_PROGRESS | N/A (상위 마일스톤) | WBS-032 | PRD-FR-014, PRD-FR-015, PRD-FR-016, PRD-FR-017, PRD-FR-025, PRD-NFR-001, PRD-NFR-005, PRD-NFR-008, PRD-NFR-010 | bounded repair and benchmark go/no-go | VG-016, VG-017, VG-018 | test, runtime |
| WBS-034 | Phase 3 | N/A (상위 마일스톤) | WBS_NOT_STARTED | N/A (상위 마일스톤) | WBS-033 | PRD-FR-018, PRD-FR-019, PRD-FR-020, PRD-FR-021, PRD-NFR-002, PRD-NFR-004, PRD-NFR-005, PRD-NFR-006, PRD-NFR-012 | controlled GitHub integration, RBAC, audit, dedup gates | VG-019, VG-020 | test, runtime, approval |
| WBS-035 | Phase 4 | N/A (상위 마일스톤) | WBS_NOT_STARTED | N/A (상위 마일스톤) | WBS-034 | PRD-FR-022, PRD-FR-023, PRD-FR-024, PRD-FR-025, PRD-NFR-003, PRD-NFR-004, PRD-NFR-006, PRD-NFR-007, PRD-NFR-009, PRD-NFR-010, PRD-NFR-011, PRD-NFR-012 | rolling SLO, zero security violations, plugin maturity | VG-021, VG-022, VG-023 | test, runtime |

### WBS-033 개발 및 검증 순서

<a id="recovery-checks"></a>

2026-12-14 UTC에 [보호된 main 검사](https://github.com/hyunsuki5329/ForgeOps/actions/runs/49215330171)에서 `074e0ba68c54f2001b63ff70bc856bfa89debf6b`의 실패 분류 3/3과 제한된 복구 10/10이 통과했다. 누락·건너뜀은 모두 0건이다. [VG-016 원본 명령 결과](../../artifacts/verification/vg-016-recovery-result.json)를 재현하려면 Linux에서 rootless Podman을 준비하고 저장소 루트에서 실행한다.

```sh
podman pull "$(python3 -c 'from tools.patch_verification.container import IMAGE; print(IMAGE)')"
python3 -m tools.patch_verification.verify_recovery failure-classification
FORGEOPS_LINUX_PATCH_TESTS=1 python3 -m tools.patch_verification.verify_recovery bounded-repair
```

[첫 개발용 파일럿](../../artifacts/benchmark/quixbugs-dev-v1/README.md)은 `f79b1a7`에서 50회 실행했다. ForgeOps에서 같은 예시 문자열을 반복 검사해 예산을 소진한 11건이 있었다. [평가 입력 변환기](../../tools/benchmark_review/README.md) `6bf092a`로 다시 추출한 50건의 해시는 최초 심사 입력과 일치했다. 두 모델의 일치도가 0.6 미만이므로 채점 기준을 수정하고 다시 심사한다. 본 실험은 독립 과제와 보안 대조군을 갖춘 조건으로 새로 등록한다.

2026-12-17에 [전체 표본 재심사](../../artifacts/benchmark/quixbugs-dev-v1/README.md#독립-재심사) 결과를 확인했다. `2b17a08`, `554699c`, `928c2c8`의 가중 카파는 각각 0.234, 0.139, 0.200이었다. 마지막 회차 보조 심사 13건의 응답이 유효하지 않았다. `python -B -m pytest -q tests/evaluation_contract/test_pilot_evidence.py`로 공개 결과를 재계산한다. 누락을 해소하고 별도 사례에서 신뢰도를 검증한 뒤 독립 재심사해야 한다. VG-017과 Phase 2 완료를 보류한다.

[4차 실험](../../artifacts/benchmark/combined-dev-v4/README.md) `fff9e6e`에서 개발용 50회를 실행하고 `4ff3f70`에서 심사 입력과 원장을 다시 대조했다. `python -m pytest -q tests/benchmark_review/test_dev_evidence.py`로 집계를 확인한다. ForgeOps와 단순 에이전트의 성공은 11/25 대 13/25, 회귀는 6/75 대 3/75였다. 제출 전 중단 10건의 지시 충돌은 미확정이다. 공개 예제의 순서 진단과 중단 전 관측을 개선한 뒤 새로 등록한다. 본 실험 1,260건은 미실행으로 VG-018을 보류한다.

2026-12-17에 [2차 실험](../../artifacts/benchmark/quixbugs-dev-v2/README.md) `35a07dc`과 [3차 실험](../../artifacts/benchmark/quixbugs-dev-v3/README.md) `d5748f9`의 개발용 원장을 확인했다. 각 링크의 등록 커밋에서 `python -m tools.benchmark_trials run` 명령을 재현한다. 두 방식에 같은 반복 제한을 적용한 결과 행동 횟수 소진은 23건에서 0건으로 줄었다. ForgeOps의 성공은 12/25, 단순 에이전트는 9/25였다. 기존 검사 회귀가 16/75 대 3/75로 늘었다. 다음 검증에서는 공개 예제의 실패 근거와 첫 가설 재사용을 점검하고 중단된 후보를 계속 집계한다. 개발용 150회는 본 실험의 독립 표본에서 제외한다.

복구 기능은 [PR #39](https://github.com/hyunsuki5329/ForgeOps/pull/39)의 `4f209f4e8e5778046ac04d560147db6fc2910fe2`에서 검증했다. [Linux 실행 기록](https://github.com/hyunsuki5329/ForgeOps/actions/runs/48986774347)에서 `python -m tools.check`와 아래 3건이 통과했다. 실제 검사 실패와 취소, 고정된 로컬 응답으로 한 차례 수정한 뒤 독립 검사와 정리까지 확인했다. 모델의 개선 효과는 반복 실험에서 판정한다.

```sh
FORGEOPS_LINUX_PATCH_TESTS=1 python3 -m unittest discover -v -s tests/patch_verification -p 'test_linux_*.py'
```

평가와 통계의 실행 절차는 [독립 심사](../../tools/evaluation_contract/README.md)와 [사전 등록 및 분석](../../tools/benchmark/README.md)에 있다. `python -m pytest -q tests/evaluation_contract tests/benchmark`는 심사자 교체, 같은 구현 간 비교, 외부 고정값 누락, 미래 관측과 0 경계를 검사한다. VG-017과 VG-018의 E3 판정에는 실제 관측과 사전 등록 기록이 필요하다.

| 작업 | 제품 진입점과 재현 | 완료 증빙 |
| --- | --- | --- |
| 실패 분류 | 같은 결함과 서로 다른 결함을 실행해 `result.json`의 진단을 비교한다. | VG-016에서 환경·의존성·테스트·구현·정책을 구분한다. 근거가 부족하면 원인을 미확정으로 남긴다. 기준 트리·검사 기록·마지막 diff·이전 시도를 연결한다. |
| 제한된 재시도 | `recover`에서 초기 실패, 수정 후 통과, 같은 실패의 반복, 예산 0과 취소를 재현한다. | 바뀐 diff와 가설을 새 후보로 검증한다. 이미 시도한 트리·진전 없음·정책 차단·환경 실패에서 다음 검사를 중단한다. 각 시도의 원본 보존과 실제 검사 횟수를 확인한다. |
| 평가 계약 | 모델·평가 프롬프트·루브릭·입력을 고정하고 비교군을 숨겨 독립 판정한다. | VG-017에서 실행 및 정책 결과의 우선순위, 20% 이상 이중 판정과 일치도를 확인한다. |
| 반복 실험 | 동일한 모델·가시 입력·도구·격리 환경·예산에서 단순 에이전트와 전체 구성을 비교한다. | VG-018에서 표본수와 분할을 사전 고정한다. 구현별 사례마다 5회 이상 실행하고 실패와 미관측을 보존한다. 두 대응 신뢰구간과 안전성 기준으로 판정한다. |

## 6. Critical path

### 브리프 지정 관리상 critical sequence (DAG path 아님)

WBS-001 → WBS-002 → WBS-004 → WBS-005 → WBS-010 → WBS-012 → WBS-013 → WBS-014 → WBS-016 → WBS-017 → WBS-018 → WBS-019 → WBS-020 → WBS-021 → WBS-022 → WBS-026 → WBS-027 → WBS-028 → WBS-029 → WBS-030

위 문자열은 브리프가 지정한 관리상 sequence를 정확히 보존한 것이며 predecessor DAG path가 아니다. WBS-022→WBS-026은 WBS-026 행의 direct predecessor edge가 아니므로 새 의존성을 뜻하지 않는다. exact Predecessor 표에 따라 WBS-022와 WBS-026의 결과는 WBS-027에서 합류한다.

### DAG-valid critical path

WBS-001~WBS-032의 exact Predecessor를 directed edge로, 각 작업의 person-day를 node weight로 사용해 위상 순서에서 누적 weight가 가장 큰 경로를 계산한다. 동률이면 전체 WBS ID sequence를 ordinal 오름차순으로 비교해 첫 경로를 선택한다.

WBS-001 → WBS-002 → WBS-004 → WBS-007 → WBS-008 → WBS-009 → WBS-010 → WBS-012 → WBS-013 → WBS-014 → WBS-016 → WBS-017 → WBS-018 → WBS-019 → WBS-020 → WBS-021 → WBS-022 → WBS-027 → WBS-028 → WBS-029 → WBS-030 → WBS-031 → WBS-032

이 DAG-valid critical path의 총 weight는 **36.0 person-day**다. 모든 화살표의 source는 target 행의 direct Predecessor이며 cycle과 미래 주차를 향한 역방향 의존성이 없다. 이 경로 밖 작업도 phase-blocking VG 또는 보안 불변식을 담당하면 생략하거나 병렬 완료로 추정할 수 없다. 특히 WBS-005, WBS-011, WBS-024, WBS-025와 WBS-026은 critical path 밖에서도 각 합류점과 Phase gate의 필수 선행 조건이다.

### Phase 2~4 후속 상위 마일스톤

WBS-032 → WBS-033 → WBS-034 → WBS-035는 Phase 1 이후의 direct predecessor chain이다. WBS-033~WBS-035의 person-day는 N/A (상위 마일스톤)이므로 Phase 0~1 longest weighted path 계산에는 포함하지 않는다.

## 7. 주간 운영과 재계획 trigger

주간 운영은 다음 순서를 사용한다.

1. 주초에 선행 작업의 WBS Status, 전주 carry-over, 보안 gate와 이번 주 계획 부하를 확인한다.
2. WBS_IN_PROGRESS 전환 전 Deliverable, 적용 PRD/VG, required floor와 검증 가능성을 확인한다.
3. 주중에는 계획 4 person-day를 넘지 않고 1 person-day buffer를 검토, 실패 진단, 문서화와 bounded rework에 우선 사용한다.
4. 주말에는 Deliverable, DoD, VG 결과와 실제 fresh evidence 연결을 검토하고 WBS Status 또는 차단 이유를 갱신한다.

다음 중 하나라도 발생하면 이후 작업을 자동으로 당기지 않고 WBS를 재계획한다.

- 한 주의 계획 부하가 4 person-day를 초과한다.
- Phase gate가 목표 주차에 충족되지 않는다.
- zero-event security invariant 또는 phase-blocking 보안 통제가 실패한다.
- carry-over가 2주 연속 발생한다.

재계획 시 실패 evidence와 잔여 위험을 보존하고, 영향받은 선행 관계·주차·person-day·PRD/VG mapping을 함께 갱신한다. 실패한 gate 뒤의 미래 작업은 자동으로 앞당기지 않으며 buffer를 신규 scope의 암묵적 용량으로 사용하지 않는다.

## 8. 포트폴리오 checkpoint

| Week | 관련 WBS | Checkpoint | 수용 기준 |
| --- | --- | --- | --- |
| W1 | WBS-003 | Contract bridge review | Contract→TaskPacket mapping, non-grant 경계와 검토 결과를 제3자가 따라갈 수 있다. |
| W4 | WBS-012 | Phase 0 evidence review | schema, authority/approval, sandbox와 redaction fixture의 gate 결과 및 미충족 조건이 명시된다. |
| W6 | WBS-019 | Orchestration ownership review | Main/Part/Work 경계와 MainDecision의 state/evidence 소유권을 한 흐름으로 설명한다. |
| W9 | WBS-028 | Safety and evidence scorecard | 필수 evidence floor와 unauthorized execution, cleanup, external write zero 조건을 재현 가능한 결과로 제시한다. |
| W10 | WBS-029, WBS-030, WBS-031 | Local vertical slice package | 공개 fixture, redacted trace/diff, regression 결과, manifest hash와 잔여 위험이 VG-024 기준으로 완전하다. |

Checkpoint 산출물은 공개 가능성을 검증하는 내부 package다. 외부 게시, 업로드, push, PR 생성 또는 메시지 전송은 별도 명시적 권한 없이는 수행하지 않는다.

## 9. 관련 문서

- [ForgeOps 제품 요구사항 문서](../product/prd.md) — Phase 0~4 요구사항과 release-level Exit gate
- [ForgeOps 시스템 아키텍처](../architecture/system-architecture.md) — 구성요소, 상태 소유권, snapshot·sandbox·verification 경계
- [ForgeOps 위협 모델](../security/threat-model.md) — THR/CTL과 phase-blocking 보안 통제
- [ForgeOps 검증 및 평가 계획](../quality/verification-and-evaluation-plan.md) — VG-001~VG-024, evidence floor와 Phase Exit 판정
- [ForgeOps 제품 기초 문서 체계 설계](../superpowers/specs/2026-07-14-forgeops-product-documentation-design.md) — 문서 책임, 상태, 10주 배치와 용량 원칙
- [ForgeOps 전체 제품 핸드오프](../handoff/forgeops-full-handoff.md) — 제품 원칙, 구현 로드맵과 포트폴리오 성공 기준
- [ForgeOps 제품 기초 문서 실행 계획](../superpowers/plans/2026-07-14-forgeops-product-documentation.md) — WBS-001~WBS-035의 exact 일정, 의존성, 용량과 검증 절차
- [저장소 기본 지시와 ForgeOps profile](../../AGENTS.md) — 권한, protected resource와 evidence 운영 규칙

## W9 acceptance (2026-08-30)

WBS-026~WBS-028 are `WBS_DONE`. [GitHub Actions run 33287890009](https://github.com/hyunsuki5329/ForgeOps/actions/runs/33287890009) ran exactly two successful jobs on protected `main` source SHA `ff16f39d74861710c5500d81045c46512ee8d589` (repository ID `1297364998`, run attempt `1`). Its sole artifact, `forgeops-phase1-evidence-33287890009-1` (artifact ID `9725024878`, digest `sha256:6efc78a0cf5b8c95c32bfe17ed563c257a4b7cc99e9cfd528f6ac857a64d5a58`), was verified with Cosign v3.0.6 and imported through the fixed facts-only boundary. The imported results record WBS-026 security-negative 20/20 `PASSED`, WBS-027 required evidence 19/19 `PASSED` (five E3 and fourteen E2), WBS-028 `READY`, blockers 0, and all eight effect counters at 0. WBS-029~WBS-032, VG-024, Phase 1 Exit, deployment, and release remain incomplete.
