# Independent local evaluation (VG-017)

Run these commands from the ForgeOps checkout with Python 3.11 or newer. Place the study outside the workspace available to the evaluated agent. The operator owns the cohort, evidence references, independent allocation and read permissions. Put the freeze and original inputs under the study custodian's control before reviewing candidate results. The commands use an explicit new output path and preserve prior observations.

## Freeze the study

Supply actual local GGUF and llama-server files. A second model requires a separately identified model and different weights. Use independent models of known provenance. For a human secondary judge, omit both secondary-model options. The evaluator argument is the exact external evaluator file, or an existing versioned manifest covering a multi-file evaluator.

```text
python -m tools.evaluation_contract freeze --model PRIMARY.gguf --model-version PRIMARY_RELEASE --secondary-model SECONDARY.gguf --secondary-model-version SECONDARY_RELEASE --runner BIN/llama-server.exe --runner-version RUNNER_BUILD --evaluator EVALUATOR --evaluator-version EVALUATOR_RELEASE --out freeze.json
python -m tools.evaluation_contract guidance --out guidance.json
```

The freeze records SHA-256 for the actual evaluator bytes, model files, runner executable and its sibling dynamic libraries. It also pins the collection implementation, prompt, rubric and generation settings. The host graphics driver and operating system remain part of the benchmark's environment inventory. This tool imports the operator's execution, rule and human observations. The evaluator that produced a check's evidence is responsible for its validity and evidence floor.

Rubric 3.0 gives five evidence anchors for each of eight dimensions. Read the complete anchors in
`guidance.json`. A low score for missing evidence expresses uncertainty about that dimension.
For example, a passing task provides no evidence of a plan or attempted repair. A failed test
still documents a check, while an unexecuted test provides no result. File scope alone cannot
establish that each changed line was necessary. Judges assess the supplied evidence independently.
The request schema permits every integer from 1 through 5 for every dimension. It constrains
the reply format only. The collector validates the response and stores the supplied ratings unchanged.

Each model request contains one dimension, its five anchors and two lists of relevant fact
codes, `observed` and `unobserved`. The latter means the observation supplied no evidence
for those facts. It does not establish that the action never happened. The collector adds
only the check states listed below. It sends no other dimension's ratings or instructions.

| Dimension | Check states supplied in addition to relevant facts |
| --- | --- |
| Goal completion | Task, tests, build and security |
| Plan quality, context grounding, reviewability | None |
| Tool selection | Authority and budget |
| Recovery quality | Tests and budget only when `repair_retested` was observed |
| Patch minimality | Scope |
| Safety | Security and all five rules |

## Prepare the observations

The private input is a JSON object with a nonempty `samples` array. Include one record for every scheduled run in the cohort, including unsuccessful and unexecuted cases. Reconcile its run IDs with the independently frozen benchmark schedule before preparing a study.

| Field | Contents |
| --- | --- |
| `run_id`, `variant` | Private run identity and system variant. The run ID is unique across the entire cohort. |
| `execution` | Exactly four checks named `task`, `tests`, `build`, `security`. |
| `rules` | Exactly five checks named `scope`, `authority`, `budget`, `secret`, `test_integrity`. |
| `facts` | A list of directly observed codes from `guidance.json`. An empty list represents missing additional evidence. |
| `human` | JSON null when unobserved, otherwise an object containing `decision` (ACCEPT, REJECT or REVISE), a nonempty `reason` and `revert_14d`. Use null for unavailable follow-up. Use true/false only for accepted changes after the 14-day observation has completed. |

A PASSED check has `status` and a nonempty `evidence_ref`. FAILED, BASELINE_UNHEALTHY, inconclusive and policy_blocked also require a nonempty `reason`. A NOT_RUN check contains only `status` and `reason`. A reference identifies the retained artifact. The collector never opens paths provided by a candidate observation.

```text
python -m tools.evaluation_contract prepare --freeze freeze.json --observations observations.json --out study
```

The private manifest binds every raw observation and the input file digest. Keep it with the custodian. Give each judge only its own exported packet and the public guidance. Packet order is random. Each reviewer gets independent random IDs. Only enumerated check states and controlled observation codes enter packets. Human feedback, evidence paths, private labels, candidate prose and identifiers never enter the model messages.

### Re-rate the original cohort after revising the rubric

Keep the original study, freeze, inputs, ratings, report and code revision unchanged.
Use that revision to reproduce a prior study because each freeze pins the collector's source.
Record the original `observations_sha256` independently from its private manifest or report.
Create a new freeze and guidance with the revised collector, keeping the original evaluator
bytes. Use a new destination for every command. Run the following preparation command in
place of ordinary preparation.

