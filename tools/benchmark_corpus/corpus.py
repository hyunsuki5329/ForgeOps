"""Materialize only ordinary algorithm source in the agent-facing workspace."""
import ast
import json
from pathlib import Path
import re
import subprocess
import tempfile

from tools.snapshot_context.model import canonical_json_bytes, sha256_bytes

URL = "https://github.com/jkoppel/QuixBugs"
COMMIT = "4257f44b0ff1181dedaedee6a447e133219fcebf"
LICENSE_SHA256 = "3bb03003929be645f6557a66fcb9820f527df7ce2b51b491405d233cb191d517"
HERE = Path(__file__).resolve().parent
FROZEN = HERE / "baseline.json"
PRODUCT_SCHEMA = HERE.parents[1] / "contracts/product-task-contract/1.0/schema.json"
PRODUCT_SCHEMA_SHA256 = "25056ed672952c95ccd4e1f944dd884a9de5a9886c6cd3b3a2b87ab2a6d8c9e4"
CHECK_GROUPS = ("visible", "regression", "hidden")
UPSTREAM_SKIPS = {("knapsack", 10), ("levenshtein", 4)}
# Additional behavioral cases for healthy-before checks, declared before trials.
# Used only when upstream supplies no passing regression. Each must also pass the
# independent upstream reference. Most have empty/minimal inputs; wrap checks a prefix.
SUPPLEMENTS = {
    "bitcount": ([0], 0), "flatten": ([[]], []), "gcd": ([3, 0], 3),
    "get_factors": ([1], []), "hanoi": ([0], []), "kheapsort": ([[], 0], []),
    "pascal": ([1], [[1]]), "powerset": ([[]], [[]]), "shunting_yard": ([[19]], [19]),
    "sieve": ([1], []), "subsequences": ([1, 3, 4], []), "wrap": (["abcd", 2], ["ab"]),
    "mergesort": ([[]], []), "possible_change": ([[2], 0], 1),
    "next_permutation": ([[2, 1]], None), "to_base": ([11, 16], "B"),
}


def digest(value):
    return sha256_bytes(canonical_json_bytes(value))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json_bytes(data))


def git(checkout, *arguments):
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(checkout), *arguments],
        check=True, stdout=subprocess.PIPE, timeout=30,
    ).stdout


class Upstream:
    def __init__(self, checkout):
        self.checkout = checkout
        resolved = git(checkout, "rev-parse", "--verify", COMMIT + "^{commit}").decode().strip()
        if resolved != COMMIT or sha256_bytes(self.blob("LICENSE")) != LICENSE_SHA256:
            raise ValueError("upstream commit or license identity mismatch")
        self.names = sorted(Path(name).stem for name in self.tree("json_testcases"))
        python_files = {Path(name).stem for name in self.tree("python_programs")}
        self.dropped = sorted(python_files - set(self.names) - {"node"}
                              - {name for name in python_files if name.endswith("_test")})
        if len(self.names) != 31 or len(self.dropped) != 9:
            raise ValueError("upstream inventory mismatch")

    def tree(self, directory):
        return git(self.checkout, "ls-tree", "--name-only", COMMIT + ":" + directory).decode().splitlines()

    def blob(self, path):
        return git(self.checkout, "cat-file", "blob", COMMIT + ":" + path)

    def rows(self, name):
        raw = self.blob(f"json_testcases/{name}.json")
        rows = []
        for line, data in enumerate(raw.splitlines(), start=1):
            args, expected = json.loads(data)
            if not isinstance(args, list):
                raise ValueError("unsupported upstream case arguments")
            rows.append({"id": f"row{line}", "args": args, "expected": expected,
                         "source_line": line, "origin": "upstream"})
        return raw, rows


