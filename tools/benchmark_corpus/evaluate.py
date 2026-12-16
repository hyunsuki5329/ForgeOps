"""Grade guest observations on the operator side. No expected value enters a guest."""
import json
import math
from pathlib import Path

from .corpus import CHECK_GROUPS, baseline_pass_ids, digest, evaluator_identity, product_contract, validate_contract
from tools.snapshot_context.model import canonical_json_bytes, sha256_bytes
from .wasi import GUEST, MAX_SOURCE_BYTES


def matches(function, case, actual):
    expected = case["expected"]
    if case.get("comparison") == "prefix":
        return isinstance(actual, list) and actual[:len(expected)] == expected
    if function == "sqrt":
        try:
            return (type(actual) in (int, float) and math.isfinite(actual)
                    and abs(actual - expected) <= case["args"][-1])
        except OverflowError:
            return False
    # Upstream uses Python equality, including numerical equality across ints and
    # floats. JSON's boolean type must still be preserved for predicate outputs.
    if type(actual) is bool or type(expected) is bool:
        return type(actual) is type(expected) and actual == expected
    return actual == expected


def check(runtime, source, function, case):
    observed = runtime.observe(source, function, case["args"])
    if observed["state"] == "RETURN":
        return "PASS" if matches(function, case, observed["value"]) else "FAIL"
    if observed["state"] not in {"ERROR", "LIMIT", "INFRA_FAILURE"}:
        raise ValueError("unexpected runtime result")
    return observed["state"]


class PodmanRuntime:
    """Linux alternative using the repository's pinned rootless Podman profile."""
    def __init__(self):
        from tools.patch_verification.container import IMAGE
        self.profile = {"id": "quixbugs-rootless-podman-v1", "image": IMAGE,
                        "worker_profile": "python-unittest", "wall_seconds": 90}
        self.verified_baselines = set()

    def observe(self, source, function, args):
        from tools.patch_verification.container import execute_worker
        from tools.patch_verification.workspace import SourceFile

        if len(source) > MAX_SOURCE_BYTES:
            return {"state": "LIMIT"}
        try:
            request = repr((source.decode("utf-8"), function, args))
        except UnicodeError:
            return {"state": "ERROR"}
        result = execute_worker(
            {"solution.py": SourceFile(source, False)}, "python-unittest",
            GUEST.read_text(encoding="utf-8"), [request],
        )
        if result["cleanup"] != "REMOVED":
            return {"state": "INFRA_FAILURE"}
        if result["reason"] == "CHECK_TIMEOUT":
            return {"state": "LIMIT"}
        if result["reason"] == "TEST_EXECUTION_UNAVAILABLE":
            return {"state": "ERROR"}
        if result["reason"] != "CHECK_EXECUTED":
            return {"state": "INFRA_FAILURE"}
        record = result.get("payload")
        if isinstance(record, dict) and set(record) == {"state", "value"} and record["state"] == "RETURN":
            return record
        return {"state": "ERROR"}


def load_manifest(root):
    raw = (root / "corpus.json").read_bytes()
    manifest = json.loads(raw)
    content = {k: v for k, v in manifest.items() if k != "dataset_sha256"}
    if digest(content) != manifest["dataset_sha256"] or canonical_json_bytes(manifest) != raw:
        raise ValueError("dataset hash mismatch")
    if manifest["evaluator_sha256"] != digest(evaluator_identity()):
        raise ValueError("evaluator hash mismatch")
    if "dataset_id" in manifest or any(t["task_id"].startswith("humanevalpack-") for t in manifest["tasks"]):
        from .combined import verify_lock
        verify_lock(manifest)
    return manifest


