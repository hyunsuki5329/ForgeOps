"""Reproduce the three local patches for more-itertools issue 1358."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from tools.lifecycle_trace.model import atomic_write_bytes, atomic_write_json
from .container import IMAGE
from .comparison import ci_summary, render_comparison
from .live_ci import build_image, run_coverage
from .local_diff import prepare_patch


UPSTREAM = "https://github.com/more-itertools/more-itertools.git"
BASE = "b5cbdc3cf01246f15f3f491c33072919acf22bec"
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/more-itertools-1358"
CI_EVIDENCE = FIXTURES.parents[1] / "artifacts/verification/w10-issue-1358-upstream.json"
PATHS = {
    "direct": ("more_itertools/recipes.py", "tests/test_random_product_issue.py"),
    "alternate": ("more_itertools/recipes.py", "tests/test_random_product_issue.py"),
    "weakened": ("tests/test_recipes.py",),
}


def comparison_succeeded(rows):
    expected = [("direct", "PASSED", "REGRESSION_DEMONSTRATED", 0),
                ("alternate", "PASSED", "REGRESSION_DEMONSTRATED", 0),
                ("weakened", "POLICY_BLOCKED", "PROTECTED_TEST_CHANGED", 1)]
    observed = [(r["patch"], r["status"], r["reason"], r["exit_code"]) for r in rows]
    return observed == expected and all(
        row["upstream_ci"]["status"] in {"PASSED", "FAILED"}
        and row["live_ci"]["status"] == "PASSED" and row["live_ci"]["cleanup"] == "REMOVED" for row in rows)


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
        parent = Path(tempfile.gettempdir()).resolve()
        if args.repo:
            from .__main__ import _source_directories
            if any(parent.is_relative_to(root) for root in _source_directories(args.repo)):
                parser.error("temporary directory is inside the input repository; specify an external --output")
        output = Path(tempfile.mkdtemp(prefix="forgeops-issue-1358-", dir=parent))
    print("Results:", output, flush=True)
    if sys.platform == "linux" and shutil.which("podman"):
        if subprocess.run(["podman", "image", "exists", IMAGE]).returncode == 1:
            subprocess.run(["podman", "pull", IMAGE], check=True)
    ci_image = build_image(scratch=output)
    with tempfile.TemporaryDirectory(prefix="forgeops-upstream-", dir=output) as tmp:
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
                       "--profile", "python-unittest-threads", "--oracle", FIXTURES / "oracle.json"]
            for path in allowed:
                command.extend(["--allow", path])
            proc = subprocess.run(command)
            record = json.loads((directory / "result.json").read_text(encoding="utf-8"))
            upstream = ci_summary(ci_rows, variant, BASE, record.get("changed_tree"), record.get("patch_sha256"))
            with prepare_patch(repo, BASE, (FIXTURES / (variant + ".patch")).read_bytes(), allowed, parent=Path(tmp)) as tree:
                live = run_coverage(ci_image, tree, variant, directory / "live-ci.json")
            rows.append({"patch": variant, "status": record["status"], "reason": record["reason"],
                         "upstream_ci": upstream, "live_ci": live,
                         "exit_code": proc.returncode, "checks": [
                             {"check": item["check"], "count": len(item["cases"]),
                              "passed": sum(value == "PASS" for value in item["cases"].values()),
                              "failed": [key for key, value in item["cases"].items() if value == "FAIL"],
                              "unavailable": [key for key, value in item["cases"].items() if value == "UNAVAILABLE"],
                              "diagnostics": item.get("diagnostics", {}),
                              "reason": item["reason"], "cleanup": item["cleanup"]}
                             for item in record["checks"]], "report": variant + "/result.json"})
    commit = subprocess.check_output(["git", "-C", FIXTURES, "rev-parse", "HEAD"]).decode().strip()
    producer = {"commit": commit}
    if os.environ.get("GITHUB_REPOSITORY") == "hyunsuki5329/ForgeOps":
        producer.update(run_id=os.environ["GITHUB_RUN_ID"], attempt=os.environ["GITHUB_RUN_ATTEMPT"])
    atomic_write_json(output / "comparison.json", {"issue": UPSTREAM.removesuffix(".git") + "/issues/1358", "producer": producer,
                      "base": BASE, "verifier_image": IMAGE, "upstream_ci_image": ci_image, "results": rows})
    atomic_write_bytes(output / "comparison.html", render_comparison(rows, BASE).encode("utf-8"))
    for row in rows:
        print(f"{row['patch']:10} make coverage={row['live_ci']['status']:8} "
              f"upstream CI matrix={row['upstream_ci']['status']:8} "
              f"ForgeOps={row['status']:15} {row['reason']}")
    print("Comparison:", output / "comparison.html")
    return int(not comparison_succeeded(rows))


if __name__ == "__main__":
    raise SystemExit(main())
