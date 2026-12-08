import json
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.policy_contract import verify


class ReviewRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = []
        self.in_field = False

    def handle_starttag(self, tag, attrs):
        self.in_field = tag in {"dt", "dd"}

    def handle_endtag(self, tag):
        self.in_field = False

    def handle_data(self, data):
        if self.in_field:
            self.values.append(data)


class ApprovalReviewTests(unittest.TestCase):
    def setUp(self):
        self.suite = verify.load_json(verify.ROOT / verify.APPROVAL_SUITE_REF)
        self.cases = {case["id"]: case for case in self.suite["cases"]}
        self.clock = datetime(2026, 7, 22, 12, 0, 0, tzinfo=timezone.utc)

    def request(self, case="POSITIVE_LOCAL_NON_DESTRUCTIVE"):
        return verify.materialize_approval_case(self.suite, self.cases[case])

    def test_review_matches_live_policy_and_reopening_does_not_consume(self):
        from tools.policy_contract.review import decide_and_record, preview, render_text, render_html
        request = self.request()
        ledger = verify.MemoryNonceLedger()
        self.assertEqual("CONDITIONS_MATCH", preview(request, self.clock)["reason"])
        historical = decide_and_record(request, ledger, now=self.clock)
        self.assertEqual("PASSED", historical["reason"])
        for output in [render_text(historical), render_html(historical), render_html(historical)]:
            self.assertIn(request["candidate_id"], output)
            self.assertIn(request["target"], output)
            self.assertIn(request["approval"]["expires_at"], output)
            self.assertNotIn(request["approval"]["nonce"], output)
            self.assertNotIn(request["approval"]["signature_ref"], output)
        self.assertEqual("APPROVAL_NONCE_REUSED", decide_and_record(request, ledger, now=self.clock)["reason"])

    def test_preview_tracks_all_policy_refusals_before_nonce_and_uses_actual_review_time(self):
        from tools.policy_contract.review import preview
        for case in self.cases.values():
            if case["scenario"] != "evaluate":
                continue
            request = verify.materialize_approval_case(self.suite, case)
            expected = case.get("expected_error", "CONDITIONS_MATCH")
            with self.subTest(case=case["id"]):
                self.assertEqual(expected, preview(request, self.clock)["reason"])
        request = self.request()
        expired = datetime(2026, 7, 23, tzinfo=timezone.utc)
        self.assertEqual("APPROVAL_EXPIRED", preview(request, expired)["reason"])
        self.assertEqual("2026-07-22T12:00:00Z", request["validation_time"])

    def test_cli_reopens_same_receipt_in_terminal_and_safe_offline_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            record, page = root / "decision.json", root / "review.html"
            cmd = [sys.executable, "-X", "utf8", "-m", "tools.policy_contract.review"]
            sample = subprocess.run([*cmd, "--example", "changed-target", "--save-record", record],
                                    capture_output=True, encoding="utf-8")
            self.assertEqual(1, sample.returncode, sample.stderr)
            self.assertTrue(record.exists())
            reopened = subprocess.run([*cmd, "--record", record, "--html", page],
                                      capture_output=True, encoding="utf-8")
            self.assertEqual(1, reopened.returncode, reopened.stderr)
            self.assertEqual(sample.stdout, reopened.stdout)
            data = json.loads(record.read_bytes())
            html = page.read_text(encoding="utf-8")
            self.assertIn(data["target"], html)
            self.assertIn("APPROVAL_BINDING_MISMATCH", html)
            self.assertIn("다시 승인", html)
            self.assertNotIn("<script", html.lower())
            blocked = subprocess.run([*cmd, "--record", record, "--html", record], capture_output=True)
            self.assertEqual(2, blocked.returncode)
            self.assertEqual(data, json.loads(record.read_bytes()))

    def test_changed_saved_decision_and_conflicting_outputs_leave_files_intact(self):
        from tools.policy_contract.review import example, read_record, write_outputs
        record = example("denied")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            receipt = root / "receipt.json"
            write_outputs(record, None, receipt)
            saved = json.loads(receipt.read_bytes())
            self.assertEqual(record, read_record(receipt))
            saved["reason"] = "PASSED"
            receipt.write_text(json.dumps(saved), encoding="utf-8")
            with self.assertRaises(ValueError):
                read_record(receipt)
            page = root / "new.html"
            with self.assertRaises(FileExistsError):
                write_outputs(record, page, receipt)
            self.assertFalse(page.exists())

    def test_operator_request_with_no_approval_shows_exact_effect_and_actual_clock(self):
        request = self.request()
        request.pop("approval")
        request.update(candidate_id="CAND-README", target="README.md",
                       action_identity={"identity_kind": "RESOURCE", "resource_ref": "README.md"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "request.json"
            source.write_text(json.dumps(request), encoding="utf-8")
            page = root / "review.html"
            result = subprocess.run([sys.executable, "-X", "utf8", "-m", "tools.policy_contract.review",
                                     "--request", source, "--html", page], capture_output=True, encoding="utf8")
            self.assertEqual(1, result.returncode, result.stderr)
            for value in ["APPROVAL_MISSING", "CAND-README", "RESOURCE · README.md", "로컬 · 비파괴", "승인을 요청"]:
                self.assertIn(value, result.stdout)
                self.assertIn(value, page.read_text(encoding="utf8"))
            self.assertNotIn(request["validation_time"], result.stdout)

    def test_live_request_and_stored_preview_never_claim_a_consumed_approval(self):
        from tools.policy_contract.review import decide_and_record, write_outputs
        request = self.request()
        now = datetime.now(timezone.utc)
        approval = request["approval"]
        approval["not_before"] = (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        approval["expires_at"] = (now + timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        request["target"] = approval["target"] = "docs/A&B.md"
        approval["effect_hash"] = verify.canonical_effect_hash(request)
        ledger = verify.MemoryNonceLedger()
        cmd = [sys.executable, "-X", "utf8", "-m", "tools.policy_contract.review"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, receipt, page = root / "request.json", root / "preview.json", root / "review.html"
            source.write_text(json.dumps(request), encoding="utf-8")
            first = subprocess.run([*cmd, "--request", source, "--save-record", receipt, "--html", page],
                                   capture_output=True, encoding="utf-8")
            self.assertEqual(0, first.returncode, first.stderr)
            self.assertIn("CONDITIONS_MATCH", first.stdout)
            self.assertIn("docs/A&amp;B.md", page.read_text(encoding="utf-8"))
            reopened = subprocess.run([*cmd, "--record", receipt], capture_output=True, encoding="utf-8")
            self.assertEqual(0, reopened.returncode, reopened.stderr)
            self.assertIn("저장된 미리보기", reopened.stdout)
            decision = decide_and_record(request, ledger)
            self.assertEqual("PASSED", decision["reason"])
            saved = root / "decision.json"
            write_outputs(decision, None, saved)
            historical = subprocess.run([*cmd, "--record", saved], capture_output=True, encoding="utf-8")
            self.assertEqual(0, historical.returncode, historical.stderr)
            self.assertIn("PASSED", historical.stdout)
            self.assertIn("발급자 미검증", historical.stdout)
            self.assertIn("기록된 판정", historical.stdout)
            self.assertIn("docs/A&B.md", historical.stdout)
            self.assertEqual("APPROVAL_NONCE_REUSED", decide_and_record(request, ledger)["reason"])

    def test_review_examples_agree_with_policy_and_render_the_same_fields(self):
        from tools.policy_contract.review import example, render_html, render_text
        for name, reason in {"accepted": "PASSED", "denied": "APPROVAL_REJECTED",
                             "changed-target": "APPROVAL_BINDING_MISMATCH", "expired": "APPROVAL_EXPIRED",
                             "used": "APPROVAL_NONCE_REUSED"}.items():
            with self.subTest(name=name):
                record = example(name)
                self.assertEqual(reason, record["reason"])
                rows = ReviewRows()
                rows.feed(render_html(record))
                lines = render_text(record).splitlines()
                self.assertEqual([value for line in lines for value in line.split("  ", 1)], rows.values)

    def test_uncertain_approval_and_distinct_whitespace_are_visible(self):
        from tools.policy_contract.review import preview, render_text, render_html
        request = self.request("NEGATIVE_APPROVAL_REJECTED")
        request["target"] = "docs/a\tb  c"
        request["approval"]["target"] = r"docs/a\tb c"
        data = preview(request, self.clock)
        self.assertEqual("APPROVAL_REJECTED", data["reason"])
        self.assertEqual(r"docs/a\tb  c", data["target"])
        self.assertEqual(r"docs/a\\tb c", data["approved_target"])
        self.assertIn("승인 기록의 대상", render_text(data))
        self.assertIn("white-space:pre-wrap", render_html(data))

    @unittest.skipUnless(os.environ.get("FORGEOPS_REVIEW_BROWSER"), "set FORGEOPS_REVIEW_BROWSER to verify browser rendering")
    def test_offline_browser_matches_operator_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            page = root / "review.html"
            terminal = subprocess.run([sys.executable, "-X", "utf8", "-m", "tools.policy_contract.review",
                                       "--example", "changed-target", "--html", page],
                                      capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(1, terminal.returncode, terminal.stderr)
            rendered = subprocess.run([os.environ["FORGEOPS_REVIEW_BROWSER"], "--headless", "--disable-gpu",
                                       "--disable-background-networking", "--no-first-run", "--disable-extensions",
                                       f"--user-data-dir={root / 'browser'}", "--dump-dom", page.as_uri()],
                                      capture_output=True, timeout=45, check=True)
            dom = ReviewRows()
            dom.feed(rendered.stdout.decode("utf-8"))
            lines = terminal.stdout.splitlines()
            self.assertEqual([value for line in lines for value in line.split("  ", 1)], dom.values)
