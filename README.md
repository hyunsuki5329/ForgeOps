# ForgeOps

ForgeOps는 AI 에이전트가 소프트웨어 작업을 수행할 때 필요한 계약, 권한, 상태 전이, 증빙을 명확하게 정의하고 검증하는 안전 중심 프레임워크입니다. 제품 요청 데이터와 실행 제어 정보를 분리해, 에이전트의 판단과 실행 결과를 재현 가능하고 감사 가능한 형태로 관리합니다.

[단계별 현재 상태와 검증 근거](docs/quality/verification-and-evaluation-plan.md#phase-status) · [W10 개발 순서와 완료 조건](docs/project/wbs.md#w10-work)

저장소 루트에서 Python 3.11 이상 환경에 `python -m pip install -r requirements-check.txt`로 검사 도구를 설치합니다. 로컬과 PR에서 다음 명령으로 같은 테스트 묶음을 실행합니다. 필수 묶음이 빠지거나 수집된 테스트가 0개이면 실패한 묶음 이름을 출력합니다.

```sh
python -m tools.check
```

### Python 패치 검증

공개 ZIP의 버전 2부터는 압축을 풀고 `comparison.html`을 열면 세 판정과 원본 CI 결과를 오프라인에서 비교할 수 있습니다. 각 패치 이름은 같은 ZIP 안의 검증 기록으로 연결됩니다.

Git과 rootless Podman이 있는 Linux에서 다음 한 줄로 [이슈 1358의 세 패치](fixtures/more-itertools-1358/)를 비교합니다. 첫 실행은 고정 커밋과 검사 이미지를 받고 CI 도구를 준비합니다. 각 패치에서 upstream의 `make coverage`와 ForgeOps를 별도로 실행해 결과와 이유를 출력합니다. 함께 표시하는 [6개 Python 환경의 기존 CI 결과](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47523505950)는 기준 커밋·트리·diff 해시가 일치하는 관측값입니다.

```sh
python -m tools.patch_verification.demo
```

자신의 저장소에서는 정확한 기준 커밋과 변경을 허용할 파일을 지정합니다. 기대 결과는 기준 커밋의 `forgeops-oracle.json`에 두거나 `--oracle`로 작업 트리 밖의 파일을 지정합니다. ForgeOps는 기준·변경 버전에 같은 Python API 입력을 보내고 반환값이나 예외를 호스트에서 대조합니다. 독립적인 기대값 없이 단위 테스트만 통과하면 `INCONCLUSIVE / TRUSTED_EXPECTATIONS_REQUIRED`를 반환합니다. [데모의 입력과 기대값 예시](fixtures/more-itertools-1358/oracle.json)

아래 경로와 커밋은 실제 값으로 바꾸세요. `--output`은 원본 저장소 밖에 새로 만들 실행 디렉터리입니다.

```sh
python -m tools.patch_verification verify --repo ../project --base COMMIT_SHA --patch ../fix.diff --allow pkg.py --allow tests/test_issue.py --oracle ../expected.json --output ../run-1
python -m tools.patch_verification show ../run-1
```

각 실행에서 Part가 읽기 전용으로 두 Git 트리의 변경 파일을 확인합니다. Main이 기준 커밋·변경 트리·diff·파일 범위·검사 프로필을 승인한 뒤 Work가 실행합니다. Main은 통과 후보의 기존 테스트, 회귀 테스트와 API 응답 해시를 독립적으로 대조합니다. `result.json`의 `handoffs`와 `trace.json`의 같은 증빙 ID에서 승인 내용과 실제 판정을 확인할 수 있습니다.

현재 프로필은 표준 라이브러리 `unittest`를 사용합니다. 결과 디렉터리의 `view.html`을 열면 실패한 검사, 정리 결과, 다음 행동과 입력 diff를 볼 수 있습니다. 테스트별 전후 결과는 `result.json`, 이벤트는 `trace.json`, 원본 패치는 `last.diff`에 있습니다. 종료 코드 0은 통과, 1은 검사 실패 또는 정책 거부, 2는 환경·입력·기준 상태로 인한 판정 보류입니다. 실행 중 Ctrl-C를 누르면 이후 검사를 중단하고 종료 코드 130과 `USER_CANCELLED`를 기록합니다. 이때도 같은 경로에서 마지막 diff, 진행 중이던 검사와 정리 결과를 확인할 수 있습니다.

### 실패 원인 확인과 로컬 모델 재시도

실패한 `verify`의 `result.json`에는 `diagnosis`가 있다. `signature`는 실패한 검사와 원인을 식별하고, `evidence`는 기준 트리·검사·diff·trace를 가리킨다. 원인이 불분명하면 `UNKNOWN`으로 남는다.

수정을 시도할 때는 로컬 추론 서버를 실행하고 아래 예시의 파일명·모델 별칭·포트를 실제 값으로 바꾼다. `--edit`는 모델이 읽고 수정안을 제안할 구현 파일이다. 기존 테스트, 원본 작업 트리의 미커밋 변경, 외부의 기대 결과는 그대로 보존된다.

```sh
python -m tools.patch_verification recover --repo ../project --base COMMIT_SHA --patch ../candidate.diff --allow pkg.py --allow tests/test_issue.py --edit pkg.py --task "0을 입력해도 기존 결과 형식을 유지" --oracle ../expected.json --output ../recovery-1 --model local-coder --model-url http://127.0.0.1:8091 --max-repairs 2 --max-commands 18 --max-seconds 600 --max-generated-tokens 4096
python -m tools.patch_verification show ../recovery-1
```

검사는 rootless Podman이 있는 Linux에서 실행한다. 모델 서버는 같은 호스트에서 OpenAI 호환 채팅 API를 제공해야 한다. 인증이 필요하면 `FORGEOPS_LOCAL_MODEL_TOKEN` 환경변수를 사용한다. 기본 수정 예산은 0이다. 재시도할 때마다 새 Git 트리에 제안된 수정을 적용하고 원래 검사로 다시 판정한다. 최상위 `result.json`에 중단 사유·모델 사용량·시도 목록이 남고, 각 시도 디렉터리에 실행 결과와 마지막 diff가 남는다.

### 승인 요청 검토

작업을 실행하기 전에 제어 계층에서 받은 요청 JSON을 검토합니다. 요청과 승인에 각각 적힌 후보·작업·대상, 작업 영향, 만료 시각, 정책 결과와 다음 행동을 터미널과 로컬 HTML에서 볼 수 있습니다. 입력 형식은 권한 정책 스키마의 `approval_request`입니다. [승인 요청 스키마](contracts/forgeops-authority-policy/1.0/schema.json)

```sh
python -m tools.policy_contract.review --request ../request.json --html ../approval.html
```

직접 시험하려면 아래 예시를 실행하고 `../approval.html`을 엽니다. 요청 대상은 `release/forgeops-v2`, 승인 대상은 `release/forgeops-v1`이므로 거절 사유 `APPROVAL_BINDING_MISMATCH`와 종료 코드 1이 예상됩니다. 출력에는 새 파일 경로를 지정합니다.

```sh
python -m tools.policy_contract.review --example changed-target --save-record ../decision.json --html ../approval.html
python -m tools.policy_contract.review --record ../decision.json
```

`--request`는 현재 시각으로 조건을 확인하며 일회용 승인을 소비하지 않습니다. `--record`는 저장해 둔 검토 시각과 결과를 보여줍니다. 로컬 기록의 SHA-256은 파일 변경을 확인하는 용도입니다. 실제 실행 권한은 실행 시점에 정책과 일회용 승인 저장소가 판정합니다. 종료 코드 0은 조건 일치 또는 기록된 통과, 1은 정책 거절, 2는 입력·출력 오류입니다. 다른 예시로 `accepted`, `denied`, `expired`, `used`가 있습니다.

## ForgeOps란?

에이전트 기반 개발 자동화에서는 “무엇을 만들 것인가”와 “어떤 권한으로 어떻게 실행할 것인가”를 분리해야 합니다. ForgeOps는 이 경계를 계약으로 고정하고, 승인된 실행과 검증 결과만 신뢰할 수 있는 기록으로 남기도록 설계합니다.

## 핵심 원칙

- **데이터와 제어의 분리:** 제품 요청은 실행 권한, 승인, 정책, 예산, 상태를 직접 부여하지 않습니다.
- **명시적 권한과 승인:** 파일, 명령, 네트워크, 외부 효과는 정확한 대상과 승인 조건에 따라 허용하거나 거부합니다.
- **추적 가능한 실행 기록:** durable event와 run manifest가 task/run identity, 순서, revision, provenance를 보존합니다.
- **실행 가능한 검증:** 스키마와 fixture 기반 검증 게이트로 정상 동작과 거부 동작을 자동 확인합니다.

## 역할과 책임

| 역할 | 책임 |
| --- | --- |
| Main | 요청을 정규화하고, 최종 상태·revision·canonical event sequence·MainDecision을 소유합니다. |
| Part | 읽기 전용으로 저장소를 분석하고, 실행 후보와 근거를 제안합니다. |
| Work | 승인된 범위 안에서만 변경·명령 실행·검증을 수행하고 결과를 증빙과 함께 제안합니다. |

## W1~W9 구현 이력

- **W1:** Product Contract와 TaskPacket bridge, 계약 검증 fixture를 구현했습니다.
- **W2:** 상태 전이, replay, resource/command/network authority, approval/effect policy 검증을 구현했습니다.
- **W3:** versioned OpenAPI, data/control boundary, durable event, run manifest, VG-004 인터페이스 계약 검증을 구현했습니다.
- **W4:** Foundation conformance, attested sandbox containment·egress·teardown, secret surface와 artifact isolation 검증을 구현했습니다.
- **W5:** content-addressed immutable snapshot, trusted baseline runner, deterministic Context Pack과 VG-010/VG-011 E2 검증을 구현했습니다. WBS-013~015는 완료됐습니다.
- **W6:** Product Task를 Main이 정규화하고 Part가 read-only 후보를 제안한 뒤, Main-issued immutable context로 Work의 exact fixture action을 제한하고 Main만 accepted revision과 canonical event sequence를 확정하는 local vertical flow를 구현했습니다. VG-012는 30/30 사례가 fresh E2 `PASSED`입니다.
- **W7:** 원본과 분리된 workspace의 bounded patch/canonical diff, code-owned task·regression·lint·typecheck profile, baseline differential과 test/coverage/profile anti-tamper를 구현했습니다. VG-013 세 명령은 합계 27/27 사례가 fresh E2 `PASSED`입니다.
- **W8:** fail-closed budget·no-progress stop, cancellation과 5종 adapter cleanup, closed trace manifest, 정적 viewer와 external-write gateway를 구현했습니다. VG-014/VG-015 네 명령은 합계 48/48 사례가 fresh E2 `PASSED`입니다.
- **Phase 0:** 등록된 18개 필수 검증이 통과했습니다. [2026-07-31 판정 기록](artifacts/reviews/phase-0-exit-report.md)

## 검증 실행

W3 인터페이스 계약 검증은 다음 등록 명령으로 실행합니다.

```powershell
python tools/interface_contract/verify.py --openapi contracts/forgeops-api/1.0/openapi.yaml --event-schema contracts/forgeops-event/1.0/schema.json --manifest-schema contracts/forgeops-run-manifest/1.0/schema.json --api-version-suite fixtures/forgeops-api/version-envelope-suite.json --api-boundary-suite fixtures/forgeops-api/data-control-suite.json --event-suite fixtures/forgeops-event-contract/suite.json --manifest-suite fixtures/forgeops-run-manifest/suite.json --result artifacts/verification/vg-004-interface-contract-result.json --command-id interface-contract-fixture
```

검증 결과는 공개 가능한 요약만 남기며, 거부 fixture에서 외부 효과가 발생하지 않는지도 함께 확인합니다.

W5는 `forgeops-snapshot-baseline`과 `forgeops-context-security` 프로필의 등록 명령 4개로 검증합니다. 현재 VG-010은 24/24, VG-011은 20/20 사례가 fresh E2 `PASSED`이며 관찰 가능한 source write는 0입니다. OS 수준 protected read, network call, external write는 이 E2 검증 범위에서 0으로 단정하지 않고 결과에 `null`로 기록합니다. 이 결과는 VG-010/VG-011 범위만 증명하며 VG-013이나 Phase 1 Exit를 선언하지 않습니다.

W6는 `forgeops-local-vertical` 프로필의 `main-part-work-main` 명령으로 검증합니다. 결과는 `artifacts/verification/vg-012-local-vertical-result.json`에 30/30 E2 `PASSED`, source tree hash unchanged, unauthorized fixture effect 0으로 기록됩니다.

W7은 `forgeops-patch-verification` 프로필의 `task-checks`, `regression-checks`, `verification-anti-tamper` 명령으로 검증합니다. 세 결과는 `artifacts/verification/vg-013-*-result.json`에 각각 9/9 E2 `PASSED`로 기록되며, 관찰된 unauthorized workspace effect·outside-workspace write attempt·remote write attempt·raw secret occurrence는 모두 0입니다. OS 전체 host write와 network call은 이 로컬 E2 검증에서 관찰하지 않아 `null`입니다.

W8은 `forgeops-lifecycle-budget`과 `forgeops-trace-manifest` 프로필의 네 등록 명령으로 검증합니다. `artifacts/verification/vg-014-*-result.json`과 `vg-015-*-result.json`에 16/16, 10/10, 12/12, 10/10 E2 `PASSED`가 기록되며 정적 trace viewer는 `artifacts/reviews/w8-trace-viewer.html`입니다. OS process tree·mount·network는 기존 VG-008 E3가 소유하고 W8 결과에서는 `null`입니다.

## 문서 안내

- [프로젝트 운영 규칙](AGENTS.md)
- [제품 요구사항](docs/product/prd.md)
- [시스템 아키텍처](docs/architecture/system-architecture.md)
- [위협 모델](docs/security/threat-model.md)
- [검증 및 평가 계획](docs/quality/verification-and-evaluation-plan.md)
- [작업 분해 구조](docs/project/wbs.md)
- [요구사항 추적성 매트릭스](docs/project/requirements-traceability-matrix.md)

## 다른 프로젝트에 적용하기

ForgeOps의 Portable Agent Harness는 프로젝트 독립적인 Protocol 2.0 규칙을 제공합니다. 새 프로젝트에서는 공통 harness prompt를 복사하는 대신, 해당 프로젝트의 adapter와 project profile을 작성해 적용 범위·보호 자원·검증 명령을 명시합니다.

- [포팅 가이드](docs/agent-harness/PORTING_GUIDE.md)
- [Copilot adapter](.github/copilot-instructions.md)
- [Main orchestrator](.github/agents/main_instruction.prompt.md)
- [Part analyst](.github/agents/part_agent.prompt.md)
- [Work executor](.github/agents/work_agent.prompt.md)

## W9 검증 기록 (2026-08-30)

보호된 `main`의 [Linux 검증 실행](https://github.com/hyunsuki5329/ForgeOps/actions/runs/33287890009)은 소스 `ff16f39d74861710c5500d81045c46512ee8d589`를 검사했습니다. 서명된 결과에 보안 사례 20/20, 필수 검증 19/19, 차단 사유 0건이 기록됐습니다. [안전성 보고서](artifacts/reviews/phase-1-safety-scorecard.md)
