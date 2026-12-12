# QuixBugs Python repair corpus

This package materializes 31 ordinary Python algorithm repairs from [QuixBugs commit 4257f44](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf). It reads original Git blobs at that revision, including the MIT license that accompanies every task workspace. The upstream project also provides [legal notes](https://github.com/jkoppel/QuixBugs/blob/4257f44b0ff1181dedaedee6a447e133219fcebf/legal_notes.txt).

## Prepare and verify

Run these commands from the ForgeOps root. Keep the upstream checkout and the dataset root accessible only to the operator. Use a new output directory each time.

```sh
python -m pip install -r requirements-check.txt
git clone https://github.com/jkoppel/QuixBugs.git quixbugs-upstream
python -m tools.benchmark_corpus materialize --checkout quixbugs-upstream --output quixbugs-data
python -m tools.benchmark_corpus verify --corpus quixbugs-data --expected-digest 7326091dd4d3e2f6ddc1caa6710fa16db08d39c9d33433247038a069d13f6c62
```

Only `tasks/<task-id>/problem.json` and that task's `workspace/` are agent-visible. Give both variants the same immutable bytes. Each problem provides source, an API description, a target path and one public example. Original docstring examples have been removed. The upstream checkout contains corrected programs and public test answers. Neither the checkout nor the operator directory belongs in the generation workspace.

`corpus.json` records the task IDs, split, risk, task type, upstream blob hashes, public input and snapshot hashes, contract digest, oracle digest and evaluator profile. The digest covers the manifest with its own digest field omitted. JSON is serialized using the repository's canonical JSON format. Pair the dataset with the experiment runner's actual model, tool schema, policy and budget digests in the run contract.

Each task's `contract_path` points to `operator/contracts/<task-id>.json`. The materializer and verifier validate these files against the pinned Product Task Contract 1.0 schema in `contracts/product-task-contract/1.0/schema.json`. Verification checks the file digest and matches the contract to the public problem and local runner defaults. These limits allow 360 seconds, 12 actions, 6 commands, 2 repairs and zero model cost.

## Grading

Install `wasmtime==44.0.0` into a dedicated Python environment and obtain the [CPython 3.13.9 WASI archive](https://github.com/brettcannon/cpython-wasi-build/releases/download/v3.13.9/python-3.13.9-wasi_sdk-24.zip). The loader verifies SHA-256 `f974d681668b8a51bf548474c9999630fe83a316155a4e937eaff57ea3ea4f39` before compiling it.

```sh
python -m pip install wasmtime==44.0.0
python -m tools.benchmark_corpus calibrate --checkout quixbugs-upstream --wasi-archive python-3.13.9-wasi_sdk-24.zip
python -m tools.benchmark_corpus evaluate --corpus quixbugs-data --task-id quixbugs-gcd --candidate candidate/solution.py --wasi-archive python-3.13.9-wasi_sdk-24.zip
```

The calibration command reruns each original and reference implementation and compares all statuses with the committed calibration. Exit codes for grading are 0 for behavioral success, 1 for an evaluated candidate that failed, and 2 for a reported infrastructure failure. Setup and identity errors terminate the CLI with a diagnostic. Count those as infrastructure failures in a trial. A candidate's exception, bounded output violation or fuel exhaustion counts as a failed check.

For repeated local grading, construct one `WasiRuntime(archive_path)`, call `evaluate_candidate(corpus_dir, task_id, source_bytes, runtime)` per candidate, then call `runtime.close()`. Its return value contains the boolean task success, the count of healthy-before checks and count regressed, and operator-only outcomes by group. Each call to the guest evaluates one input in a fresh WASM store. The host compares the returned value to the expected output. The guest receives only the candidate, function name and arguments, with read-only access to the pinned standard library. No operator checkout, test answers, network or inherited host environment are exposed. The profile fixes four billion fuel units, 96 MiB guest memory, a ten-second epoch deadline and a 64 KiB output cap. Blocking WASI polling is disabled.

On Linux, `--podman` selects the existing pinned rootless Podman verifier profile. The pinned container image must already be present. The operator first verifies that the original reproduces the frozen pass set across all graded rows, including the public example. Each experimental arm must use the same backend. The local WASI results describe a different execution environment from the Linux verifier. E3 evidence and release determinations are evaluated by the project gates.

## Denominators and interpretation

The complete upstream inventory has 40 Python programs. The materializer selects every program with a JSON testcase file. It records the nine exclusions with graph or object fixtures that require a different adapter. All 31 eligible programs belong to the Python library repair task type and the T0 benchmark risk stratum. A stable SHA-256 ordering assigns 5 dev, 13 test and 13 hidden tasks before trials.

Of the 242 upstream rows, 239 are usable. The upstream default skips knapsack row 10 and Levenshtein row 4. Both original and reference exceeded the frozen fuel limit for Levenshtein row 3. These exclusions and the original outcomes remain in the operator records. Among usable rows, 31 form the public examples, 138 are hidden failing-before cases, and 70 are hidden healthy-before checks. Three additional operator-authored checks bring the held-out regression group to 73. Bitcount must handle zero, next permutation must return the documented sentinel at the last permutation, and wrapping a long word must preserve the first correctly split line. The calibration observed each supplemental check passing before repair and on the upstream reference.

Across all tasks, `baseline_passed` totals 76. It includes the 73 held-out checks plus three originally passing public examples for `is_valid_parenthesization`, `next_palindrome` and `quicksort`. Each example stays in the visible group and runs once. Any of these 76 checks that fails after repair contributes to `regressed`.

The deterministic partition publishes the first failing row when a separate failing row remains. When there is only one failing row, that row stays hidden and a passing example can be published. Every eligible task has at least one independent healthy-before and hidden failing-before check. Success requires all public, regression and hidden checks to pass. The upstream tests use a tolerance for square roots, materialize two generator functions, and check tuples for Hanoi moves. Code correctness is limited to the observed tests. These published problems and solutions can occur in model training data, and the cohort represents short algorithm repairs.

Run unit tests with `python -m pytest tests/benchmark_corpus tools/benchmark_corpus/test_corpus.py`. Set `FORGEOPS_WASI_ARCHIVE` to the pinned zip to enable the guest runtime checks, and `FORGEOPS_QUIXBUGS_CHECKOUT` to enable dataset integration tests.
