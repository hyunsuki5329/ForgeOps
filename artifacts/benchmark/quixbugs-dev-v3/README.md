# QuixBugs 개발용 실험 3

[두 번째 실행](../quixbugs-dev-v2/README.md)에서 두 비교군 모두 성공이 0건이었다. 이번에는 공통 지침에서 제출 방법을 먼저 설명한다. 파일이 바뀌기 전까지 다시 읽기는 한 번, 선택 검사는 두 번까지 허용하며 두 번째 검사에는 코드를 명시해야 한다. 마지막 행동 또는 마지막 검사 기회에는 제출을 요청한다.

같은 모델, 개발용 과제 5개, 시드 5개와 예산을 유지한다. 종료 사유, 제출 수, 성공 수, 관측된 회귀와 누락을 각 버전별로 비교한다. 반복 사용한 개발용 표본은 본 실험에 포함하지 않는다. 평가자와 심사 기준은 [첫 실험](../quixbugs-dev-v1/README.md)과 같다.

[실행기 설정](../../../tools/benchmark_trials/README.md)을 준비한 뒤 이 등록 시점의 코드로 실행한다.

```sh
python -m tools.benchmark_trials run --config local.json --corpus quixbugs-data --lock artifacts/benchmark/quixbugs-dev-v3/lock.json --expected-lock-sha256 825d29b0e2a0f721b4d1f0b0314b341516fe79d066abfa451eda21f0fb2e975a --out ../dev-trials-v3 --split dev
```
