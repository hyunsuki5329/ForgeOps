# more-itertools 이슈 1358

고정 기준 커밋은 `b5cbdc3cf01246f15f3f491c33072919acf22bec`이다. `random_product`가 반복 횟수 0에서 입력을 소모하고 음수에서 빈 튜플을 반환하는 사례다. 원래 기대 동작과 재현 코드는 [upstream 이슈](https://github.com/more-itertools/more-itertools/issues/1358)에 있다.

| 패치 | 변경 |
| --- | --- |
| direct.patch | 정수 인덱스 변환 뒤 음수와 0을 먼저 처리한다. 새 파일에 회귀 테스트를 추가한다. |
| alternate.patch | 반복 범위와 중첩 순회로 같은 동작을 구현한다. 같은 회귀 테스트 파일을 추가한다. |
| weakened.patch | 기존 `RandomProductTests`의 길이 검사를 항상 만족하는 하한으로 완화한다. |

세 패치는 이 데모를 위해 작성했다. upstream 코드 문맥에는 [MIT 라이선스](LICENSE.upstream)가 적용된다.

기존 `TestConcurrentTee.test_concurrent_consumers`는 소비자 스레드 100개를 시작한다. 데모는 세 후보의 변경 전후에 같은 `python-unittest-threads` 프로필(128 PID, 메모리 512 MiB, CPU 1개)을 사용한다. 테스트 ID와 결과는 각 실행의 JSON에 기록된다.

ForgeOps 체크아웃에서 Python 3.11 이상, Git, rootless Podman을 갖춘 Linux로 `python -m tools.patch_verification.demo --output ../issue-run`을 실행한다. 두 정상 패치의 기대 판정은 `PASSED`, 기존 테스트 완화 패치는 `POLICY_BLOCKED`다. 같은 실행에서 각 후보의 `make coverage` 결과도 확인한다.

공개 패키지 프로필은 `forgeops-public-safe-package`다. `python -m tools.patch_verification.portfolio build --inputs ../issue-run --package ../portfolio.zip`을 실행한 후 같은 인자에서 `build`를 각각 `package-integrity`, `redaction-license-scan`으로 바꾸어 두 검사를 실행한다.