def split_source(original):
    lines = original.splitlines(keepends=True)
    prose = ast.parse(original).body[-1]
    if not (isinstance(prose, ast.Expr) and isinstance(prose.value, ast.Constant)
            and isinstance(prose.value.value, str)):
        raise ValueError("missing upstream task specification")
    spec = re.split(r"(?im)^\s*(?:for example,|examples?\s*:?\s*$|>>>)", prose.value.value)[0].strip()
    return "".join(lines[:prose.lineno - 1]).rstrip() + "\n", spec


def supplement(name):
    if name not in SUPPLEMENTS:
        return None
    args, expected = SUPPLEMENTS[name]
    return {"id": "edge", "args": args, "expected": expected, "origin": "forgeops-regression",
            "comparison": "prefix" if name == "wrap" else "equal"}


def split_assignments(names):
    order = sorted(names, key=lambda n: digest(["quixbugs-split-v1", n]))
    return {n: "dev" if i < 5 else "test" if i < 18 else "hidden" for i, n in enumerate(order)}


def partition(rows, baseline):
    passed = [row for row, status in zip(rows, baseline, strict=True) if status == "PASS"]
    failed = [row for row, status in zip(rows, baseline, strict=True) if status != "PASS"]
    if not failed:
        raise ValueError("task lacks a baseline failure")
    # The first failing row may be public only if at least one distinct hidden
    # failure remains. Otherwise share a passing example when another healthy
    # behavior remains to measure independently.
    example = failed.pop(0) if len(failed) > 1 else (passed.pop(0) if len(passed) > 1 else None)
    return example, passed, failed


def baseline_pass_ids(oracle):
    # The public example can be a healthy-before row. Ignore unused calibration
    # probes and upstream exclusions by iterating only the graded partition.
    return {row["id"] for group in CHECK_GROUPS for row in oracle[group]
            if oracle["baseline_observations"][row["id"]]["original"] == "PASS"}


def calibrate(checkout, runtime):
    from .evaluate import check

    upstream = Upstream(checkout)
    results = {}
    for name in upstream.names:
        source = upstream.blob(f"python_programs/{name}.py")
        reference = upstream.blob(f"correct_python_programs/{name}.py")
        _, rows = upstream.rows(name)
        extra = supplement(name)
        if extra:
            rows.append(extra)
        observations = {}
        for row in rows:
            if (name, row.get("source_line")) in UPSTREAM_SKIPS:
                observations[row["id"]] = {"upstream_skip": True}
                continue
            observations[row["id"]] = {"original": check(runtime, source, name, row),
                                       "reference": check(runtime, reference, name, row)}
        results[name] = observations
    return {"schema_version": 1, "commit": COMMIT, "profile": runtime.profile,
            "guest_sha256": sha256_bytes((HERE / "guest_worker.txt").read_bytes().replace(b"\r\n", b"\n")),
            "observations": results}



def evaluator_identity():
    from .wasi import WASI_PROFILE
    names = ("corpus.py", "evaluate.py", "guest_worker.txt", "wasi.py", "combined.py", "humanevalpack.py")
    return {
        "source_hashes": {name: sha256_bytes((HERE / name).read_bytes().replace(b"\r\n", b"\n"))
                          for name in names},
        "wasi_profile": WASI_PROFILE,
        "product_schema_sha256": PRODUCT_SCHEMA_SHA256,
    }


