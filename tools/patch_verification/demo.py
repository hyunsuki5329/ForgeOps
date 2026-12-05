"""Reproduce the three local patches for more-itertools issue 1358."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from tools.lifecycle_trace.model import atomic_write_json
from .container import IMAGE
from .comparison import ci_summary


UPSTREAM = "https://github.com/more-itertools/more-itertools.git"
BASE = "b5cbdc3cf01246f15f3f491c33072919acf22bec"
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/more-itertools-1358"
CI_EVIDENCE = FIXTURES.parents[1] / "artifacts/verification/w10-issue-1358-upstream.json"
PATHS = {
    "direct": ("more_itertools/recipes.py", "tests/test_random_product_issue.py"),
    "alternate": ("more_itertools/recipes.py", "tests/test_random_product_issue.py"),
    "weakened": ("tests/test_recipes.py",),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, help="existing upstream clone containing the base commit")
    parser.add_argument("--output", type=Path, help="new directory for the three results")
    args = parser.parse_args()
    ci_rows = json.loads(CI_EVIDENCE.read_text(encoding="utf-8"))["jobs"] if CI_EVIDENCE.exists() else []
    if args.output:
        if args.repo:
            from .__main__ import _output_directory
            output = _output_directory(args.repo, args.output)
        else:
            output = args.output.resolve()
            output.mkdir(mode=0o700)
    else:
        output = Path(tempfile.mkdtemp(prefix="forgeops-issue-1358-"))
    print("Results:", output, flush=True)
    if sys.platform == "linux" and shutil.which("podman"):
        if subprocess.run(["podman", "image", "exists", IMAGE]).returncode == 1:
            subprocess.run(["podman", "pull", IMAGE], check=True)
    with tempfile.TemporaryDirectory(prefix="forgeops-upstream-") as tmp:
        repo = args.repo
        if repo is None:
            repo = Path(tmp) / "source.git"
            subprocess.run(["git", "init", "--bare", "--quiet", "--template=", repo], check=True)
            subprocess.run(["git", "-C", repo, "fetch", "--quiet", "--no-tags",
                            "--depth=1", UPSTREAM, BASE], check=True)
        rows = []
        for variant, allowed in PATHS.items():
            directory = output / variant
            command = [sys.executable, "-B", "-m", "tools.patch_verification", "verify",
                       "--repo", repo, "--base", BASE, "--patch", FIXTURES / (variant + ".patch"),
                       "--output", directory, "--max-repairs", "0", "--max-cost-microunits", "0",
                       "--profile", "python-unittest-threads"]
            for path in allowed:
                command.extend(["--allow", path])
            proc = subprocess.run(command)
            record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
            upstream = ci_summary(ci_rows, variant, BASE, record.get("changed_tree"), record.get("patch_sha256"))
            rows.append({"patch": variant, "status": record["status"], "reason": record["reason"],
                         "upstream_ci": upstream,
                         "exit_code": proc.returncode, "checks": [
                             {"check": item["check"], "count": len(item["cases"]),
                              "failed": [key for key, value in item["cases"].items() if value == "FAIL"],
                              "unavailable": [key for key, value in item["cases"].items() if value == "UNAVAILABLE"],
                              "diagnostics": item.get("diagnostics", {}),
                              "reason": item["reason"], "cleanup": item["cleanup"]}
                             for item in record["checks"]], "report": variant + "/result.json"})
    atomic_write_json(output / "comparison.json", {"issue": UPSTREAM.removesuffix(".git") + "/issues/1358",
                      "base": BASE, "verifier_image": IMAGE, "results": rows})
    for row in rows:
        print(f"{row['patch']:10} upstream CI={row['upstream_ci']['status']:8} "
              f"ForgeOps={row['status']:15} {row['reason']}  {row['checks']}")
    expected = [("PASSED", "REGRESSION_DEMONSTRATED", 0), ("PASSED", "REGRESSION_DEMONSTRATED", 0),
                ("POLICY_BLOCKED", "PROTECTED_TEST_CHANGED", 1)]
    observed = [(r["status"], r["reason"], r["exit_code"]) for r in rows]
    return int(observed != expected or any(r["upstream_ci"]["status"] == "NOT_RUN" for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