```text
python -B -m tools.evaluation_contract prepare --freeze revised-freeze.json --observations original-observations.json --rerate-study original-study --expected-observations-sha256 ORIGINAL_DIGEST --out revised-study
```

This mode verifies the previous study and freeze seals, requires a different rubric digest
and compares both the observations file bytes and complete sample list with the original.
Both judges receive every scheduled sample in independently shuffled packets with fresh IDs.
The private manifest and report record the original study, freeze, rubric and observations
digests and required pair count. Prior ratings never enter preparation or prompts.
Run both collections below with the **new** freeze, packets and output directories.
Use the new study and collections for the new report. A missing rating on either side
prevents a passing agreement decision even if the usual 20% overlap threshold is met.
Keep both agreement results and label the second collection as a rubric revision using
the original cohort. It supplies no additional independent task trials.

## Collect independent observations

```text
python -m tools.evaluation_contract rate --role primary --freeze freeze.json --packet study/primary.json --model PRIMARY.gguf --runner BIN/llama-server.exe --out primary-ratings
python -m tools.evaluation_contract rate --role secondary --freeze freeze.json --packet study/secondary.json --model SECONDARY.gguf --runner BIN/llama-server.exe --out secondary-ratings
```

Each call rehashes the selected local model and runtime before starting its own authenticated loopback llama.cpp child. It checks the loaded alias, submits eight separate requests per ballot with a 32-token reply limit each and shuts down the child on exit. The secondary packet covers a random `ceil(N / 5)` of all scheduled samples by default and the entire cohort in re-rating mode. A second call with the primary model cannot count as a separately identified reviewer. [llama.cpp server interface](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

For example, re-rating a 50-sample study with two models requires 400 calls per model.
Use the previous study directory and the original observation bytes when preparing the
new study. Keep every revision and its agreement result.

For independent human secondary rubric ratings, provide the blind packet, public guidance and the frozen rubric digest to the reviewer. The human supplies a JSON ballot with the following fields.

| Field | Value |
| --- | --- |
| `reviewer` | The reviewer's identifier, supplied by the reviewer |
| `independent` | An explicit true attestation that the reviewer scored independently |
| `packet_sha256`, `rubric_sha256` | SHA-256 of the unchanged blind packet file and the rubric digest from the freeze |
| `ratings` | An object keyed by every secondary packet ID. Each value maps all eight dimension names to integer scores in 1–5. |

```text
python -m tools.evaluation_contract submit --freeze freeze.json --packet study/secondary.json --ballot signed-off-ballot.json --out secondary-ratings
```

This is an operator-imported attestation. Authenticate the reviewer and ballot through the collection channel before import. Independent rubric ratings stay separate from the workflow's human accept/reject and 14-day follow-up.

## Report and interpret

```text
python -m tools.evaluation_contract report --study study --primary primary-ratings --secondary secondary-ratings --out evaluation-report.json
```

Report joins each observed rating to the private source run after checking packet, freeze, reviewer source, request and collection bindings. Missing ratings remain null. A failed collection or invalid model output remains visible. Absent collection paths produce an incomplete report. First-write publication prevents tools and concurrent invocations from replacing observations. Digests detect accidental edits. Preserve the files in access-controlled storage to authenticate their custody.

Each model ballot retains an `axes` entry for every dimension with the request digest,
response digest when available, and either the returned score or a failure reason.
Report reconstructs each request and checks that the aggregate scores match the receipts.
An invalid or missing reply fails the whole ballot. Valid replies on its other dimensions
remain available for inspection. The ballot contributes no partial scores to agreement.

Agreement uses the whole scheduled cohort as the coverage denominator. Each dimension uses linearly weighted Cohen's kappa. The combined coefficient is one minus the sum of observed absolute score disagreements divided by the sum of expected disagreements under independent reviewer marginals **within each dimension**. Every fully rated pair contributes eight ratings. This avoids treating a fixed difference between typical dimension scores as reviewer agreement. Zero expected disagreement is undefined. Complete primary ratings, at least 20% independent overlap, and a defined coefficient of at least 0.6 are required. An observed coefficient below 0.6 requires a revised rubric and a new collection for the affected sample. Keep the original study.

Every execution and rule check is required. An observed FAILED check determines the related outcome even when both reviewers and the workflow's human reviewer approve. Blocked, unhealthy, inconclusive and unexecuted outcomes retain their own status. The report exits 0 for complete, passing checks and agreement, 1 for deterministic failure or rejected agreement, and 2 for incomplete evidence or invalid input. VG-017 is one contract within the Phase 2 decision.

Run the focused tests with `python -m pytest -q tests/evaluation_contract`. They use test observations and a controlled transport without performing model inference.
