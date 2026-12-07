import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

from tools.patch_verification.local_diff import LocalPatchError, prepare_patch


class VerificationInputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q", "--template=")
        self.git("config", "core.autocrlf", "false")
        (self.repo / "tests").mkdir()
        self.write("pkg.py", "value = 1")
        self.write("tests/test_existing.py", "assert 2 > 1")
        self.git("add", ".")
        self.git("-c", "user.name=ForgeOps", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").decode().strip()

    def write(self, name, text):
        (self.repo / name).write_bytes((text + "\n").encode())

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args])

    def inputs(self, *paths):
        from tools.patch_verification.workspace import verification_inputs
        self.git("add", "--", *paths)
        diff = self.git("diff", "--cached", "--binary")
        with prepare_patch(self.repo, self.base, diff, paths) as prepared:
            return verification_inputs(prepared, "tests")

    def test_both_snapshots_and_independent_regression_have_the_exact_git_bytes(self):
        self.write("pkg.py", "value = 2")
        self.write("tests/test_issue.py", "assert 2 == 2")
        inputs = self.inputs("pkg.py", "tests/test_issue.py")
        self.assertEqual(b"value = 1\n", inputs.baseline["pkg.py"].content)
        self.assertEqual(b"value = 2\n", inputs.changed["pkg.py"].content)
        self.assertEqual(inputs.changed["tests/test_existing.py"], inputs.baseline["tests/test_existing.py"])
        self.assertNotIn("tests/test_issue.py", inputs.changed)
        self.assertEqual(["tests/test_issue.py"], list(inputs.regressions))
        self.assertEqual(b"assert 2 == 2\n", inputs.regressions["tests/test_issue.py"].content)

    def test_original_test_remains_protected_even_if_user_allows_patch_path(self):
        self.write("tests/test_existing.py", "assert True")
        with self.assertRaises(LocalPatchError) as caught:
            self.inputs("tests/test_existing.py")
        self.assertEqual(("PROTECTED_TEST_CHANGED", "tests/test_existing.py"),
                         (caught.exception.code, caught.exception.path))

    def test_external_expectations_are_checked_against_full_tree_when_repo_is_a_subdirectory(self):
        from tools.patch_verification.__main__ import _oracle
        from tools.patch_verification.workspace import VerificationInputs
        self.write("expected.json", "{}")
        with self.assertRaises(LocalPatchError) as caught:
            _oracle(self.repo / "tests", self.repo / "expected.json", VerificationInputs({}, {}, {}))
        self.assertEqual("ORACLE_MUST_BE_OUTSIDE_WORKTREE", caught.exception.code)

    def test_work_requires_the_main_approval_for_this_run_and_exact_tree(self):
        from dataclasses import replace
        from tools.patch_verification.roles import PatchRun, propose
        self.write("pkg.py", "value = 7")
        diff = self.git("diff")
        with prepare_patch(self.repo, self.base, diff, ["pkg.py"]) as prepared:
            run = PatchRun(self.base, ["pkg.py"], "python-unittest", "tests")
            other = PatchRun(self.base, ["pkg.py"], "python-unittest", "tests")
            candidate = propose(prepared)
            with self.assertRaises(LocalPatchError):
                run.approve(replace(candidate, paths=("unlisted.py",)), prepared, diff)
            approved = run.approve(candidate, prepared, diff)
            with self.assertRaises(LocalPatchError):
                other.begin_work(approved, prepared)
            with self.assertRaises(LocalPatchError):
                run.begin_work(approved, replace(prepared, changed_tree=prepared.base_tree))
            run.begin_work(approved, prepared)
            with self.assertRaises(LocalPatchError):
                run.begin_work(approved, prepared)

    def test_main_cannot_accept_a_pass_claim_without_measured_checks(self):
        from tools.patch_verification.roles import accept_pass
        report = {"status": "PASSED", "reason": "REGRESSION_DEMONSTRATED", "checks": [],
                  "cleanup": {"git_workspace": "REMOVED"}}
        with self.assertRaises(LocalPatchError) as caught:
            accept_pass(report, None)
        self.assertEqual("WORK_EVIDENCE_INCOMPLETE", caught.exception.code)

    def test_new_test_support_code_cannot_change_baseline_discovery(self):
        self.write("tests/__init__.py", "value = 3")
        with self.assertRaises(LocalPatchError) as caught:
            self.inputs("tests/__init__.py")
        self.assertEqual("TEST_SUPPORT_CHANGED", caught.exception.code)

    def test_executable_mode_only_change_reaches_read_only_archive(self):
        from io import BytesIO
        import tarfile
        from tools.patch_verification.container import _archive
        from tools.patch_verification.workspace import verification_inputs
        self.git("update-index", "--chmod=+x", "pkg.py")
        diff = self.git("diff", "--cached", "--binary")
        with prepare_patch(self.repo, self.base, diff, ["pkg.py"]) as prepared:
            inputs = verification_inputs(prepared, "tests")
        for snapshot, mode in [(inputs.baseline, 0o444), (inputs.changed, 0o555)]:
            with self.subTest(mode=mode), tarfile.open(fileobj=BytesIO(_archive(snapshot))) as archive:
                self.assertEqual(mode, archive.getmember("pkg.py").mode)

    def test_baseline_oracle_is_kept_out_of_both_candidate_execution_volumes(self):
        self.write("forgeops-oracle.json", '{"expected":"held by the operator"}')
        self.git("add", "forgeops-oracle.json")
        self.git("-c", "user.name=ForgeOps", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "approved expectations")
        self.base = self.git("rev-parse", "HEAD").decode().strip()
        self.write("pkg.py", "value = 9")
        inputs = self.inputs("pkg.py")
        self.assertNotIn("forgeops-oracle.json", inputs.baseline)
        self.assertNotIn("forgeops-oracle.json", inputs.changed)
        self.assertEqual(b'{"expected":"held by the operator"}\n', inputs.oracle_policy)

    def test_cli_keeps_rejected_diff_and_reason_in_a_reopenable_run(self):
        self.write("tests/test_existing.py", "assert True")
        diff = self.git("diff", "--binary")
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            patch = parent / "candidate.diff"
            patch.write_bytes(diff)
            output = parent / "run"
            cli = [sys.executable, "-B", "-m", "tools.patch_verification"]
            result = subprocess.run([*cli, "verify", "--repo", str(self.repo), "--base", self.base,
                                     "--patch", str(patch), "--allow", "tests/test_existing.py",
                                     "--output", str(output)], capture_output=True)
            self.assertEqual(1, result.returncode, result.stderr)
            shown = subprocess.check_output([*cli, "show", str(output)])
            report = json.loads(shown)
            self.assertEqual("POLICY_BLOCKED", report["status"])
            self.assertEqual("PROTECTED_TEST_CHANGED", report["reason"])
            self.assertEqual("tests/test_existing.py", report["path"])
            self.assertEqual("REMOVED", report["cleanup"]["git_workspace"])
            self.assertEqual(diff, (output / report["last_diff"]).read_bytes())
            self.assertEqual(hashlib.sha256(diff).hexdigest(), report["patch_sha256"])
            self.assertEqual([], report["checks"])
            self.assertEqual("REVIEW_PATCH", report["next_action"])
            trace = json.loads((output / "trace.json").read_bytes())
            self.assertEqual("POLICY_BLOCKED", trace["terminal"]["reason"])
            self.assertEqual("REMOVED", trace["cleanup"]["git_workspace"])
            html = (output / "view.html").read_text(encoding="utf-8")
            self.assertIn("PROTECTED_TEST_CHANGED", html)
            self.assertIn('href="last.diff"', html)
            self.assertIn("tests/test_existing.py", html)
            events = trace["events"]
            roles = [(e["actor"], e["code"]) for e in events]
            self.assertEqual([("MAIN", "TASK_ACCEPTED"), ("PART", "CANDIDATE_PROPOSED"),
                              ("MAIN", "CANDIDATE_APPROVED"), ("WORK", "WORK_STARTED"),
                              ("WORK", "WORK_RESULT_RECORDED"), ("SYSTEM", "CLEANUP_VERIFIED"),
                              ("MAIN", "DECISION_RECORDED")], roles)
            audit = report["handoffs"]
            for event in events:
                record = audit[event["evidence_refs"][0]]
                self.assertEqual(event["observed_at"], record["observed_at"])
            self.assertEqual(trace["identities"], report["identities"])
            approval = audit["EVID-APPROVAL"]["facts"]
            self.assertEqual((self.base, report["patch_sha256"], ["tests/test_existing.py"]),
                             (approval["base"], approval["patch_sha256"], approval["paths"]))
            self.assertEqual(approval, audit["EVID-WORK-START"]["facts"])
            self.assertEqual("POLICY_BLOCKED", audit["EVID-DECISION"]["facts"]["status"])

    def test_cancelled_command_keeps_last_diff_and_actual_runtime_cleanup(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.patch_verification.__main__ import verify
        self.write("pkg.py", "value = 9")
        diff = self.git("diff", "--binary")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            candidate = root / "fix.diff"
            candidate.write_bytes(diff)
            for cleanup in ("REMOVED", "CLEANUP_UNCONFIRMED"):
                with self.subTest(cleanup=cleanup):
                    output = root / cleanup
                    args = SimpleNamespace(repo=self.repo, base=self.base, patch=candidate,
                                           allow=["pkg.py"], output=output, test_dir="tests",
                                           oracle=None, profile="python-unittest", max_repairs=0, max_cost_microunits=0)
                    observation = {"reason": "USER_CANCELLED", "cases": {}, "cleanup": cleanup}
                    if cleanup == "CLEANUP_UNCONFIRMED":
                        observation["cleanup_resource"] = "forgeops-test-residue"
                    with patch("tools.patch_verification.__main__.run_suite", return_value=observation) as run:
                        self.assertEqual(130, verify(args))
                    run.assert_called_once()
                    report = json.loads((output / "result.json").read_bytes())
                    self.assertEqual(("CANCELLED", "USER_CANCELLED", "STOP"),
                                     (report["status"], report["reason"], report["next_action"]))
                    self.assertEqual(diff, (output / "last.diff").read_bytes())
                    self.assertEqual("RUN_CANCELLED", report["budget"]["stop_reason"])
                    self.assertEqual("REMOVED", report["cleanup"]["git_workspace"])
                    self.assertEqual(cleanup, report["checks"][0]["cleanup"])
                    trace = json.loads((output / "trace.json").read_bytes())
                    self.assertEqual("USER_CANCELLED", trace["terminal"]["reason"])
                    self.assertIn("RUN_CANCELLED", [event["code"] for event in trace["events"]])
                    self.assertEqual("CLEANUP_FAILED" if cleanup == "CLEANUP_UNCONFIRMED" else "CLEANUP_VERIFIED",
                                     trace["events"][-2]["code"])
                    if cleanup == "CLEANUP_UNCONFIRMED":
                        self.assertIn("forgeops-test-residue", (output / "view.html").read_text(encoding="utf-8"))
