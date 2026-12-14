# QuixBugs 개발용 재검사

첫 파일럿에서 모델이 검사 요청의 예시 문자열을 실제 구현으로 반복 전송했다. 두 비교군의 공통 도구 안내에서 복사 가능한 예시 값을 제거했다. ForgeOps는 똑같은 코드를 다시 검사하라는 요청에 직전 관측과 수정 안내를 반환하고, 또 반복하면 `NO_PROGRESS`로 끝낸다. 제출한 수정은 별도로 검사한다. 모델 응답이 잘렸을 때 확인된 토큰 수와 종료 사유를 기록한다.

[첫 실험](../quixbugs-dev-v1/README.md)과 동일한 개발용 5개 과제, 5개 시드, 두 비교군, 모델과 예산을 사용한다. 사전 비교 항목은 검사 예산 소진 건수, 과제 성공 건수와 인프라 실패 건수다. 두 버전의 결과를 각각 보존한다. 같은 개발용 과제를 재사용하므로 본 실험에서 독립 표본으로 세지 않는다.

```sh
python -m tools.benchmark_trials run --config local.json --corpus quixbugs-data --lock artifacts/benchmark/quixbugs-dev-v2/lock.json --expected-lock-sha256 8d92052d30a83ad8a77b38e1022805d4487031e0207692ba82b2433f9a060c75 --out ../dev-trials-v2 --split dev
```

설정과 코퍼스 준비는 [실행기 안내](../../../tools/benchmark_trials/README.md)를 따른다. 심사 계약과 평가자 파일은 첫 실험의 [judge.json](../quixbugs-dev-v1/judge.json)과 [evaluator.json](../quixbugs-dev-v1/evaluator.json)을 사용한다.
