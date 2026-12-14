"""Exercise the public recover command with real Git and rootless Linux checks."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest


@unittest.skipUnless(os.environ.get("FORGEOPS_LINUX_PATCH_TESTS") == "1", "requires rootless Podman")
class LinuxRecoveryTests(unittest.TestCase):
    def test_local_proposal_repairs_failing_candidate_and_main_regrades(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "source"
            (repo / "tests").mkdir(parents=True)
            def git(*args):
                return subprocess.check_output(["git", "-C", repo, *args])
            git("init", "-q", "--template=")
            source = repo / "totals.py"
            source.write_bytes(b"def total(a, b): return a + b if b else -1\n")
            (repo / "tests/test_base.py").write_bytes(
                b"import unittest\nfrom totals import total\nclass Base(unittest.TestCase):\n"
                b" def test_nonzero(self): self.assertEqual(total(2, 3), 5)\n")
            git("add", ".")
            git("-c","user.name=Demo","-c","user.email=qa@example.invalid","-c","commit.gpgsign=false","commit","-qm","base")
            base = git("rev-parse", "HEAD").decode().strip()
            source.write_bytes(b"def total(a, b): return a + b + 1\n")
            (repo / "tests/test_zero.py").write_bytes(
                b"import unittest\nfrom totals import total\nclass Zero(unittest.TestCase):\n"
                b" def test_zero(self): self.assertEqual(total(6, 0), 6)\n")
            git("add", "-N", "tests/test_zero.py")
            patch = root / "candidate.diff"
            patch.write_bytes(git("diff"))
            source.write_bytes(b"# developer work\n")
            oracle = root / "check.json"
            oracle.write_text(json.dumps({"module":"totals","function":"total","cases":[
                {"id":"private_zero","args":[13,0],"kwargs":{},"expected":{"return":13,"remaining":{}}}]}))
            requests = []
            class Handler(BaseHTTPRequestHandler):
                def do_POST(self):
                    requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                    proposal = {"hypothesis":"The extra one breaks existing positive inputs.",
                                "files":{"totals.py":"def total(a, b): return a + b\n"}}
                    content = json.dumps({"choices":[{"finish_reason":"stop","message":{"content":json.dumps(proposal)}}],
                                          "usage":{"prompt_tokens":64,"completion_tokens":24}}).encode()
                    self.send_response(200)
                    self.send_header("Content-Length",str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)
            with HTTPServer(("127.0.0.1",0),Handler) as server:
                thread = threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    output = root / "run"
                    command = [sys.executable,"-B","-m","tools.patch_verification","recover","--repo",repo,
                               "--base",base,"--patch",patch,"--allow","totals.py","--edit","totals.py",
                               "--allow","tests/test_zero.py","--task","Fix zero and preserve addition.",
                               "--oracle",oracle,"--output",output,"--model","fixture","--model-url",
                               f"http://127.0.0.1:{server.server_port}","--max-repairs","1"]
                    result = subprocess.run(command, capture_output=True, timeout=170)
                finally:
                    server.shutdown()
                    thread.join()
            self.assertEqual(0,result.returncode,(result.stdout,result.stderr))
            self.assertEqual(1,len(requests))
            self.assertNotIn("private_zero", json.dumps(requests))
            summary=json.loads((output/"result.json").read_bytes())
            self.assertEqual(("PASSED",1,1),(summary["status"],summary["usage"]["repair_attempts"],summary["usage"]["model_calls"]))
            first,last=[json.loads((output/r["result"]).read_bytes()) for r in summary["attempts"]]
            self.assertEqual(("FAILED","IMPLEMENTATION"),(first["status"],first["diagnosis"]["category"]))
            self.assertEqual("PASSED",last["status"])
            self.assertEqual("FAIL_TO_PASS",last["oracle_transitions"]["private_zero"])
            self.assertEqual(6,len(last["checks"]))
            self.assertTrue(all(c["cleanup"]=="REMOVED" for r in (first,last) for c in r["checks"]))
            self.assertEqual(b"# developer work\n",source.read_bytes())
            self.assertEqual(base,git("rev-parse","HEAD").decode().strip())
