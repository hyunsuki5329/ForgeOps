from argparse import Namespace
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.patch_verification.__main__ import _output_directory
from tools.patch_verification.recovery import recover
from tools.lifecycle_trace.model import atomic_write_json
from tools.patch_verification.model import sha256_bytes


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        repo = self.root / "src"
        repo.mkdir()
        def git(*args):
            return subprocess.check_output(["git","-C",repo,*args])
        git("init","-q","--template=")
        self.source = repo / "number.py"
        self.source.write_bytes(b"answer=0\n")
        git("add","number.py")
        git("-c","user.name=Demo","-c","user.email=qa@example.invalid","-c","commit.gpgsign=false","commit","-qm","base")
        base = git("rev-parse","HEAD").decode().strip()
        self.source.write_bytes(b"answer=1\n")
        patch = self.root/"original.diff"
        patch.write_bytes(git("diff"))
        self.source.write_bytes(b"# local edit\n")
        self.args=Namespace(repo=repo,base=base,patch=patch,allow=["number.py"],edit=["number.py"],
                            output=self.root/"recovery",oracle=None,test_dir="tests",profile="python-unittest",
                            task="Return the required answer.",model="local",model_url="http://127.0.0.1:12345",
                            max_repairs=2,max_cost_microunits=0,max_seconds=60,max_commands=18,
                            max_generated_tokens=200)
        self.calls=[]

    def verify_attempt(self, args, *, limits):
        args.output.mkdir()
        self.calls.append(args.patch.read_bytes())
        status="PASSED" if b"answer=2" in self.calls[-1] else "FAILED"
        failed=status=="FAILED"
        current={"status":status,"reason":"EXISTING_TEST_FAILED" if failed else "REGRESSION_DEMONSTRATED",
                 "profile":args.profile,"base":args.base,"base_tree":"a"*40,"changed_tree":"b"*40,
                 "checks":[{"check":"existing_after","cases":{"test.answer":"FAIL" if failed else "PASS"},
                            "failed_tests":["test.answer"] if failed else [],"reason":"CHECK_EXECUTED",
                            "cleanup":"REMOVED","evidence_ref":"EVID-CHECK-1"}],
                 "cleanup":{"git_workspace":"REMOVED"},"last_diff":"last.diff","patch_sha256":sha256_bytes(self.calls[-1]),
                 "trace_hash":"c"*64,"budget":{"usage":{"command_calls":1}}}
        atomic_write_json(args.output/"result.json",current)
        return int(failed)

    def run_repair(self, replacement):
        count=[]
        def model(port, name, task, sources, diagnosis, check, **limits):
            count.append(sources)
            return {"hypothesis":"Correct the bound","files":{"number.py":replacement}}, {"prompt_tokens":12,"completion_tokens":7}
        code=recover(self.args,self.verify_attempt,_output_directory,propose=model)
        summary=json.loads((self.args.output/"result.json").read_bytes())
        self.assertEqual(b"# local edit\n",self.source.read_bytes())
        return code,summary,count

    def test_success_links_new_attempt_with_changed_diff_and_hypothesis(self):
        code,summary,calls=self.run_repair("answer=2\n")
        self.assertEqual((0,"PASSED",1),(code,summary["status"],len(calls)))
        self.assertEqual(2,len(self.calls))
        first,last=summary["attempts"]
        self.assertEqual(first["id"],last["diagnosis"]["evidence"]["previous"])
        self.assertEqual("Correct the bound",last["hypothesis"])
        self.assertNotEqual(first["diagnosis"]["evidence"]["diff_sha256"],last["diagnosis"]["evidence"]["diff_sha256"])
        self.assertEqual(1,summary["usage"]["repair_attempts"])
        self.assertEqual(0,summary["usage"]["paid_calls"])

    def test_no_changed_tree_prevents_repeat_dispatch(self):
        code,summary,calls=self.run_repair("answer=1\n")
        self.assertEqual((1,"NO_PROGRESS",1,1),(code,summary["stop_reason"],len(calls),len(self.calls)))

    def test_same_result_after_changed_tree_stops_before_next_model_call(self):
        code,summary,calls=self.run_repair("answer=3\n")
        self.assertEqual((1,"REPEATED_FAILURE",1,2),(code,summary["stop_reason"],len(calls),len(self.calls)))

    def test_zero_repair_budget_preserves_initial_failure_and_makes_no_model_call(self):
        self.args.max_repairs=0
        code,summary,calls=self.run_repair("answer=2\n")
        self.assertEqual((1,"BUDGET_REPAIR_EXCEEDED",0,1),(code,summary["stop_reason"],len(calls),len(self.calls)))

    def test_held_out_failure_terminates_without_model_feedback(self):
        original = self.verify_attempt
        def oracle_only(args, *, limits):
            original(args, limits=limits)
            path = args.output / "result.json"
            record = json.loads(path.read_bytes())
            record["reason"] = "CALL_EXPECTATION_FAILED"
            record["checks"][-1]["check"] = "oracle_after"
            atomic_write_json(path, record)
            return 1
        self.verify_attempt = oracle_only
        code, summary, calls = self.run_repair("answer=2\n")
        self.assertEqual((1,"CALL_EXPECTATION_FAILED",0,1), (code,summary["stop_reason"],len(calls),len(self.calls)))

    def test_child_process_timeout_uses_remaining_wall_budget_but_teardown_still_runs(self):
        from unittest.mock import patch
        import time
        from tools.patch_verification.deadline import work_deadline
        from tools.patch_verification.container import _command, _remove
        import subprocess as sp
        terminal = sp.CompletedProcess([], 1, stdout=b"")
        with work_deadline(time.monotonic() + 0.5), patch("subprocess.run", return_value=terminal) as run:
            _command("info", timeout=30)
            self.assertGreater(run.call_args.kwargs["timeout"], 0)
            self.assertLessEqual(run.call_args.kwargs["timeout"], .5)
        with work_deadline(time.monotonic() - 1), patch("subprocess.run", return_value=terminal) as run:
            with self.assertRaises(sp.TimeoutExpired):
                _command("info")
            run.assert_not_called()
            self.assertEqual("REMOVED", _remove("fixture"))
            self.assertEqual(4,run.call_count)
