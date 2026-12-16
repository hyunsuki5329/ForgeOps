"""Run ForgeOps' required test groups from the checkout root."""

from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Sequence, TextIO
import xml.etree.ElementTree as ET


REQUIRED_GROUPS = (
    "benchmark", "benchmark_corpus", "benchmark_review", "benchmark_trials", "evaluation_contract",
    "contract_bridge", "evidence_contract", "foundation_conformance",
    "interface_contract", "lifecycle_trace", "local_vertical", "patch_verification",
    "phase_exit", "phase1_safety", "policy_contract", "replay_contract",
    "sandbox_security", "secret_artifact_security", "snapshot_context", "state_contract",
)


def run_checks(root: Path, required: Sequence[str], output: TextIO) -> int:
    tests = root / "tests"
    missing = [group for group in required if not (tests / group).is_dir()]
    if missing:
        print("missing: " + ", ".join(missing), file=output)
        return 1
    targets = set(required)
    for file in tests.rglob("test_*.py"):
        targets.add(file.relative_to(tests).parts[0])
    if not targets:
        print("empty: tests", file=output)
        return 1
    failures = 0
    with tempfile.TemporaryDirectory(prefix="forgeops-check-") as tmp:
        for idx, group in enumerate(sorted(targets)):
            report = Path(tmp) / f"{idx}.xml"
            cmd = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                   "--import-mode=importlib", "--junitxml", str(report), str(tests / group)]
            result = subprocess.run(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                cases = ET.parse(report).findall(".//testcase")
            except (OSError, ET.ParseError):
                cases = []
            if not cases or result.returncode == 5:
                print(f"empty: {group}", file=output)
            else:
                print(f"{group}: {len(cases)} collected", file=output, flush=True)
            if result.returncode or not cases:
                failures += 1
                print(result.stdout.decode(errors="replace").strip(), file=output)
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(run_checks(Path(__file__).resolve().parents[1], REQUIRED_GROUPS, sys.stdout))