def load_oracle(root, task):
    oracle_bytes = (root / task["oracle_path"]).read_bytes()
    if sha256_bytes(oracle_bytes) != task["oracle_sha256"]:
        raise ValueError("oracle hash mismatch")
    oracle = json.loads(oracle_bytes)
    for group in CHECK_GROUPS:
        for row in oracle[group]:
            if "argument_key_order" in row:
                row["args"] = [
                    {k: arg[k] for k in keys} if keys is not None else arg
                    for arg, keys in zip(row["args"], row["argument_key_order"], strict=True)
                ]
    return oracle


def audit_corpus(root, expected_digest=None):
    root = Path(root)
    manifest = load_manifest(root)
    if expected_digest is not None and manifest["dataset_sha256"] != expected_digest:
        raise ValueError("dataset does not match pinned digest")
    if "dataset_id" in manifest:
        from .combined import audit_inventory
        audit_inventory(root, manifest)
    for task in manifest["tasks"]:
        oracle = load_oracle(root, task)
        if task["counts"]["baseline_passed"] != len(baseline_pass_ids(oracle)):
            raise ValueError("baseline pass count mismatch")
        problem = (root / task["input_path"]).read_bytes()
        if sha256_bytes(problem) != task["problem_sha256"]:
            raise ValueError("visible problem hash mismatch")
        contract_bytes = (root / task["contract_path"]).read_bytes()
        if sha256_bytes(contract_bytes) != task["contract_sha256"]:
            raise ValueError("contract hash mismatch")
        contract = json.loads(contract_bytes)
        validate_contract(contract)
        if contract["task_id"] != task["task_id"] or contract != product_contract(json.loads(problem)):
            raise ValueError("contract does not match task")
        workspace = root / task["workspace"]
        if {f.name for f in workspace.iterdir()} != {"solution.py", "LICENSE"}:
            raise ValueError("workspace inventory mismatch")
        files = {f.name: sha256_bytes(f.read_bytes()) for f in workspace.iterdir()}
        if digest(files) != task["snapshot_sha256"]:
            raise ValueError("snapshot hash mismatch")
    return {"dataset_sha256": manifest["dataset_sha256"], "verified_tasks": len(manifest["tasks"])}


def evaluate_candidate(corpus_dir, task_id, source, runtime):
    """Return deterministic operator metrics; never send this record to a model."""
    root = Path(corpus_dir)
    manifest = load_manifest(root)
    task = next(task for task in manifest["tasks"] if task["task_id"] == task_id)
    oracle = load_oracle(root, task)
    passed = baseline_pass_ids(oracle)
    baseline_error = False
    # The frozen observations are WASI-specific. A different backend must
    # reproduce the original pass set across the entire graded partition.
    if isinstance(runtime, PodmanRuntime):
        key = (manifest["dataset_sha256"], task_id)
        if key not in runtime.verified_baselines:
            original = (root / task["workspace"] / "solution.py").read_bytes()
            for group in CHECK_GROUPS:
                for case in oracle[group]:
                    result = check(runtime, original, task["function"], case)
                    if result == "INFRA_FAILURE" or (result == "PASS") != (case["id"] in passed):
                        baseline_error = True
                        break
                if baseline_error:
                    break
            if not baseline_error:
                runtime.verified_baselines.add(key)
    groups = {}
    for group in CHECK_GROUPS:
        groups[group] = {c["id"]: ("INFRA_FAILURE" if baseline_error else
                                   check(runtime, source, oracle["function"], c)) for c in oracle[group]}
    outcomes = {key: result for group in groups.values() for key, result in group.items()}
    infra = "INFRA_FAILURE" in outcomes.values()
    return {"task_id": task_id, "status": "INFRA_FAILURE" if infra else "EVALUATED",
            "task_success": None if infra else all(result == "PASS" for result in outcomes.values()),
            "baseline_passed": len(passed),
            "regressed": None if infra else sum(outcomes[key] != "PASS" for key in passed),
            "checks": groups, "profile_sha256": digest(runtime.profile),
            "candidate_sha256": sha256_bytes(source), "oracle_sha256": task["oracle_sha256"]}
