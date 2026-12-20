"""Offline materialization, calibration, integrity checks, and isolated grading."""
import argparse
import json
from pathlib import Path

from .corpus import FROZEN, calibrate, digest, materialize
from .evaluate import PodmanRuntime, audit_corpus, evaluate_candidate
from .wasi import WasiRuntime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("materialize", help="create a new sealed dataset directory")
    create.add_argument("--checkout", required=True, type=Path)
    create.add_argument("--output", required=True, type=Path)
    combined = sub.add_parser("combined", help="create the locked two-source dataset")
    replay = sub.add_parser("replay-combined", help="verify all graded original/reference observations in WASI")
    for command in (combined, replay):
        command.add_argument("--checkout", required=True, type=Path)
        command.add_argument("--cohort", required=True, type=Path)
    combined.add_argument("--output", required=True, type=Path)
    replay.add_argument("--corpus", required=True, type=Path)
    replay.add_argument("--wasi-archive", required=True, type=Path)
    audit = sub.add_parser("verify", help="verify dataset and workspace digests")
    audit.add_argument("--corpus", required=True, type=Path)
    audit.add_argument("--expected-digest")
    calibration = sub.add_parser("calibrate", help="recheck the committed baseline using pinned originals/references")
    calibration.add_argument("--checkout", required=True, type=Path)
    calibration.add_argument("--wasi-archive", required=True, type=Path)
    grade = sub.add_parser("evaluate", help="grade candidate source in isolation")
    grade.add_argument("--corpus", required=True, type=Path)
    grade.add_argument("--task-id", required=True)
    grade.add_argument("--candidate", required=True, type=Path)
    backend = grade.add_mutually_exclusive_group(required=True)
    backend.add_argument("--wasi-archive", type=Path)
    backend.add_argument("--podman", action="store_true")
    args = parser.parse_args()
    if args.action == "materialize":
        result = materialize(args.checkout, args.output)
        print(json.dumps({"dataset_sha256": result["dataset_sha256"], "tasks": len(result["tasks"])}))
    elif args.action == "combined":
        from .combined import materialize as materialize_combined
        result = materialize_combined(args.checkout, args.cohort, args.output)
        print(json.dumps({"dataset_sha256": result["dataset_sha256"], "tasks": len(result["tasks"])}))
    elif args.action == "replay-combined":
        from .combined import replay
        runtime = WasiRuntime(args.wasi_archive)
        try:
            print(json.dumps(replay(args.checkout, args.cohort, args.corpus, runtime)))
        finally:
            runtime.close()
    elif args.action == "verify":
        print(json.dumps(audit_corpus(args.corpus, args.expected_digest)))
    elif args.action == "calibrate":
        runtime = WasiRuntime(args.wasi_archive)
        try:
            result = calibrate(args.checkout, runtime)
        finally:
            runtime.close()
        frozen = json.loads(FROZEN.read_bytes())
        print(json.dumps({"calibration_sha256": digest(result), "matches_frozen": result == frozen}))
        return int(result != frozen)
    else:
        runtime = PodmanRuntime() if args.podman else WasiRuntime(args.wasi_archive)
        try:
            result = evaluate_candidate(args.corpus, args.task_id, args.candidate.read_bytes(), runtime)
        finally:
            if isinstance(runtime, WasiRuntime):
                runtime.close()
        print(json.dumps(result, sort_keys=True))
        return 2 if result["status"] == "INFRA_FAILURE" else int(not result["task_success"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
