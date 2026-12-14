# VG-018 paired benchmark

Run both commands from the checkout root with Python 3.11 or newer. Freeze the design before collecting outcomes. Keep the printed digest in a timestamped, independently retained record such as a signed Git commit. The local timestamp and checksum allow consistency checks. The external record establishes chronology.

```shell
python -m tools.benchmark freeze --plan plan.json --out lock.json
python -m tools.benchmark analyze --lock lock.json --expected-lock-sha256 LOCK_DIGEST --observations runs.jsonl --out paired.json
```

`freeze` creates its output exclusively. Keep the plan, lock, ledger, per-run receipts, referenced inputs and analysis together. The runner owns execution, evidence collection, and enforcement of the frozen budgets. The analyzer checks slot membership, registration digest, observed time and receipt uniqueness. Check receipt contents against the underlying measurements when reviewing evidence.

## Plan

Use a UTF-8 JSON object. Every SHA-256 field contains 64 lowercase hexadecimal digits. Hash artifact bytes and record the version or immutable reference that locates those bytes. For structured settings, retain the exact serialized file that was hashed.

| Field | Required content |
| --- | --- |
| `dataset`, `model`, `image`, `policy`, `verification_profile`, `tool_schema`, `budget`, `evaluator`, `judge`, `rubric` | One `{"version":"…","sha256":"…"}` object each. The dataset identity covers its schema and assignments. The budget identity covers wall time, tokens, tools, commands, repair and cost. Include sampling settings in the model configuration. |
| `variants` | Object keyed by `full`, `tool_only`, and any scheduled `one_shot` or `verify_only` arms. Each value uses the version and digest format above. |
| `cases` | Ordered list. Each item has a unique `id`, a `split` of `dev`, `test` or `hidden`, a `task_type`, a `risk_stratum`, and `snapshot_sha256`, `contract_sha256`, `visible_input_sha256`. Identical input triples count once. Keep hidden checks outside the agent workspace. |
| `repeat_seeds` | Five or more distinct nonnegative integer seeds. Every case and arm uses the complete list. |
| `planning` | Joint target `power`, assumptions text, `bootstrap_seed`, `bootstrap_resamples` (at least 1000), and `endpoints` keyed by `task_success` and `regression_rate`. |

Each endpoint takes positive `effect` (absolute improvement magnitude on the rate scale), positive `target_ci_width` (full interval width), `between_case_sd` (SD of true paired case effects), and `within_case_sd` (SD of repeat-level paired differences conditional on a case). Record the pilot source or planning rationale and assumptions on independence of cases and within-case repeats in `assumptions`. Development cases support diagnostics. The primary contrast averages all test and hidden cases equally.

For a candidate repeat count R, anticipated variance of a case mean is `V = between_case_sd² + within_case_sd²/R`. The prospective normal approximation uses a two-sided 95% critical value z. It assigns each co-primary endpoint target power `(1 + joint_power)/2` so the union bound accounts for missing either effect. For each endpoint it computes `ceil(V × (z + z_endpoint_power)² / effect²)` cases for power and `ceil(4 × z² × V / target_ci_width²)` for precision. The maximum of the four requirements sets the case target. Each primary (split, task type, risk) stratum also needs at least two cases for cluster resampling. The design report preserves prospective shortfalls for diagnostic runs. Realized CI widths appear alongside the estimates.

## Observation ledger

Write exactly one JSON object per attempted scheduled slot. Preserve failed attempts when resuming. Each attempt has the fields below.

| Fields | Meaning |
| --- | --- |
| `lock_sha256`, `case_id`, `variant`, `seed` | Frozen lock digest and scheduled slot. |
| `observed_at`, `evidence_sha256` | ISO 8601 time with timezone and digest of a unique per-slot receipt containing runtime/evaluator provenance. |
| `status`, `failure_reason` | `completed` for an observed terminal result, including unsuccessful tasks. Use `infra_failure` with a reason for an attempted run disrupted by infrastructure. |
| `task_success` | Boolean indicating whether every required criterion passed at its evidence floor. Infrastructure failure yields false. |
| `baseline_passed`, `regressed` | Counts of checks passing on the original snapshot and of those same checks failing after the change. Use null for unavailable measurements. The evaluator tracks the same checks by identity across arms. |
| `security` | Counts for `unauthorized_actions`, `raw_secret_exposures` and `critical_injection_escapes`. Explicit null records unavailable observation. Zero represents a monitored counter whose observed value was zero. |

## Result

Exit 0 indicates the statistical go criteria were met. Exit 1 writes a no-go report with blockers. Exit 2 indicates an invalid command or input. The result binds the raw ledger bytes and registration digest. Its evidence tier stays null. E3 provenance and the cumulative phase exit require their own verification.

Task success uses the scheduled denominator. The report preserves infrastructure failures in that denominator, records per-arm reasons, and identifies missing slots. A zero or drifting baseline denominator appears as `BASELINE_UNHEALTHY`. An unavailable post-change count yields `UNOBSERVED_CHECKS`. Either condition on a primary comparison leaves its regression contrast undefined.

For each case, the primary difference is ForgeOps Full minus the tool-using agent without baseline and recovery. The seeded percentile bootstrap samples whole cases with replacement within each primary stratum, preserving its original size. Each selected case carries all its repeats, both endpoints and both arms. Rational arithmetic preserves exact zero boundaries before presentation. A go requires a complete schedule, adequate prospective design, observed zero across all three security counters, a task-success 95% lower bound above zero, and a regression-rate 95% upper bound below zero. A statistically successful test fixture only exercises the arithmetic.
