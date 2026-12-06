import json
from pathlib import Path
import tempfile
import unittest


class PortfolioTests(unittest.TestCase):
    def test_offline_comparison_links_to_the_three_screened_traces_and_rejects_edited_html(self):
        from tools.patch_verification.portfolio import (encoded, index_files, portfolio_comparison,
                                                        read_package, validate_files, PortfolioError)
        source = Path(__file__).resolve().parents[2] / "artifacts/portfolio/issue-1358.zip"
        _, files = read_package(source)
        view = portfolio_comparison(files)
        for case in ("direct", "alternate", "weakened"):
            self.assertIn(('href="traces/' + case + '.json"').encode(), view)
        self.assertIn(b"PROTECTED_TEST_CHANGED", view)
        self.assertNotIn(b"/view.html", view)
        provenance = json.loads(files["provenance.json"])
        files["provenance.json"] = encoded({**provenance, "package_version": 2})
        files["comparison.html"] = view
        files["index.json"] = index_files({k: v for k, v in files.items() if k != "index.json"})
        validate_files(files)
        files["comparison.html"] = view.replace(b"PROTECTED_TEST_CHANGED", b"PASSED")
        files["index.json"] = index_files({k: v for k, v in files.items() if k != "index.json"})
        with self.assertRaisesRegex(PortfolioError, "COMPARISON_CONTENT_MISMATCH"):
            validate_files(files)

    def test_live_ci_binds_observed_command_and_exit_to_patch_tree_and_image(self):
        from tools.patch_verification.portfolio import validate_live_ci, PortfolioError
        identity = dict(patch="direct", base="a"*40, tree="b"*40, patch_sha256="c"*64, image="d"*64)
        observed = dict(identity, command="make coverage", status="PASSED", cleanup="REMOVED",
                        exit_code=0, coverage_percent=100)
        validate_live_ci(observed, identity)
        for changes in ({"tree": "e"*40}, {"image":"e"*64}, {"coverage_percent": 0},
                        {"status": "FAILED"}, {"command":"make test"}, {"exit_code":False},
                        {"cleanup":"NOT_CREATED"}, {"unknown": 1}):
            with self.subTest(changes=changes), self.assertRaisesRegex(PortfolioError, "LIVE_CI"):
                validate_live_ci({**observed, **changes}, identity)
    def test_saved_package_matches_imported_receipt_and_a_changed_hash_is_rejected(self):
        from tools.patch_verification.portfolio import inspect_receipt, PortfolioError
        source = Path(__file__).resolve().parents[2] / "artifacts/portfolio"
        package = source / "issue-1358.zip"
        receipt = source / "issue-1358-receipt.json"
        result = inspect_receipt(package, receipt)
        self.assertEqual("MATCHED", result["status"])
        self.assertEqual(["PASSED", "PASSED", "POLICY_BLOCKED"], [r["status"] for r in result["cases"]])
        with tempfile.TemporaryDirectory() as tmp:
            altered = Path(tmp) / "receipt.json"
            actual = json.loads(receipt.read_bytes())
            actual["package_sha256"] = "0" * 64
            altered.write_text(json.dumps(actual))
            with self.assertRaisesRegex(PortfolioError, "RECEIPT_MISMATCH"):
                inspect_receipt(package, altered)
    def test_modified_index_extra_payload_and_unlicensed_diff_are_rejected(self):
        from tools.patch_verification.portfolio import index_files, validate_files, PortfolioError
        files = {"README.md": b"example", "patches/direct.patch": b"unreviewed content"}
        index = index_files(files)
        for alteration in ({"README.md": b"changed"}, {"raw.log": b"log"}, {}):
            with self.subTest(alteration=alteration), self.assertRaises(PortfolioError):
                validate_files({**files, **alteration, "index.json": index})

    def test_public_projection_refuses_private_paths_and_unexpected_fields(self):
        from tools.patch_verification.portfolio import scan_text, PortfolioError
        for value in ({"source": "/home/runner/work/private/input"},
                      {"tenant_id": "tenant-example"}, {"raw_log": "x"},
                      {"value": "FORGEOPS_TEST_SECRET_DO_NOT_STORE"}):
            with self.subTest(keys=list(value)), self.assertRaises(PortfolioError):
                scan_text("trace.json", json.dumps(value).encode())

    def test_public_https_source_is_allowed_and_local_drive_path_is_blocked(self):
        from tools.patch_verification.portfolio import scan_text, PortfolioError
        scan_text("README.md", b"[source](https://github.com/more-itertools/more-itertools)")
        with self.assertRaises(PortfolioError):
            scan_text("README.md", b"checkout C:/Users/runner/private")

    def test_index_binds_names_and_exact_bytes_in_stable_order(self):
        from hashlib import sha256
        from tools.patch_verification.portfolio import index_files
        index = json.loads(index_files({"b": b"B", "a": b"A"}))
        self.assertEqual({"a": sha256(b"A").hexdigest(), "b": sha256(b"B").hexdigest()}, index)
