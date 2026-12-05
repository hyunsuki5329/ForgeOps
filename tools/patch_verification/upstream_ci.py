"""Replay the pinned issue's upstream CI commands in a dedicated GitHub runner."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile

from tools.lifecycle_trace.model import atomic_write_json
from .demo import BASE, FIXTURES, PATHS, UPSTREAM


VERSIONS = ("3.11", "3.12", "3.13", "3.14", "3.15", "pypy-3.11")
WORKFLOW = ".github/workflows/python-app.yml"


def run_variant(variant: str, version: str, output: Path) -> int:
    patch = FIXTURES / (variant + ".patch")
    commands = [["make", "coverage"]]
    if version == "3.11":
        commands.extend([["make", "requirements", "check"], ["make", "docs"], ["make", "package"]])
    with tempfile.TemporaryDirectory(prefix="forgeops-ci-") as tmp:
        def git(*args):
            return subprocess.check_output(["git", "-C", tmp, *args])
        git("init", "-q", "--template=")
        git("fetch", "-q", "--no-tags", "--depth=1", UPSTREAM, BASE)
        git("-c", "core.autocrlf=false", "checkout", "--quiet", "--detach", BASE)
        git("apply", "--index", "--", str(patch))
        tree = git("write-tree").decode().strip()
        checks = []
        passed = True
        for cmd in commands:
            code = None
            if passed:
                print("$ " + " ".join(cmd), flush=True)
                env = dict(os.environ)
                if cmd == ["make", "coverage"]:
                    env["COVERAGE_CORE"] = "sysmon"
                code = subprocess.run(cmd, cwd=tmp, env=env).returncode
                passed = code == 0
            checks.append({"command": " ".join(cmd), "exit_code": code})
        workflow = git("show", BASE + ":" + WORKFLOW)
    row = {"patch": variant, "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest(),
           "base": BASE, "tree": tree, "matrix_python": version, "python": platform.python_version(),
           "implementation": platform.python_implementation(), "workflow_sha256": hashlib.sha256(workflow).hexdigest(),
           "workflow_source": UPSTREAM.removesuffix(".git") + "/blob/" + BASE + "/" + WORKFLOW,
           "run_id": os.environ.get("GITHUB_RUN_ID"), "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
           "forgeops_commit": os.environ.get("GITHUB_SHA"), "checks": checks, "passed": passed}
    atomic_write_json(output, row)
    print(json.dumps(row, sort_keys=True), flush=True)
    return int(not passed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patch", choices=tuple(PATHS), required=True)
    parser.add_argument("--python", choices=VERSIONS, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(run_variant(args.patch, args.python, args.output))
