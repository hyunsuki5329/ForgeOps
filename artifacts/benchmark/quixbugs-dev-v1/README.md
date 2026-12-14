# QuixBugs 개발용 파일럿 사전 등록

고정된 31개 과제 중 개발용 5개만 실행한다. 과제당 5개 시드와 두 구현으로 총 50건이다. 나머지 26개는 본 실험용으로 보류한다. 공개 과제의 학습 데이터 중복 가능성과 짧은 알고리즘 문제라는 범위를 고려해 결과를 해석한다.

잠금 해시는 `2d86a95f4dbf455c9e647a4bee1dfff54b28a6d5d0faf5b96cca4a2aa5217abd`이다. `lock.json`의 설계는 성공률 15%p, 회귀율 5%p의 개선을 검출하는 데 필요한 표본 수를 추정한다. 가정한 공동 검정력 80%와 신뢰구간 폭 기준에서 본 실험에 최소 76개 독립 과제가 필요하다. 개발용 결과로 변동성과 도구 작동을 확인한 뒤 본 실험의 표본 수를 사전 등록한다. 이 파일럿으로 Phase 2 통과를 판정할 수 없다.

[실행기 설정](../../../tools/benchmark_trials/README.md)과 [과제 준비](../../../tools/benchmark_corpus/README.md)를 마친 뒤 저장소 루트에서 실행한다. 각 실행의 비공개 증빙은 별도 디렉터리에 저장한다. `description.json`에는 모델과 실행기 해시, `judge.json`에는 두 심사자와 루브릭, `evaluator.json`에는 채점기 구성이 있다.

```sh
python -m tools.benchmark_trials run --config local.json --corpus quixbugs-data --lock artifacts/benchmark/quixbugs-dev-v1/lock.json --expected-lock-sha256 2d86a95f4dbf455c9e647a4bee1dfff54b28a6d5d0faf5b96cca4a2aa5217abd --out ../dev-trials --split dev
```
