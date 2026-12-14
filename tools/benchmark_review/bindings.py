"""Check independently registered inputs and join the immutable ledger by scheduled key."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from tools.benchmark.design import ARMS, canonical, check_lock, checksum, require, timestamp
from tools.benchmark.statistics import index_observations
from tools.benchmark_corpus.corpus import digest, product_contract, validate_contract
from tools.benchmark_corpus.evaluate import load_manifest, load_oracle
from tools.benchmark_corpus.wasi import WASI_PROFILE
from tools.benchmark_trials import runner
from tools.benchmark_trials.agent import DEFAULT_BUDGET, SYSTEM
from tools.benchmark_trials.model import SCHEMA
from tools.evaluation_contract.storage import fields, file_digest, loads, read
from tools.evaluation_contract.study import checked_freeze
from tools.patch_verification import diagnosis, recovery_policy
from tools.secret_artifact_security import verify as surface_policy


def registration(args):
    lock = read(args.lock)
    check_lock(lock, args.expected_lock_sha256)
    plan = lock["plan"]
    envelope = read(args.freeze)
    judge = checked_freeze(envelope)
    require(plan["judge"]["sha256"] == envelope["sha256"] and plan["rubric"] == judge["rubric"],
            "judge freeze or rubric differs from registration")
    manifest = load_manifest(args.corpus)
    require(plan["dataset"] == {"version": manifest["dataset_id"], "sha256": manifest["dataset_sha256"]}
            and plan["evaluator"]["sha256"] == judge["evaluator"]["sha256"] == manifest["evaluator_sha256"],
            "registered dataset or evaluator mismatch")
    tasks = {t["task_id"]: t for t in manifest["tasks"]}
    require(len(tasks) == len(manifest["tasks"]) == len(plan["cases"]), "case inventory mismatch")
    for case in plan["cases"]:
        task = tasks[case["id"]]
        for field, key in (("split", "split"), ("task_type", "task_type"), ("risk_stratum", "risk"),
                           ("snapshot_sha256", "snapshot_sha256"), ("contract_sha256", "contract_sha256"),
                           ("visible_input_sha256", "problem_sha256")):
            require(case[field] == task[key], "registered case mismatch")

    # Reconstruct the public runner identities without loading a model or starting a guest.
    sources = {p.name: runner.source_hash(p) for p in Path(runner.__file__).parent.glob("*.py")}
    product = {m.__name__: runner.source_hash(m.__file__) for m in (diagnosis, recovery_policy, surface_policy)}
    policy = {"sources": product, "runner": sources, "public_prompt": SYSTEM}
    require(plan["policy"]["sha256"] == checksum(policy)
            and plan["variants"] == {arm: runner.identity(arm, [arm, policy]) for arm in ARMS}
            and plan["tool_schema"]["sha256"] == checksum(SCHEMA)
            and plan["image"]["sha256"] == checksum(WASI_PROFILE)
            and plan["verification_profile"]["sha256"] == checksum(
                [manifest["evaluator_sha256"], WASI_PROFILE, sources]), "runner policy or evaluator profile mismatch")
    limits = read(args.description)["budget_values"] if args.description else DEFAULT_BUDGET
    require(plan["budget"]["sha256"] == checksum(limits), "budget mismatch, supply registered --description")
    return lock, tasks, runner.trial_budget(limits, WASI_PROFILE["wall_seconds"])


def task_inputs(root, task, limits):
    # Inspect only the selected split's files. The manifest itself covers all splits.
    for key in ("input_path", "contract_path", "oracle_path", "workspace"):
        require((root / task[key]).resolve().is_relative_to(root.resolve()), "path outside corpus")
    problem = runner.visible_input(root, task)
    runner.check_contract_budget(root, task, limits)
    contract = read(root / task["contract_path"])
    validate_contract(contract)
    require(contract == product_contract(problem), "task contract mismatch")
    workspace = root / task["workspace"]
    files = {p.name: file_digest(p) for p in workspace.iterdir()}
    require(set(files) == {"solution.py", "LICENSE"} and digest(files) == task["snapshot_sha256"]
            and files["solution.py"] == hashlib.sha256(problem["source"].encode()).hexdigest(),
            "workspace snapshot mismatch")
    oracle = load_oracle(root, task)
    require(oracle["task_id"] == task["task_id"] and oracle["function"] == problem["function"],
            "oracle identity mismatch")
    return problem, oracle


def ledger_entries(root, lock):
    pin = lock["lock_sha256"]
    require(read(root / "registration.json") == {"lock_sha256": pin}, "ledger registration mismatch")
    rows = (loads(line) for line in (root / "runs.jsonl").read_bytes().splitlines())
    indexed = index_observations(lock, rows)
    scheduled = {checksum(key): key for key in runner.schedule(lock["plan"], None)}
    names = {checksum(dict(zip(("case_id", "variant", "seed"), key))): row for key, row in indexed.items()}
    receipts = {p.name for p in (root / "receipts").iterdir()}
    require(receipts == {n + ".json" for n in names}, "receipt inventory differs from runs")
    entries = {}
    for path in (root / "claims").iterdir():
        token = path.stem
        require(token in scheduled and path.name == token + ".json", "unscheduled claim")
        claim = read(path)
        require(canonical(claim) == canonical(dict(scheduled[token], lock_sha256=pin, started_at=claim["started_at"]))
                and timestamp(lock["frozen_at"]) <= timestamp(claim["started_at"]) <= datetime.now(timezone.utc),
                "claim registration mismatch")
        if token not in names:
            entries[token] = (claim, None)
            continue
        raw = (root / "receipts" / path.name).read_bytes()
        receipt = loads(raw)
        fields(receipt, ("started_at", "row", "evidence"))
        row = names[token]
        require(hashlib.sha256(raw).hexdigest() == row["evidence_sha256"]
                and canonical(receipt["row"]) == canonical({k: v for k, v in row.items() if k != "evidence_sha256"})
                and claim["started_at"] == receipt["started_at"]
                and timestamp(claim["started_at"]) <= timestamp(row["observed_at"]), "receipt binding mismatch")
        entries[token] = (row, receipt["evidence"])
    require(names.keys() <= entries.keys(), "receipt without claim")
    return entries
