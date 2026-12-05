import json
import unittest


class PortfolioTests(unittest.TestCase):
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
