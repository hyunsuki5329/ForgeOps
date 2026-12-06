"""Run the pinned issue's original make target on the exact candidate tree."""

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

from .container import PIN_WORKER_CPU, _archive, _command, _limit_result_file, _remove
from tools.lifecycle_trace.model import atomic_write_json
from .workspace import changed_files


def build_image(*, scratch=None) -> str | None:
    if sys.platform != "linux":
        return None
    context = Path(__file__).with_name("upstream_image")
    try:
        info = _command("info", "--format", "{{.Host.Security.Rootless}}", stdout=subprocess.PIPE)
        if info.returncode or info.stdout.strip() != b"true":
            return None
        with tempfile.TemporaryDirectory(prefix="forgeops-ci-image-", dir=scratch) as tmp:
            iidfile = Path(tmp) / "image-id"
            proc = subprocess.run(["podman", "build", "--pull=never", "--iidfile", iidfile,
                                   "-f", context / "Containerfile", context], timeout=300)
            if proc.returncode:
                return None
            value = iidfile.read_text(encoding="ascii").strip().removeprefix("sha256:")
            return value if re.fullmatch(r"[0-9a-f]{64}", value) else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def run_coverage(image, prepared, variant, receipt_path):
    result = _run_coverage(image, changed_files(prepared), scratch=receipt_path.parent)
    result.update(patch=variant, base=prepared.base_commit, tree=prepared.changed_tree,
                  patch_sha256=prepared.patch_sha256)
    atomic_write_json(receipt_path, result)
    return result


def _run_coverage(image, files, *, scratch=None):
    result = {"command": "make coverage", "status": "NOT_RUN", "image": image,
              "cleanup": "NOT_CREATED", "exit_code": None}
    if image is None:
        return result
    name = "forgeops-ci-" + uuid.uuid4().hex
    try:
        if _command("volume", "create", name, stdout=subprocess.DEVNULL).returncode:
            return result
        if _command("volume", "import", name, "-", data=_archive(files), stdout=subprocess.DEVNULL).returncode:
            return result
        with tempfile.TemporaryFile(dir=scratch) as log:
            proc = _command("run", "--name", name, "--pull=never", "--network=none", "--read-only",
                            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=1000:1000",
                            "--pids-limit=128", "--memory=512m", "--cpus=1",
                            "--http-proxy=false",
                            "--log-driver=none", "--volume", name + ":/workspace:ro,nocopy",
                            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m", "--workdir=/workspace",
                            "--env", "COVERAGE_CORE=sysmon", "--env", "COVERAGE_FILE=/tmp/.coverage",
                            "--env", "PIP_NO_INDEX=1", "--env", "PIP_DISABLE_PIP_VERSION_CHECK=1",
                            "--env", "PYTHONDONTWRITEBYTECODE=1", "--env", "HOME=/tmp",
                            "--entrypoint=python3", image, "-I", "-c",
                            PIN_WORKER_CPU + "os.execvp('make', ['make', 'coverage'])", timeout=180,
                            preexec_fn=_limit_result_file, stdout=log)
            log.seek(0)
            output = log.read(2 * 1024 * 1024).decode(errors="replace")
            total = re.search(r"^TOTAL\s+.*?\b(\d+)%\s*$", output, re.MULTILINE)
            result.update(exit_code=proc.returncode, coverage_percent=int(total[1]) if total else None)
            if proc.returncode == 0 and total:
                result["status"] = "PASSED"
            elif 0 < proc.returncode < 125:
                result["status"] = "FAILED"
    except (OSError, subprocess.TimeoutExpired):
        return result
    finally:
        result["cleanup"] = _remove(name)
    return result
