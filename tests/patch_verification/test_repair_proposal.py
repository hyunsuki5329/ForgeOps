from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.patch_verification.local_diff import LocalPatchError, _read, prepare_patch
from tools.patch_verification.repair_proposal import editable_sources, revised_patch, local_server


class RepairProposalTests(unittest.TestCase):
    def test_local_origin_only(self):
        self.assertEqual(53112, local_server("http://127.0.0.1:53112"))
        for value in ("https://example.com", "http://127.0.0.1:22/path", "http://user@127.0.0.1:80",
                      "http://localhost.example:80", "http://127.0.0.1:0"):
            with self.subTest(origin=value), self.assertRaises(ValueError):
                local_server(value)

    def test_file_edits_keep_regression_patch_mode_and_developer_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            repo=root/"repo"
            repo.mkdir()
            def git(*args):
                return subprocess.check_output(["git","-C",repo,*args])
            git("init","-q","--template=")
            source=repo/"number.py"
            source.write_bytes(b"answer=0\n")
            git("add","number.py")
            git("-c","user.name=Test","-c","user.email=qa@example.invalid","-c","commit.gpgsign=false","commit","-qm","base")
            base=git("rev-parse","HEAD").decode().strip()
            (repo/"tests").mkdir()
            (repo/"tests"/"test_new.py").write_bytes(b"# regression\n")
            source.write_bytes(b"answer=1\n")
            git("add","-N","tests/test_new.py")
            patch=git("diff")
            source.write_bytes(b"# my unsaved work\n")
            allowed=["number.py","tests/test_new.py"]
            with prepare_patch(repo,base,patch,allowed) as prepared:
                files=editable_sources(prepared,["number.py"],allowed,"tests")
                self.assertEqual({"number.py":"answer=1\n"},files)
                new=revised_patch(prepared,files,{"number.py":"answer=2\n"})
                with self.assertRaises(LocalPatchError):
                    editable_sources(prepared,["tests/test_new.py"],allowed,"tests")
                with self.assertRaises(LocalPatchError):
                    revised_patch(prepared,files,{"tests/test_new.py":"# new expectations\n"})
            with prepare_patch(repo,base,new,allowed) as fixed:
                self.assertEqual(b"answer=2\n",_read(fixed.git_dir,"show",fixed.changed_tree+":number.py"))
                self.assertEqual(b"# regression\n",_read(fixed.git_dir,"show",fixed.changed_tree+":tests/test_new.py"))
            self.assertEqual(b"# my unsaved work\n",source.read_bytes())
