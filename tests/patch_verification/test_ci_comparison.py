import unittest


class CiComparisonTests(unittest.TestCase):
    def test_missing_version_and_different_patch_never_count_as_complete(self):
        from tools.patch_verification.comparison import ci_summary
        example = {"patch": "direct", "matrix_python": "3.12", "patch_sha256": "a" * 64,
                   "base": "b" * 40, "tree": "c" * 40, "checks": [{"command": "make coverage", "exit_code": 0}]}
        for observed in ([], [example], [dict(example, patch_sha256="d" * 64)]):
            with self.subTest(rows=len(observed)):
                result = ci_summary(observed, "direct", "b" * 40, "c" * 40, "a" * 64)
                self.assertEqual("NOT_RUN", result["status"])

    def test_every_matrix_job_and_command_is_required_for_a_passing_ci(self):
        from tools.patch_verification.comparison import VERSIONS, ci_summary, upstream_commands
        rows = []
        for version in VERSIONS:
            rows.append({"patch": "alternate", "matrix_python": version, "patch_sha256": "a" * 64,
                         "base": "b" * 40, "tree": "c" * 40, "run_id": "1234", "attempt": "1",
                         "checks": [{"command": cmd, "exit_code": 0} for cmd in upstream_commands(version)]})
        def status():
            return ci_summary(rows, "alternate", "b" * 40, "c" * 40, "a" * 64)["status"]
        self.assertEqual("PASSED", status())
        rows[-1]["checks"][0]["exit_code"] = 1
        self.assertEqual("FAILED", status())
        rows[0]["checks"].pop()
        self.assertEqual("NOT_RUN", status())