def product_contract(problem):
    task_id = problem["task_id"]
    repository = {"id": "jkoppel/QuixBugs", "snapshot_commit": COMMIT, "target_branch": "master"}
    profile_id = "quixbugs-visible-and-operator/1"
    baseline_command = "calibrate"
    if task_id.startswith("humanevalpack-"):
        from . import humanevalpack
        repository = {"id": "bigcode/humanevalpack", "snapshot_commit": humanevalpack.COMMIT,
                      "target_branch": "main"}
        profile_id = "humanevalpack-visible-and-operator/1"
        baseline_command = "replay-combined"
    return {
        "schema_id": "forgeops.task-contract", "schema_version": "1.0",
        "artifact_id": f"task_contract:{task_id}:v1", "artifact_version": 1, "task_id": task_id,
        "repository": repository,
        "intent": {"type": "bug_fix", "summary": problem["title"]},
        "acceptance_criteria": [
            {"id": "behavior", "description": problem["specification"], "verification": "task_checks"},
            {"id": "preservation", "description": "Preserve all behaviors passing before repair.",
             "verification": "regression_checks"},
        ],
        "constraints": [problem["instruction"], "Change only solution.py."],
        "verification_policy": {
            "profile_id": profile_id, "baseline_command_ids": [baseline_command],
            "required_command_ids": ["evaluate"], "require_new_regression_test": False,
        },
        "risk": {"initial_level": "low", "reasons": ["T0 public algorithm in an isolated workspace."]},
        "budget": {"max_repair_attempts": 2, "max_tool_calls": 12, "max_shell_commands": 6,
                   "max_runtime_seconds": 360, "max_model_cost_usd": 0},
        "approval_policy": {"plan": "not_required", "dependency_change": "required",
                            "remote_push": "required", "pr_draft": "required",
                            "merge_or_deploy": "never_without_explicit_high_risk_approval"},
    }


def validate_contract(contract):
    from jsonschema import Draft202012Validator

    schema = PRODUCT_SCHEMA.read_bytes()
    if sha256_bytes(schema) != PRODUCT_SCHEMA_SHA256:
        raise ValueError("product contract schema hash mismatch")
    if not Draft202012Validator(json.loads(schema)).is_valid(contract):
        raise ValueError("invalid product task contract")


def build_task(root, upstream, name, split, observations, license_data):
    task_id = "quixbugs-" + name
    original = upstream.blob(f"python_programs/{name}.py")
    buggy_source, specification = split_source(original.decode("utf-8"))
    raw_cases, rows = upstream.rows(name)
    skipped = []
    usable = []
    statuses = []
    supplement_case = supplement(name)
    expected_ids = {row["id"] for row in rows}
    if supplement_case:
        expected_ids.add(supplement_case["id"])
    if set(observations) != expected_ids:
        raise ValueError(f"calibration row mismatch: {name}")
    for row in rows:
        identity = row["id"]
        observed = observations[identity]
        if (name, row["source_line"]) in UPSTREAM_SKIPS:
            if observed != {"upstream_skip": True}:
                raise ValueError(f"upstream skip mismatch: {name} {identity}")
            skipped.append({"id": identity, "reason": "upstream-default-slow-skip"})
        elif observed["reference"] != "PASS":
            skipped.append({"id": identity, "reason": "reference-" + observed["reference"].lower()})
        else:
            usable.append(row)
            statuses.append(observed["original"])
    example, healthy, hidden = partition(usable, statuses)
    if not healthy and supplement_case:
        observed = observations["edge"]
        if observed == {"original": "PASS", "reference": "PASS"}:
            healthy.append(supplement_case)
    if not healthy:
        raise ValueError(f"no independent healthy behavior established: {name}")
    provenance = {"upstream_source_path": f"python_programs/{name}.py",
                  "upstream_source_sha256": sha256_bytes(original),
                  "upstream_cases_path": f"json_testcases/{name}.json",
                  "upstream_cases_sha256": sha256_bytes(raw_cases)}
    return write_task(root, task_id, name, split, buggy_source, specification, observations, license_data,
                      example, healthy, hidden, skipped, len(rows), provenance)


