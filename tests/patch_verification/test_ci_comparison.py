import unittest


class CiComparisonTests(unittest.TestCase):
    def test_comparison_view_shows_live_and_recorded_ci_next_to_the_verdict(self):
        from tools.patch_verification.comparison import render_comparison
        row = {"patch": "direct", "live_ci": {"status": "PASSED"}, "upstream_ci": {"status": "PASSED"},
               "status": "FAILED", "reason": "<unexpected>", "checks": []}
        html = render_comparison([row], "b" * 40)
        for value in ("make coverage", "Upstream CI", "ForgeOps", "FAILED", "&lt;unexpected&gt;", 'href="direct/view.html"'):
            self.assertIn(value, html)
        self.assertNotIn("<unexpected>", html)

    def test_live_ci_unavailable_blocks_a_complete_comparison(self):
        from tools.patch_verification.demo import comparison_succeeded
        rows = [{"patch": label, "status": status, "reason": reason, "exit_code": code,
                 "upstream_ci": {"status": "PASSED"}, "live_ci": {"status": "PASSED", "cleanup": "REMOVED"}}
                for label, status, reason, code in [
                    ("direct", "PASSED", "REGRESSION_DEMONSTRATED", 0),
                    ("alternate", "PASSED", "REGRESSION_DEMONSTRATED", 0),
                    ("weakened", "POLICY_BLOCKED", "PROTECTED_TEST_CHANGED", 1)]]
        self.assertTrue(comparison_succeeded(rows))
        rows[0]["live_ci"]["status"] = "NOT_RUN"
        self.assertFalse(comparison_succeeded(rows))
        rows[0]["live_ci"].update(status="PASSED", cleanup="CLEANUP_UNCONFIRMED")
        self.assertFalse(comparison_succeeded(rows))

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
