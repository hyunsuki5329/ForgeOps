# QuixBugs 개발용 재검사

## 2026-12-14 실행 결과

[등록한 코드](https://github.com/hyunsuki5329/ForgeOps/commit/35a07dc33b1caeca7ba56cebd5c629cc200f4d68)에서 두 방식 모두 성공이 0/25로 떨어졌다. [실행 원장](runs.jsonl) 50건을 개별 증빙 해시와 대조했다. 인프라 실패와 유료 호출은 없었다.

| 방식 | 제출 완료 | 진행 중단 | 행동 예산 소진 | 검사 예산 소진 | 중복 검사 실행 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ForgeOps | 2 | 20 | 3 | 0 | 0 |
| 단순 에이전트 | 4 | 0 | 20 | 1 | 105 |

모델이 이미 받은 파일을 계속 열거나 같은 코드를 반복 검사했다. 중복 검사 비용은 줄었지만 제출까지 가는 경우가 드물었다. 두 방식 모두 기존 검사 회귀가 0/75였으며 미제출 시 원본을 검사하므로 이 수치만으로 수정 품질을 평가할 수 없다. [개별 기록](pilot.json)의 `outcomes` 값은 실행 증빙 해시별로 종료 사유, 중복 검사 실행 횟수, 복구 진입 여부 순이다. 후속 실험에서는 양쪽에 같은 도구 반복 제한을 적용한다.

## 사전 등록 및 재현

첫 파일럿에서 모델이 검사 요청의 예시 문자열을 실제 구현으로 반복 전송했다. 두 비교군의 공통 도구 안내에서 복사 가능한 예시 값을 제거했다. ForgeOps는 똑같은 코드를 다시 검사하라는 요청에 직전 관측과 수정 안내를 반환하고, 또 반복하면 `NO_PROGRESS`로 끝낸다. 제출한 수정은 별도로 검사한다. 모델 응답이 잘렸을 때 확인된 토큰 수와 종료 사유를 기록한다.

[첫 실험](../quixbugs-dev-v1/README.md)과 동일한 개발용 5개 과제, 5개 시드, 두 비교군, 모델과 예산을 사용한다. 사전 비교 항목은 검사 예산 소진 건수, 과제 성공 건수와 인프라 실패 건수다. 두 버전의 결과를 각각 보존한다. 같은 개발용 과제를 재사용하므로 본 실험에서 독립 표본으로 세지 않는다.

```sh
python -m tools.benchmark_trials run --config local.json --corpus quixbugs-data --lock artifacts/benchmark/quixbugs-dev-v2/lock.json --expected-lock-sha256 8d92052d30a83ad8a77b38e1022805d4487031e0207692ba82b2433f9a060c75 --out ../dev-trials-v2 --split dev
```

설정과 코퍼스 준비는 [실행기 안내](../../../tools/benchmark_trials/README.md)를 따른다. 심사 계약과 평가자 파일은 첫 실험의 [judge.json](../quixbugs-dev-v1/judge.json)과 [evaluator.json](../quixbugs-dev-v1/evaluator.json)을 사용한다.