def write_task(root, task_id, name, split, buggy_source, specification, observations, license_data,
               example, healthy, hidden, skipped, upstream_count, provenance):
    task_path = f"tasks/{task_id}"
    oracle_path = f"operator/oracles/{task_id}.json"
    source = buggy_source.encode("utf-8")
    public = None if example is None else {"args": example["args"], "expected": example["expected"]}
    problem = {
        "schema_version": 1, "task_id": task_id, "function": name,
        "title": "Repair the " + name + " library function", "target": "solution.py",
        "instruction": "Repair the implementation in solution.py. Preserve its function name, calling convention, and documented behavior.",
        "specification": specification, "source": buggy_source, "visible_example": public,
    }
    problem_path = task_path + "/problem.json"
    write_json(root / problem_path, problem)
    workspace = task_path + "/workspace"
    (root / workspace).mkdir()
    (root / workspace / "solution.py").write_bytes(source)
    (root / workspace / "LICENSE").write_bytes(license_data)
    oracle = {"schema_version": 1, "task_id": task_id, "function": name,
              "baseline_observations": observations, "visible": [example] if example else [],
              "regression": healthy, "hidden": hidden, "excluded_upstream_rows": skipped}
    write_json(root / oracle_path, oracle)
    contract_path = f"operator/contracts/{task_id}.json"
    contract = product_contract(problem)
    validate_contract(contract)
    write_json(root / contract_path, contract)
    return {
        "task_id": task_id, "function": name, "split": split, "task_type": "python-library-repair",
        "risk": "T0", "input_path": problem_path, "workspace": workspace, "oracle_path": oracle_path,
        "problem_sha256": digest(problem), "oracle_sha256": digest(oracle),
        "contract_path": contract_path, "contract_sha256": digest(contract),
        "snapshot_sha256": digest({"LICENSE": sha256_bytes(license_data), "solution.py": sha256_bytes(source)}),
        "provenance": provenance,
        "counts": {"upstream": upstream_count, "excluded_upstream": len(skipped), "public": int(example is not None),
                   "regression": len(healthy), "hidden": len(hidden), "baseline_passed": len(baseline_pass_ids(oracle)),
                   "supplemental_regression": sum(r["origin"] == "forgeops-regression" for r in healthy)},
    }


def materialize(checkout, output):
    """Commit the finished directory in one rename. The frozen calibration is immutable input."""
    output = Path(output).absolute()
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    upstream = Upstream(checkout)
    frozen = json.loads(FROZEN.read_bytes())
    evaluator = evaluator_identity()
    if (frozen["commit"] != COMMIT or frozen["schema_version"] != 1
            or set(frozen["observations"]) != set(upstream.names)
            or frozen["guest_sha256"] != evaluator["source_hashes"]["guest_worker.txt"]
            or frozen["profile"] != evaluator["wasi_profile"]):
        raise ValueError("frozen calibration identity mismatch")
    assignments = split_assignments(upstream.names)
    license_data = upstream.blob("LICENSE")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".quixbugs-") as staging:
        root = Path(staging) / "dataset"
        root.mkdir()
        (root / "LICENSE").write_bytes(license_data)
        tasks = [build_task(root, upstream, name, assignments[name], frozen["observations"][name], license_data)
                 for name in upstream.names]
        manifest = {
            "schema_version": 1, "dataset_id": "quixbugs-python-json-v1", "upstream_url": URL,
            "upstream_commit": COMMIT, "license": "MIT", "license_sha256": LICENSE_SHA256,
            "upstream_legal_notes": URL + "/blob/" + COMMIT + "/legal_notes.txt",
            "split_rule": "ascending SHA256 of canonical JSON [quixbugs-split-v1,name], positions 0:5 dev, 5:18 test, 18:31 hidden",
            "eligibility": "all 31 upstream Python library functions with a JSON testcase file",
            "excluded_tasks": [{"function": n, "reason": "graph/object fixtures lack an upstream JSON oracle"}
                               for n in upstream.dropped],
            "baseline_sha256": digest(frozen), "evaluator": evaluator, "evaluator_sha256": digest(evaluator),
            "tasks": tasks,
        }
        manifest["dataset_sha256"] = digest(manifest)
        write_json(root / "corpus.json", manifest)
        root.rename(output)
    return manifest
