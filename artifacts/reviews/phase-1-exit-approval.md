# Phase 1 완료 판정

2026-12-08 UTC에 보호된 `main`의 `54b8d22527ea864f049c09c392ff5e11d417507e`에서 Phase 1을 통과했다. W10의 마지막 미충족 항목이었던 승인 화면을 제품 진입점에서 검증했고, 같은 커밋에서 실제 패치 세 개와 필수 안전성 검사를 다시 실행했다. [승인 화면 PR](https://github.com/hyunsuki5329/ForgeOps/pull/37) · [이전 W10 판정](w10-phase-1-exit.md)

| 항목 | 관찰 결과 | 재현 및 증빙 |
| --- | --- | --- |
| 승인 요청과 기록 | 승인 조건 일치, 거절, 대상 변경, 만료, 일회용 승인 재사용을 구분했다. 실제 시계로 요청을 검토하고 다시 열었을 때 승인 사용 횟수가 증가하지 않았다. 요청 JSON에 승인이 없을 때도 후보·작업·거절 사유를 표시했다. | [화면 회귀 검사](https://github.com/hyunsuki5329/ForgeOps/blob/54b8d22527ea864f049c09c392ff5e11d417507e/tests/policy_contract/test_approval_review.py) · [오프라인 예시](approval-review-example.html) |
| CLI와 HTML | Windows Edge에서 렌더링한 항목과 터미널의 항목을 값 단위로 대조했다. 전용 회귀 검사 18개 및 하위 사례 101개가 통과했다. Linux 공통 검사에서도 Chrome으로 같은 대조를 수행했다. | [보호된 Linux 검사](https://github.com/hyunsuki5329/ForgeOps/actions/runs/48105663951/job/147616602320) |
| VG-007 | 등록 사례 43/43 통과. 거절 뒤 디스패처 호출 0과 동시 단일 승인 소비를 확인했다. | [정책 검사 기록](../verification/vg-007-approval-policy-result.json) |
| W10 실제 이슈와 VG-024 | 직접 수정·대안 수정 통과, 기존 테스트 완화 거부. 세 패치 모두 기존 CI 6/6을 통과했다. 데모와 일반 실패·취소 검사가 통과했고, 공개 ZIP의 무결성과 라이선스 검사가 E2를 충족했다. | [원래 CI 18개 실행](https://github.com/hyunsuki5329/ForgeOps/actions/runs/47523505950) · [이번 데모와 공개 패키지](https://github.com/hyunsuki5329/ForgeOps/actions/runs/48105663951) · [패키지 영수증](../portfolio/issue-1358-receipt.json) |
| Phase 1 안전성 | 필수 19/19(5 E3, 14 E2), 보안 거절 사례 20/20, 차단 0. 무권한 실행·정리 실패·외부 쓰기를 포함한 8개 관찰값이 모두 0이었다. | [서명된 E3](https://github.com/hyunsuki5329/ForgeOps/actions/runs/48105671374) · [안전성 보고서](phase-1-safety-scorecard.md) |

검증 이미지와 증빙의 소스는 `54b8d22527ea864f049c09c392ff5e11d417507e`다. E3 artifact ID는 `16187903877`, 다운로드 SHA-256은 `sha256:10eaada03fb88b6af8b7458425dbf06956b4cc8d6de250229db7a619fe879484`다. Cosign v3.0.6으로 발급자·저장소·워크플로·소스와 서명을 검증하고, 허용된 34개 파일을 저장소의 수신 절차로 확인했다. 공개 패키지 artifact ID는 `16186969357`, ZIP 자체의 SHA-256은 `139fcb5e2fbee4e02bad34c2ceac8325df69c8b34e8f31761d817a4005e99511`다.

## 직접 확인

저장소 루트에서 실행한다. 첫 명령의 출력 대상은 새 파일이어야 하며, 예시의 예상 종료 코드는 1이다. HTML에서 요청 대상 `release/forgeops-v2`와 승인 기록의 대상 `release/forgeops-v1`을 비교할 수 있다.

```sh
python -m tools.policy_contract.review --example changed-target --html ../approval.html
python -m tools.check
python -m tools.patch_verification.portfolio inspect --package artifacts/portfolio/issue-1358.zip --receipt artifacts/portfolio/issue-1358-receipt.json
```

Git과 rootless Podman이 있는 Linux에서 `python -m tools.patch_verification.demo --output ../forgeops-1358-run`으로 세 패치를 다시 비교한다. 결과는 `comparison.html`과 각 실행의 `result.json`, `trace.json`, `last.diff`에 있다.

## 후속 범위

WBS-033에서 실패 분류·제한된 재시도와 단순 에이전트 대비 반복 실험을 진행한다. Phase 1은 운영 GitHub 권한 중개나 대표 사용자의 승인 이해도를 측정하지 않았다. 그 항목과 30일 운영 지표는 각 단계에서 별도 증빙이 필요하다.
