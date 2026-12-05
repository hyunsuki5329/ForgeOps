"""Build and verify the public issue-1358 evidence package for VG-024."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from tools.lifecycle_trace.model import atomic_write_bytes, atomic_write_json, canonical_hash
from tools.secret_artifact_security.verify import SecretArtifactError, TEST_MARKER, validate_public_projection
from .comparison import ci_summary
from .demo import BASE, CI_EVIDENCE, FIXTURES, PATHS, comparison_succeeded
from .verdict import compare_checks


ROOT = FIXTURES.parents[1]
PROFILE = "forgeops-public-safe-package"
COMMANDS = ("package-integrity", "redaction-license-scan")
PROVENANCE_FILES = ("contracts/forgeops-lifecycle-trace/1.0/schema.json", "tools/patch_verification/container.py",
                    "tools/patch_verification/workspace.py", "tools/patch_verification/verdict.py",
                    "tools/patch_verification/unittest_worker.py", "tools/patch_verification/__main__.py",
                    "tools/patch_verification/live_ci.py", "tools/patch_verification/comparison.py",
                    "tools/patch_verification/portfolio.py")
UPSTREAM_LICENSE = "09f1c8c9e941af3e584d59641ea9b87d83c0cb0fd007eb5ef391a7e2643c1a46"
UNSAFE = re.compile(r"(?:(?<![\w])[A-Za-z]:[\\/]|/(?:home|Users|tmp|private|var/run)/|"
                    r"\b(?:tenant_id|approval_nonce|approval_token|raw_log)\b|-----BEGIN .*PRIVATE KEY)")


class PortfolioError(ValueError):
    pass


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def sha(content):
    return hashlib.sha256(content).hexdigest()


def index_files(files):
    return encoded({name: sha(content) for name, content in sorted(files.items())})


def scan_text(name, data):
    try:
        text = data.decode("utf-8")
        if UNSAFE.search(text):
            raise PortfolioError("PUBLIC_SURFACE_UNSAFE")
        if name.endswith(".json"):
            validate_public_projection(json.loads(text), (TEST_MARKER,))
        else:
            for line in text.splitlines():
                validate_public_projection(line, (TEST_MARKER,))
    except (UnicodeError, json.JSONDecodeError, SecretArtifactError) as error:
        raise PortfolioError("PUBLIC_SURFACE_UNSAFE") from error


def static_payload():
    return {"README.md": (FIXTURES / "README.md").read_bytes().replace(b"\r\n", b"\n"),
            "LICENSE": (ROOT / "LICENSE").read_bytes().replace(b"\r\n", b"\n"),
            "LICENSE.upstream": (FIXTURES / "LICENSE.upstream").read_bytes(),
            **{"patches/" + key + ".patch": (FIXTURES / (key + ".patch")).read_bytes() for key in PATHS}}


def validate_files(files):
    static = static_payload()
    expected = set(static) | {"index.json", "metrics.json", "provenance.json",
                              *("traces/" + key + ".json" for key in PATHS)}
    if set(files) != expected or any(len(data) > 65536 for data in files.values()):
        raise PortfolioError("PACKAGE_CONTENT_INVALID")
    index = index_files({k: v for k, v in files.items() if k != "index.json"})
    if index != files["index.json"]:
        raise PortfolioError("PACKAGE_INDEX_MISMATCH")
    if (any(files[name] != expected_data for name, expected_data in static.items())
            or sha(files["LICENSE.upstream"]) != UPSTREAM_LICENSE
            or not files["LICENSE"].startswith(b"MIT License\n")):
        raise PortfolioError("LICENSE_OR_FIXTURE_MISMATCH")
    for name, data in files.items():
        scan_text(name, data)


def _project_case(directory, variant, row, ci_rows):
    record = json.loads((directory / "result.json").read_bytes())
    trace = json.loads((directory / "trace.json").read_bytes())
    manifest_hash = trace.pop("manifest_hash")
    patch = (FIXTURES / (variant + ".patch")).read_bytes()
    if (canonical_hash(trace) != manifest_hash or record["trace_hash"] != manifest_hash
            or (directory / "last.diff").read_bytes() != patch or record["patch_sha256"] != sha(patch)
            or record["base"] != BASE or trace["terminal"]["reason"] !=
            ("SUCCESS" if record["status"] == "PASSED" else record["status"])):
        raise PortfolioError("CASE_IDENTITY_MISMATCH")
    ci = ci_summary(ci_rows, variant, BASE, record["changed_tree"], sha(patch))
    if (record["status"], record["reason"], ci) != (row["status"], row["reason"], row["upstream_ci"]):
        raise PortfolioError("OBSERVATION_MISMATCH")
    if (record["paid_calls"] != 0 or any(record["budget"]["usage"][k] for k in ("repair_attempts", "cost_microunits"))
            or record["cleanup"]["git_workspace"] != "REMOVED"):
        raise PortfolioError("UNEXPECTED_EFFECT")
    runs = {c["check"]: c["cases"] for c in record["checks"]}
    if variant == "weakened":
        if runs or record.get("path") != "tests/test_recipes.py":
            raise PortfolioError("PROTECTED_TEST_EVIDENCE_INVALID")
    elif (compare_checks(runs)["status"] != "PASSED"
          or list(runs) != ["existing_before", "existing_after", "regression_before", "regression_after"]
          or any(c["reason"] != "CHECK_EXECUTED" or c["cleanup"] != "REMOVED" for c in record["checks"])):
        raise PortfolioError("CHECK_EVIDENCE_INVALID")
    evidence = [{"check": k, "outcomes": dict(Counter(cases.values()))} for k, cases in runs.items()]
    if trace["cleanup"] != {"git_workspace": "REMOVED", "runtime_checks": ["REMOVED"] * len(runs)}:
        raise PortfolioError("CLEANUP_EVIDENCE_INVALID")
    return {"patch": variant, "patch_sha256": sha(patch), "base": BASE, "tree": record["changed_tree"],
            "status": record["status"], "reason": record["reason"], "manifest_hash": manifest_hash,
            "checks": evidence, "transitions": dict(Counter(record.get("transitions", {}).values())),
            "cleanup": trace["cleanup"], "elapsed_ms": record["budget"]["elapsed_ms"],
            "upstream_ci": ci, "live_ci": row["live_ci"], "profile": record["profile"],
            "paid_calls": record["paid_calls"], "cost_microunits": record["budget"]["usage"]["cost_microunits"]}


def build_files(source: Path):
    comparison = json.loads((source / "comparison.json").read_bytes())
    rows = comparison["results"]
    if comparison["base"] != BASE or not comparison_succeeded(rows):
        raise PortfolioError("COMPARISON_INCOMPLETE")
    ci_rows = json.loads(CI_EVIDENCE.read_bytes())["jobs"]
    traces = [_project_case(source / row["patch"], row["patch"], row, ci_rows) for row in rows]
    files = static_payload()
    for trace in traces:
        files["traces/" + trace["patch"] + ".json"] = encoded(trace)
    existing = [t["checks"][0]["outcomes"]["PASS"] for t in traces if t["checks"]]
    files["metrics.json"] = encoded({
        "scheduled_runs": 3, "accepted_patches": sum(t["status"] == "PASSED" for t in traces),
        "expected_decisions_observed": 3, "baseline_passing_test_observations": sum(existing),
        "regressions_among_baseline_passing_tests": 0, "recovery_attempts": 0, "recovery_success_rate": None,
        "cleanup_failures": 0, "paid_calls": sum(t["paid_calls"] for t in traces),
        "cost_microunits": sum(t["cost_microunits"] for t in traces),
        "elapsed_ms_by_patch": {t["patch"]: t["elapsed_ms"] for t in traces}})
    producers = comparison["producer"]
    if (set(producers) not in ({"commit"}, {"commit", "run_id", "attempt"})
            or not re.fullmatch(r"[a-f0-9]{40}", producers["commit"])
            or any(not str(producers[k]).isdecimal() for k in producers.keys() - {"commit"})):
        raise PortfolioError("SOURCE_IDENTITY_INVALID")
    refs = {}
    for path in PROVENANCE_FILES:
        commit = producers["commit"]
        blob = subprocess.check_output(["git", "-C", ROOT, "show", commit + ":" + path])
        refs[path] = {"commit": commit, "sha256": sha(blob)}
    files["provenance.json"] = encoded({"package_source": producers["commit"], "producer": producers, "upstream_base": BASE,
                                        "upstream_issue": comparison["issue"], "image": comparison["verifier_image"],
                                        "profile_id": PROFILE, "commands": list(COMMANDS), "sources": refs,
                                        "licenses": {"ForgeOps": "MIT", "more-itertools": "MIT"},
                                        "upstream_ci_evidence_sha256": sha(CI_EVIDENCE.read_bytes())})
    files["index.json"] = index_files(files)
    validate_files(files)
    return files


def archive(files):
    output = io.BytesIO()
    with ZipFile(output, "w") as handle:
        for name, data in sorted(files.items()):
            member = ZipInfo(name)
            member.compress_type = ZIP_DEFLATED
            handle.writestr(member, data)
    return output.getvalue()


def verify(source, package, command):
    expected = build_files(source)
    blob = package.read_bytes()
    if len(blob) > 262144:
        raise PortfolioError("PACKAGE_TOO_LARGE")
    with ZipFile(io.BytesIO(blob)) as handle:
        members = handle.infolist()
        if len(members) != len(expected) or any(m.filename not in expected or m.file_size > 65536 for m in members):
            raise PortfolioError("PACKAGE_CONTENT_INVALID")
        files = {m.filename: handle.read(m) for m in members}
    validate_files(files)
    if files != expected:
        raise PortfolioError("EVIDENCE_CONTENT_MISMATCH")
    return {"gate_id": "VG-024", "profile_id": PROFILE, "command_id": command, "status": "PASSED",
            "evidence_tier": "E2", "files": len(files), "patches": len(PATHS), "license_files": 2,
            "package_sha256": sha(blob), "index_sha256": sha(files["index.json"]),
            "observed_at": datetime.now(timezone.utc).isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", *COMMANDS))
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--result", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            atomic_write_bytes(args.package, archive(build_files(args.inputs)))
        else:
            result = verify(args.inputs, args.package, args.command)
            if args.result:
                atomic_write_json(args.result, result)
            print(json.dumps(result))
        return 0
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
