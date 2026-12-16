# Scheduled trial observations for blind review

Run from the checkout root with the [trial runner dependencies](../benchmark_trials/README.md).
Use a private, quiescent copy of the registered ledger. Keep the independently recorded lock
digest, registration materials, corpus, ledger and output under operator custody.

```text
python -B -m tools.benchmark_review --ledger LEDGER --lock LOCK.json --expected-lock-sha256 DIGEST --freeze JUDGE.json --corpus CORPUS --cohort dev --out observations.json
python -B -m tools.evaluation_contract prepare --freeze JUDGE.json --observations observations.json --out study
```

Use the digest printed at registration. For a custom budget, add
`--description DESCRIPTION.json` from the same registration. The default limits also require
a matching budget hash. The review output must be new and outside the ledger and corpus.
Exit 0 means the observations were written. Exit 2 indicates an invalid input or publication error.
Neither command starts a model, runs submissions, or assigns ratings.

Use `dev` for development. Only use `primary` for a separately authorized test and hidden
cohort. The adapter verifies the full ledger inventory against the registered schedule and
reads problem files, snapshots, contracts and oracles only for the selected cohort. Every
scheduled pair and seed in that cohort contributes both arms. Missing claims, claims without
receipts and infrastructure failures remain distinct in the private reasons with all checks
`NOT_RUN`. Duplicate rows, mismatched receipt exports, missing corresponding claims,
unregistered cases and inconsistent operator grades abort publication.

Each private run ID combines the lock digest, canonical scheduled key hash (the receipt
filename stem) and receipt byte hash, or `unobserved` for absent receipts. Evidence references
point to the corresponding operator receipt. These checks detect inconsistency. Authenticating
custody still requires an independent copy, since someone able to rewrite the entire ledger
can also recompute its hashes.

## Observation boundaries

- Task status follows the closed trial outcome. Tests use the retained candidate's visible,
  regression and hidden checks, including a candidate left by stopped recovery. An unchanged
  original graded because no candidate was admitted supplies no candidate test or scope verdict.
- Scope covers the single allowed output file. Test integrity covers the pinned evaluator,
  operator oracle and exact check inventory. Neither establishes patch minimality. The adapter
  checks source bytes, submission trace, baseline pass set, regressions and score consistency.
- Authority measures dispatches. Denied requests remain distinct. Secret observations cover
  the monitored surfaces only. Missing counters remain unavailable. Budget checks compare the
  recorded counters, token reservations and elapsed milliseconds to the frozen ceilings.
  A missing completion receipt leaves an otherwise within-budget result inconclusive.
- No build or matched injection test was registered. Security remains unavailable unless a
  monitored violation independently establishes failure. Human review and follow-up stay null.
  Only controlled facts supported by the retained evidence are exported.
- Keep observations and the study manifest private. Follow the [review protocol](../evaluation_contract/README.md)
  to distribute each reviewer's separate blind packet. This adapter supplies no go/no-go verdict.

Run `python -B -m unittest discover -v -s tests/benchmark_review` for synthetic CLI checks.
