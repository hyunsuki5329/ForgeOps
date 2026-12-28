"""The pre-trial, two-source repair cohort. No generated solution is a selection input."""
from pathlib import Path
import stat
import tempfile

from . import corpus, humanevalpack as hep
from .corpus import digest, write_json

DATASET_ID = "quixbugs-humanevalpack-python-v1"
COHORT_SHA256 = "4a87644d7e1f3bc295492b0ced172c849b25464f4b5f4e4fcc80606c43d9e0f8"


def task_id(task):
    return "humanevalpack-" + task["task_id"].replace("Python/", "python-")


def build_task(root, task, rows, entry, record_sha, split, license_data):
    outcomes = entry["rows"]
    usable, skipped = [], []
    for row in rows:
        # Preserve int/float distinctions when the specification requires different answers.
        if outcomes[row["id"]]["original"] == "ERROR":
            skipped.append({"id": row["id"], "reason": "original-error"})
        elif any(r["args"] == row["args"] and r["expected"] == row["expected"] for r in usable):
            skipped.append({"id": row["id"], "reason": "equivalent-numeric-input"})
        else:
            usable.append(row)
    example, healthy, hidden = corpus.partition(usable, [outcomes[r["id"]]["original"] for r in usable])
    if not example or not healthy or not hidden:
        raise ValueError("insufficient disjoint rows")
    # Canonical JSON sorts object keys. Keep public inputs canonical in both
    # the agent and grader. Private dictionary inputs retain upstream iteration
    # order (the Python/95 reference stops examining keys after the second).
    for row in healthy + hidden:
        if any(isinstance(arg, dict) for arg in row["args"]):
            row["argument_key_order"] = [list(arg) if isinstance(arg, dict) else None for arg in row["args"]]
    source = hep.clean_source(task, hep.sources(task)[0]).decode()
    provenance = {
        "upstream_id": task["task_id"], "upstream_source_path": hep.PATH,
        "upstream_record_sha256": record_sha, "upstream_source_sha256": entry["source_digests"][0],
        "upstream_reference_sha256": entry["source_digests"][1], "upstream_cases_sha256": entry["case_digest"],
    }
    return corpus.write_task(root, task_id(task), entry["name"], split, source, hep.specification(task),
                             outcomes, license_data, example, healthy, hidden, skipped, len(rows), provenance)


def verify_lock(manifest):
    """The assignment and input lock is independent of the evaluator source hashes."""
    if manifest.get("dataset_id") == "quixbugs-python-json-v1" and "sources" not in manifest:
        if all(t["task_id"].startswith("quixbugs-") for t in manifest["tasks"]):
            return
    content = {k: v for k, v in manifest.items() if k not in {"dataset_sha256", "evaluator_sha256", "evaluator"}}
    if (manifest.get("dataset_id") != DATASET_ID or digest(content) != COHORT_SHA256
            or digest(manifest["evaluator"]) != manifest["evaluator_sha256"]):
        raise ValueError(f"cohort lock mismatch: {digest(content)}")


def audit_inventory(root, manifest):
    if manifest["dataset_id"] != DATASET_ID:
        return
    expected = {"corpus.json", "LICENSE", *hep.LICENSES}
    for task in manifest["tasks"]:
        expected.update((task["input_path"], task["contract_path"], task["oracle_path"],
                         task["workspace"] + "/solution.py", task["workspace"] + "/LICENSE"))
    expected.update(parent.as_posix() for name in tuple(expected) for parent in Path(name).parents
                    if parent != Path("."))
    actual = set()
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("linked corpus entry")
        actual.add(path.relative_to(root).as_posix())
    if actual != expected:
        raise ValueError("corpus inventory mismatch")
    for name, sha in {"LICENSE": corpus.LICENSE_SHA256, **hep.LICENSES}.items():
        hep.pinned(root / name, sha)


def materialize(checkout, cohort, output):
    """Keep every pilot assignment and add 100 new, independent held-out functions."""
    from .evaluate import audit_corpus

    output = Path(output).absolute()
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    notices, selected, excluded = hep.load(cohort)
    assignments = hep.split_assignments(selected)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".combined-") as staging:
        root = Path(staging) / "dataset"
        manifest = corpus.materialize(checkout, root)
        del manifest["dataset_sha256"]
        quixbugs = {key: manifest.pop(key) for key in (
            "dataset_id", "upstream_url", "upstream_commit", "upstream_legal_notes",
            "license_sha256", "baseline_sha256", "eligibility", "split_rule")}
        for name, data in notices.items():
            (root / name).write_bytes(data)
        license_data = b"\n".join(notices.values())
        tasks = manifest["tasks"]
        for task, rows, entry, record_sha in selected:
            tasks.append(build_task(root, task, rows, entry, record_sha, assignments[task["task_id"]], license_data))
        if len({t["function"] for t in tasks}) != 131 or len({t["snapshot_sha256"] for t in tasks}) != 131:
            raise ValueError("duplicate function or snapshot")
        manifest["dataset_id"] = DATASET_ID
        manifest["excluded_tasks"].extend(excluded)
        manifest["sources"] = {
            "quixbugs": quixbugs,
            "humanevalpack": {
                "upstream_url": hep.URL, "upstream_commit": hep.COMMIT, "upstream_sha256": hep.JSONL_SHA256,
                "license_sha256": hep.LICENSES, "baseline_sha256": hep.BASELINE_SHA256,
                "eligibility": "Incorrect-output functions with at least three distinct literal inputs, "
                               "including a PASS and a FAIL on original and all PASS on reference. "
                               "Keep first eligible entry point in upstream order. Exclude ERROR rows "
                               "and numerically equivalent input/output pairs.",
                "split_rule": "ascending SHA256 of canonical JSON [humanevalpack-split-v1,upstream_id], "
                              "positions 0:50 test, 50:100 hidden",
            },
        }
        manifest["dataset_sha256"] = digest(manifest)
        write_json(root / "corpus.json", manifest)
        audit_corpus(root, manifest["dataset_sha256"])
        root.rename(output)
    return manifest


def replay(checkout, cohort, root, runtime):
    """Independently rerun all graded inputs on materialized originals and upstream references."""
    from .evaluate import audit_corpus, check, load_manifest, load_oracle

    root = Path(root)
    manifest = load_manifest(root)
    if manifest["dataset_id"] != DATASET_ID or runtime.profile != manifest["evaluator"]["wasi_profile"]:
        raise ValueError("combined dataset and calibrated WASI runtime required")
    report = audit_corpus(root, manifest["dataset_sha256"])
    upstream = corpus.Upstream(checkout)
    _, selected, _ = hep.load(cohort)
    references = {task_id(t): hep.clean_source(t, hep.sources(t)[1]) for t, *_ in selected}
    checks = 0
    for task in manifest["tasks"]:
        key = task["task_id"]
        name = task["function"]
        original = (root / task["workspace"] / "solution.py").read_bytes()
        reference = references.get(key)
        if reference is None:
            reference = upstream.blob(f"correct_python_programs/{name}.py")
        oracle = load_oracle(root, task)
        for group in corpus.CHECK_GROUPS:
            for row in oracle[group]:
                observed = {"original": check(runtime, original, name, row),
                            "reference": check(runtime, reference, name, row)}
                if observed != oracle["baseline_observations"][row["id"]] or observed["reference"] != "PASS":
                    raise ValueError(f"baseline drift: {key} {row['id']} {observed}")
                checks += 1
    return {**report, "graded_rows": checks, "guest_invocations": checks * 2, "matches_frozen": True}
