import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest


@unittest.skipUnless(os.environ.get("FORGEOPS_LINUX_PATCH_TESTS") == "1",
                     "requires a prepared rootless Linux verifier")
class LinuxEntryPointTests(unittest.TestCase):
    def test_interrupt_during_live_check_closes_run_and_removes_the_container_and_volume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "source"
            (repo / "tests").mkdir(parents=True)
            def git(*args):
                return subprocess.check_output(["git", "-C", repo, *args])
            git("init", "-q", "--template=")
            source = repo / "value.py"
            source.write_bytes(b"value = 1\n")
            (repo / "tests/test_slow.py").write_bytes(
                b"import time, unittest\nclass Slow(unittest.TestCase):\n def test_wait(self): time.sleep(50)\n")
            git("add", ".")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-qm", "base")
            base = git("rev-parse", "HEAD").decode().strip()
            source.write_bytes(b"value = 2\n")
            patch = root / "value.patch"
            patch.write_bytes(git("diff"))
            output = root / "cancelled"
            def running():
                return set(subprocess.check_output(["podman", "ps", "--filter", "name=forgeops-",
                                                    "--format", "{{.Names}}"], text=True).splitlines())
            original = running()
            with subprocess.Popen([sys.executable, "-B", "-m", "tools.patch_verification", "verify",
                                   "--repo", repo, "--base", base, "--patch", patch, "--allow", "value.py",
                                   "--output", output], start_new_session=True) as process:
                try:
                    deadline = time.monotonic() + 25
                    names = set()
                    while not names and time.monotonic() < deadline and process.poll() is None:
                        names = running() - original
                        if not names:
                            time.sleep(0.1)
                    self.assertEqual(1, len(names), "expected one live worker before sending Ctrl-C")
                    os.killpg(process.pid, signal.SIGINT)
                    self.assertEqual(130, process.wait(timeout=20))
                finally:
                    if process.poll() is None:
                        os.killpg(process.pid, signal.SIGINT)
                        process.wait(timeout=20)
            name, = names
            for resource in ("container", "volume"):
                self.assertEqual(1, subprocess.run(["podman", resource, "exists", name]).returncode)
            report = json.loads((output / "result.json").read_bytes())
            self.assertEqual(("CANCELLED", "USER_CANCELLED"), (report["status"], report["reason"]))
            self.assertEqual([("existing_before", "REMOVED")], [(c["check"], c["cleanup"]) for c in report["checks"]])
            self.assertEqual("REMOVED", report["cleanup"]["git_workspace"])
            self.assertEqual(1, report["budget"]["usage"]["command_calls"])
            self.assertEqual(patch.read_bytes(), (output / "last.diff").read_bytes())
            self.assertEqual("USER_CANCELLED", json.loads((output / "trace.json").read_bytes())["terminal"]["reason"])
            self.assertEqual(b"value = 2\n", source.read_bytes())

    def test_failed_check_persists_diff_and_cleanup_and_stops_without_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "source"
            (repo / "tests").mkdir(parents=True)
            def git(*args):
                return subprocess.check_output(["git", "-C", repo, *args])
            git("init", "-q", "--template=")
            git("config", "core.autocrlf", "false")
            source = repo / "totals.py"
            source.write_bytes(b"def total(a, b): return a - b\n")
            (repo / "tests/test_existing.py").write_bytes(
                b"import unittest\nfrom totals import total\nclass Existing(unittest.TestCase):\n"
                b" def test_zero(self): self.assertEqual(total(3, 0), 3)\n")
            git("add", ".")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-qm", "base")
            base = git("rev-parse", "HEAD").decode().strip()
            source.write_bytes(b"def total(a, b): return a + b + 1\n")
            patch = root / "wrong.patch"
            patch.write_bytes(git("diff"))
            source.write_bytes(b"# developer edit\n")
            for repairs, cost in ((0, 0), (0, 1), (1, 0)):
                with self.subTest(repairs=repairs, cost=cost):
                    output = root / f"run-{repairs}-{cost}"
                    command = [sys.executable, "-B", "-m", "tools.patch_verification"]
                    result = subprocess.run([*command, "verify", "--repo", repo, "--base", base,
                                             "--patch", patch, "--allow", "totals.py", "--output", output,
                                             "--max-repairs", str(repairs), "--max-cost-microunits", str(cost)])
                    self.assertEqual(1, result.returncode)
                    record = json.loads(subprocess.check_output([*command, "show", output]))
                    self.assertEqual(("FAILED", "EXISTING_TEST_FAILED"), (record["status"], record["reason"]))
                    self.assertEqual(["PASSED", "FAILED"], [c["status"] for c in record["checks"]])
                    self.assertEqual(["test_existing.Existing.test_zero"], record["checks"][-1]["failed_tests"])
                    self.assertEqual(["REMOVED", "REMOVED"], [c["cleanup"] for c in record["checks"]])
                    self.assertEqual(0, record["paid_calls"])
                    self.assertEqual(0, record["budget"]["usage"]["cost_microunits"])
                    self.assertEqual(0, record["budget"]["usage"]["repair_attempts"])
                    self.assertEqual("REMOVED", record["cleanup"]["git_workspace"])
                    self.assertEqual(patch.read_bytes(), (output / record["last_diff"]).read_bytes())
                    self.assertIn("test_existing.Existing.test_zero", (output / "view.html").read_text())
                    self.assertEqual("FAILED", json.loads((output / "trace.json").read_bytes())["terminal"]["reason"])
            self.assertEqual(b"# developer edit\n", source.read_bytes())
            self.assertEqual(base, git("rev-parse", "HEAD").decode().strip())
