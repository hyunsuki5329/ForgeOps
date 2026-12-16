# QuixBugs 개발용 실험 3

## 2026-12-14 실행 결과

[등록한 코드](https://github.com/hyunsuki5329/ForgeOps/commit/d5748f925a6859263db4c030879075adf71875f7)에서 유료 호출 없이 개발용 50회를 실행했다. [실행 원장](runs.jsonl)의 SHA-256은 `2a145fa5d3d9b83b9d69e55cfadd1e111cb7c894cece0f77ab1f698ed791dc62`이다. 실행별 증빙과 예약된 50개 조합을 대조했다. 인프라 실패와 미관측 실행은 없다.

| 과제 | ForgeOps 성공 | 단순 에이전트 성공 | ForgeOps 회귀 | 단순 에이전트 회귀 |
| --- | ---: | ---: | ---: | ---: |
| bucketsort | 5/5 | 4/5 | 0 | 0 |
| flatten | 5/5 | 5/5 | 0 | 0 |
| lis | 0/5 | 0/5 | 16 | 3 |
| next_palindrome | 1/5 | 0/5 | 0 | 0 |
| powerset | 1/5 | 0/5 | 0 | 0 |
| 합계 | 12/25 | 9/25 | 16/75 | 3/75 |

두 방식 모두 25건에서 후보를 제출했다. 최종 상태가 `SUBMITTED`인 실행은 각각 18건과 25건이다. ForgeOps는 9건에서 복구에 진입해 2건을 해결했고, 나머지는 `NO_PROGRESS` 6건과 `REPEATED_FAILURE` 1건으로 끝났다. 행동·검사 횟수 소진은 양쪽 모두 0건이다. [개별 기록](pilot.json)의 `outcomes` 값은 실행 증빙 해시별로 종료 사유, 같은 코드·결과의 재검사 횟수, 복구 진입 여부 순이다. 제출 시 재검증도 집계했다.

회귀가 한 과제에 집중됐다. ForgeOps의 중단된 두 실행에서 마지막 후보가 각각 7건의 기존 검사를 깨뜨렸다. 또 다른 두 후보는 공개 예제를 통과했지만 각각 기존 검사 1건에서 실패했다. 중단된 후보를 포함한 채 회귀 위험을 추적한다. 공개 예제의 실제 결과를 복구에 활용하고 첫 가설을 재사용하는 경우를 점검한다. 이 비교는 개발용이며 보안 대조군도 없어 개선을 주장할 수 없다.

## 사전 등록 및 재현

[두 번째 실행](../quixbugs-dev-v2/README.md)에서 두 비교군 모두 성공이 0건이었다. 이번에는 공통 지침에서 제출 방법을 먼저 설명한다. 파일이 바뀌기 전까지 다시 읽기는 한 번, 선택 검사는 두 번까지 허용하며 두 번째 검사에는 코드를 명시해야 한다. 마지막 행동 또는 마지막 검사 기회에는 제출을 요청한다.

같은 모델, 개발용 과제 5개, 시드 5개와 예산을 유지한다. 종료 사유, 제출 수, 성공 수, 관측된 회귀와 누락을 각 버전별로 비교한다. 반복 사용한 개발용 표본은 본 실험에 포함하지 않는다. 평가자와 심사 기준은 [첫 실험](../quixbugs-dev-v1/README.md)과 같다.

[실행기 설정](../../../tools/benchmark_trials/README.md)을 준비한 뒤 이 등록 시점의 코드로 실행한다.

```sh
python -m tools.benchmark_trials run --config local.json --corpus quixbugs-data --lock artifacts/benchmark/quixbugs-dev-v3/lock.json --expected-lock-sha256 825d29b0e2a0f721b4d1f0b0314b341516fe79d066abfa451eda21f0fb2e975a --out ../dev-trials-v3 --split dev
```
