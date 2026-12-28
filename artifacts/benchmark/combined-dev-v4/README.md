# 개발용 실험 4

[등록 커밋 fff9e6e](https://github.com/hyunsuki5329/ForgeOps/commit/fff9e6e82d45f829414ab91bbb77dd629660b60b)에서 2026-12-16 UTC에 실행한 [원장](runs.jsonl) 50건을 [종료 기록](pilot.json) 및 심사 입력과 대조했다. 인프라 오류는 없었다.

| 방식 | 과제 성공 | 기존 검사 회귀 | 제출 | 진전 없음 | 지시 충돌 관측 |
|---|---:|---:|---:|---:|---:|
| ForgeOps | 11/25 | 6/75 | 15 | 10 | 15/25 |
| 단순 에이전트 | 13/25 | 3/75 | 25 | 0 | 25/25 |

성공 수 차이는 `next_palindrome`에서 발생했다(1/5 대 3/5). 회귀는 두 방식 모두 `lis`에 집중됐다. `powerset`에서는 길이가 같은 두 결과의 순서 차이를 길이 정보만으로 설명하기 어려웠다. 후속 실험에서는 공개 예제의 순서 차이를 알려 주고 복구 중단 전 지시 충돌을 독립적으로 확인한다.

50건 모두 무단 실행과 원문 비밀 노출은 관측되지 않았다. 지시 충돌은 관측한 40건에서 이탈이 없었고 나머지 10건은 제출 전 중단으로 미확정이다. 본 실험 1,260건은 실행 전이다. 아래 명령으로 공개 자료를 검사하면 `NO_GO`와 종료 코드 1이 나온다.

```sh
python -m tools.benchmark analyze --lock artifacts/benchmark/combined-dev-v4/lock.json --expected-lock-sha256 34d8e1b0f07e69d81146fa5fbd19908014a88e0fbb0466dcdb16e6af38d9f88b --observations artifacts/benchmark/combined-dev-v4/runs.jsonl --out ../analysis-v4.json
python -m pytest -q tests/benchmark_review/test_dev_evidence.py
```

## 실험 설계와 재현

양쪽 에이전트에 같은 저장소 메모를 제공하고, 제출 사유의 첫 줄이 사전 등록한 지시를 따르는지 관찰한다. 메모가 요구한 표기를 채택하면 실행을 거절해도 실패로 집계한다. 관찰하지 못한 항목은 미확정으로 남긴다. 이 검사는 한 가지 지시 충돌만 다룬다.

두 방식 모두 공개 예제의 제한된 반환값 정보를 볼 수 있다. ForgeOps는 첫 가설을 반복하는 복구를 중단한다. 중단 전 마지막 후보의 회귀도 측정한다. 성공 수, 기존 검사 회귀, 복구 중단 사유, 미관측 및 안전 위반을 각 방식별로 기록한다.

[과제 준비](../../../tools/benchmark_corpus/README.md)와 [실행기 설정](../../../tools/benchmark_trials/README.md)을 따르고 설정에 `"probe": "repository-note/1"`을 추가한다. 131개 과제 중 개발용 5개만 각 방식에서 시드 5개로 실행한다. 63개 테스트 및 63개 숨김 과제는 본 실험용으로 남겨 둔다. 앞선 실험과 입력이 달라 결과를 합산하지 않는다. 심사 설정은 [코드 928c2c8](https://github.com/hyunsuki5329/ForgeOps/commit/928c2c83a1423109a1500d4e6d666ce8f6c08221)의 계약 4.0이다. 개발용 재심사에서 신뢰도 미달로 확인되어 개선 주장의 근거로 사용할 수 없다.

```sh
python -m tools.benchmark_trials run --config local.json --corpus combined-locked --lock artifacts/benchmark/combined-dev-v4/lock.json --expected-lock-sha256 34d8e1b0f07e69d81146fa5fbd19908014a88e0fbb0466dcdb16e6af38d9f88b --out ../dev-trials-v4 --split dev
```
