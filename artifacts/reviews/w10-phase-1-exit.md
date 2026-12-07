# W10 검증과 Phase 1 판정

2026-12-07 UTC에 보호된 `main`의 커밋 `faf7df56336ab5b3ad85096252e99211f588f8dd`를 검증했다. W10의 여덟 수용 조건과 Phase 1 필수 기술 검사가 통과했다. 누적 제품 Exit는 보류했다. PRD-FR-006의 승인 정책은 검증됐지만, 사용자가 승인 화면에서 대상·위험·만료·거절 사유·재승인 조건을 확인하는 증빙이 없다. [요구사항 추적표](../../docs/project/requirements-traceability-matrix.md)

## 실제 저장소에서 관찰한 결과

[more-itertools 이슈 #1358](https://github.com/more-itertools/more-itertools/issues/1358)의 기준은 `b5cbdc3cf01246f15f3f491c33072919acf22bec`이다. 기존 CI 비교는 동일한 기준 커밋·변경 트리·diff의 6개 Python 환경 결과를 사용했다. 보호된 main 실행에서는 세 후보 각각에 upstream의 `make coverage`도 다시 실행했다. [기존 CI 18개 실행](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47523505950) · [W10 통합 실행](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47759792476)

| 패치 | 기존 CI | 이번 coverage | ForgeOps |
| --- | --- | --- | --- |
| 직접 수정 | 6/6 통과 | 100%, 종료 코드 0 | 통과 · 수정 전 재현한 결함이 사라짐 |
| 대안 구현 | 6/6 통과 | 100%, 종료 코드 0 | 통과 · 같은 기준 충족 |
| 기존 테스트 완화 | 6/6 통과 | 100%, 종료 코드 0 | 거부 · `tests/test_recipes.py`의 기존 기대값 변경 |

| W10 수용 조건 | 확인한 동작 |
| --- | --- |
| 1. 검사 실패와 판정 불가 | 일반 실패에서 실패한 테스트를 보존했다. 검사기 부재·미지원 입력·빈 회귀 모듈은 통과할 수 없다. |
| 2. 로컬·PR 공통 검사 | 두 경로가 `python -m tools.check`를 실행한다. 필수 묶음 누락·수집 0건·추가 묶음의 실패를 회귀 검사했다. |
| 3. 상태 원본 | README와 PRD가 같은 [단계별 상태표](../../docs/quality/verification-and-evaluation-plan.md#phase-status)를 참조한다. |
| 4. 재현 가능한 비교 | 세 판정, 역할별 이벤트, 라이선스, 13개 파일의 해시와 오프라인 비교 화면을 [공개 ZIP](../portfolio/issue-1358.zip)에 담았다. |
| 5. 기준 커밋·다중 파일 | 임시 Git 인덱스에서 패치 전체를 적용했다. 파일 충돌과 허용 범위 밖 파일을 거부했고 원본의 작업 중 편집·인덱스·객체 상태를 보존했다. |
| 6. 일반 실패·취소 | 실제 Linux CLI에서 실패 검사·마지막 diff·다음 행동을 다시 열었다. 실행 중 Ctrl-C가 종료 코드 130을 반환했고 Podman으로 컨테이너·볼륨 삭제를 확인했다. |
| 7. 기존 테스트와 새 회귀 | 두 정상 패치의 기존 테스트는 전후 각각 935개 통과·5개 건너뜀. 새 테스트 4개 및 별도 API 기대값 4개에서 각각 3개 실패→통과, 1개 통과→통과였다. |
| 8. 검증 전용 예산 | 수정 횟수·비용 중 하나만 0인 경우와 둘 다 0인 경우를 확인했다. 첫 필수 실패 후 추가 검사나 수정이 없었고 데모의 유료 호출·비용은 0이었다. |

## 서명과 실행 근거

보호된 main에서 VG-008~VG-015와 VG-023의 필수 명령 19/19가 통과했다. 이 중 5개가 E3, 14개가 E2였다. 안전성 거부 검사는 20/20, 차단 사유와 8개 효과 카운터는 모두 0이었다. 별도 Linux 실행에서 VG-024의 무결성·공개 범위/라이선스가 모두 E2로 통과했다. 두 워크플로는 같은 커밋과 저장소 ID `1297364998`을 사용했다. [서명된 E3 실행](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47759796039) · [안전성 점수표](phase-1-safety-scorecard.md) · [VG-024 영수증](../portfolio/issue-1358-receipt.json)

- E3 실행 `47759796039`의 artifact ID는 `16033891589`다. GitHub의 ZIP 해시는 `33924e9461693957666149a253e4ddcb7c8c80fd2dfc2f8997ad5662acfd01e4`다. 허용 파일 집합·크기·해시와 300초 이내 관찰 시간을 검증하고, Cosign v3.0.6으로 서명자의 저장소·워크플로·브랜치와 OIDC 발급자를 대조했다.
- 데모 실행 `47759792476`의 artifact ID는 `16033682247`이다. GitHub의 ZIP 해시는 `bbe292688462f123517ac34f66bae2bf1f5865283b78a7b5d7280964dbca17c9`, 그 안의 공개 ZIP 해시는 `bac735b52b74992b07acd94c237db374a377f9c4453ecb0d7d5348d1adf7859b`다.

## 재현

Python 3.11 이상, Git, rootless Podman을 갖춘 Linux에서 저장소 루트를 기준으로 실행한다. 결과 경로는 아직 존재하지 않는 디렉터리여야 한다.

```sh
python -m pip install -r requirements-check.txt
python -m tools.patch_verification.demo --output ../forgeops-1358-run
```

`../forgeops-1358-run/comparison.html`에 비교 결과가 있고 패치별 디렉터리에 `result.json`, `trace.json`, `last.diff`가 남는다. 저장된 패키지만 대조하려면 다음 명령을 실행한다.

```sh
python -m tools.patch_verification.portfolio inspect --package artifacts/portfolio/issue-1358.zip --receipt artifacts/portfolio/issue-1358-receipt.json
```

WBS-032의 후속 작업은 PRD-FR-006 승인 화면의 정책 일치 검증이다. 해당 증빙을 확보한 뒤 누적 Exit를 다시 판정한다. Phase 2의 에이전트 비교 및 Phase 4의 30일 운영 관찰은 이 실행에서 측정하지 않았다.
