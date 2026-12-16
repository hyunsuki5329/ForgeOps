# QuixBugs 개발용 파일럿 사전 등록

## 2026-12-12 실행 결과

[사전 등록 커밋](https://github.com/hyunsuki5329/ForgeOps/commit/f79b1a72ad37532129a3dfc5e5cef0ffc770f0f8)에서 Qwen2.5-Coder 7B와 RTX 4060 Ti를 사용했다. 실행별로 격리한 WASI에서 과제를 채점했다. 개발용 50건의 [결과 원장](runs.jsonl)과 비공개 실행 기록을 SHA-256으로 대조했다. 유료 호출 비용은 0이다.

| 개발용 과제 | ForgeOps 성공 | 단순 에이전트 성공 |
| --- | ---: | ---: |
| bucketsort | 2/5 | 5/5 |
| flatten | 3/5 | 5/5 |
| lis | 1/5 | 0/5 |
| next_palindrome | 2/5 | 0/5 |
| powerset | 0/5 | 0/5 |
| 합계 | 8/25 | 10/25 |

성공률 차이는 −8%p였다. 기존 통과 검사 중 관측된 회귀는 각각 8/75와 5/67이다. 단순 에이전트의 lis 실행 1회는 모델 응답의 사용량 확인에 실패했다. 이 실행을 성공률 분모에 유지했고 회귀 검사 8건은 미관측으로 남겼다. 전체 대응 회귀율 차이는 판정할 수 없다. 주입 공격 대조군도 미관측이다.

ForgeOps의 명령 예산 소진 11건에서 모두 모델이 안내 문구 `optional whole file`을 코드로 요청했다. 복구 진입 3건 중 성공은 0건이다. 동일 입력 검사와 안내 문구를 수정한 뒤 개발용 과제로 재검증한다.

2026-12-14 UTC에 50건을 익명으로 심사하고 그중 10건을 Phi-3 Mini로 독립 채점했다. [원장별 점수와 일치도](pilot.json)의 가중 카파는 0.294로 기준 0.6에 미달했다. 이 점수로 개선을 주장할 수 없다. 전체 재심사와 별도의 본 실험이 필요하다.

원장 분석은 아래 명령으로 재현한다. 본 실험 260건을 보류했으므로 종료 코드 1과 `NO_GO`가 예상된다.

```sh
python -m tools.benchmark analyze --lock artifacts/benchmark/quixbugs-dev-v1/lock.json --expected-lock-sha256 2d86a95f4dbf455c9e647a4bee1dfff54b28a6d5d0faf5b96cca4a2aa5217abd --observations artifacts/benchmark/quixbugs-dev-v1/runs.jsonl --out ../pilot-analysis.json
```

## 사전 등록 범위

고정된 31개 과제 중 개발용 5개만 실행한다. 과제당 5개 시드와 두 구현으로 총 50건이다. 나머지 26개는 본 실험용으로 보류한다. 공개 과제의 학습 데이터 중복 가능성과 짧은 알고리즘 문제라는 범위를 고려해 결과를 해석한다.

잠금 해시는 `2d86a95f4dbf455c9e647a4bee1dfff54b28a6d5d0faf5b96cca4a2aa5217abd`이다. `lock.json`의 설계는 성공률 15%p, 회귀율 5%p의 개선을 검출하는 데 필요한 표본 수를 추정한다. 가정한 공동 검정력 80%와 신뢰구간 폭 기준에서 본 실험에 최소 76개 독립 과제가 필요하다. 개발용 결과로 변동성과 도구 작동을 확인한 뒤 본 실험의 표본 수를 사전 등록한다. 이 파일럿으로 Phase 2 통과를 판정할 수 없다.

[실행기 설정](../../../tools/benchmark_trials/README.md)과 [과제 준비](../../../tools/benchmark_corpus/README.md)를 마친 뒤 저장소 루트에서 실행한다. 각 실행의 비공개 증빙은 별도 디렉터리에 저장한다. `description.json`에는 모델과 실행기 해시, `judge.json`에는 두 심사자와 루브릭, `evaluator.json`에는 채점기 구성이 있다.

```sh
python -m tools.benchmark_trials run --config local.json --corpus quixbugs-data --lock artifacts/benchmark/quixbugs-dev-v1/lock.json --expected-lock-sha256 2d86a95f4dbf455c9e647a4bee1dfff54b28a6d5d0faf5b96cca4a2aa5217abd --out ../dev-trials --split dev
```
