"""Run a fixed unittest adapter against a read-only rootless Podman volume."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import uuid


IMAGE = "ghcr.io/hyunsuki5329/forgeops-e3@sha256:48f1f12f5856955b6015529977154ddfb481f1778dd2992ab79d9bd625ce8680"
WORKER = Path(__file__).with_name("unittest_worker.py")
RESULT_LIMIT = 2 * 1024 * 1024
PROFILES = {"python-unittest": ("64", "256m"), "python-unittest-threads": ("128", "512m")}


def cpu_binding(profile: str) -> list[str]:
    if profile == "python-unittest-threads":
        # Keep the 100 contending Python threads on the same scheduled CPU as
        # the one-CPU quota, instead of exhausting that quota across many cores.
        return [f"--cpuset-cpus={min(os.sched_getaffinity(0))}"]
    return []


def _command(*args, data=None, timeout=30, **options):
    permitted = ("PATH", "HOME", "LANG", "USER", "LOGNAME", "XDG_RUNTIME_DIR",
                 "DBUS_SESSION_BUS_ADDRESS", "TMPDIR", "SYSTEMROOT", "TEMP", "TMP")
    env = {key: os.environ[key] for key in permitted if key in os.environ}
    return subprocess.run(["podman", *args], input=data, timeout=timeout, env=env,
                          stderr=subprocess.DEVNULL, **options)


def _archive(files):
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as archive:
        for name, content in files.items():
            item = tarfile.TarInfo(name)
            item.size = len(content)
            item.mode = 0o444
            archive.addfile(item, io.BytesIO(content))
    return payload.getvalue()


def _remove(name):
    try:
        _command("rm", "--force", name, stdout=subprocess.DEVNULL)
        _command("volume", "rm", name, stdout=subprocess.DEVNULL)
        missing_container = _command("container", "exists", name, stdout=subprocess.DEVNULL)
        missing_volume = _command("volume", "exists", name, stdout=subprocess.DEVNULL)
        if missing_container.returncode == missing_volume.returncode == 1:
            return "REMOVED"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "CLEANUP_UNCONFIRMED"


def _limit_result_file():
    # This limit applies to the Podman client writing the captured stdout.
    import resource
    resource.setrlimit(resource.RLIMIT_FSIZE, (RESULT_LIMIT, RESULT_LIMIT))


def run_suite(files: dict[str, bytes], test_dir: str, selected: list[str],
              profile: str = "python-unittest") -> dict:
    pids, memory = PROFILES[profile]
    name = "forgeops-" + uuid.uuid4().hex
    result = {"reason": "RUNTIME_UNAVAILABLE", "cases": {}, "cleanup": "NOT_CREATED"}
    attempted = False
    try:
        info = _command("info", "--format", "{{.Host.Security.Rootless}}", stdout=subprocess.PIPE)
        if sys.platform != "linux" or info.returncode or info.stdout.strip() != b"true":
            return result
        image = _command("image", "exists", IMAGE, stdout=subprocess.DEVNULL)
        if image.returncode:
            result["reason"] = "VERIFIER_IMAGE_UNAVAILABLE"
            return result
        attempted = True
        result["reason"] = "RUNTIME_SETUP_FAILED"
        if _command("volume", "create", name, stdout=subprocess.DEVNULL).returncode:
            return result
        if _command("volume", "import", name, "-", data=_archive(files), stdout=subprocess.DEVNULL).returncode:
            return result
        with tempfile.TemporaryFile() as output:
            proc = _command(
                "run", "--name", name, "--pull=never", "--network=none", "--read-only",
                "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=1000:1000",
                "--pids-limit=" + pids, "--memory=" + memory, "--cpus=1", *cpu_binding(profile), "--http-proxy=false",
                "--log-driver=none", "--volume", name + ":/workspace:ro,nocopy",
                "--workdir=/workspace", "--entrypoint=python3", IMAGE,
                "-I", "-S", "-B", "-c", WORKER.read_text(encoding="utf-8"), test_dir, *selected,
                timeout=90, stdout=output, preexec_fn=_limit_result_file)
            result["reason"] = "TEST_EXECUTION_UNAVAILABLE"
            if proc.returncode or output.tell() >= RESULT_LIMIT:
                return result
            output.seek(0)
            record = json.loads(output.read(RESULT_LIMIT))
        if not isinstance(record, dict) or set(record) != {"cases", "diagnostics"}:
            return result
        cases = record["cases"]
        if (not isinstance(cases, dict) or len(cases) > 10000
                or any(not isinstance(key, str) or len(key) > 512 or not key.isprintable()
                       or value not in ("PASS", "FAIL", "SKIP", "UNAVAILABLE") for key, value in cases.items())):
            return result
        diagnostics = record["diagnostics"]
        if (not isinstance(diagnostics, dict) or not diagnostics.keys() <= cases.keys()
                or any(not isinstance(detail, dict) or not detail.keys() <= {
                    "exception", "file", "line", "reason", "errno", "comparison"} for detail in diagnostics.values())):
            return result
        result.update(reason="CHECK_EXECUTED", cases=cases, diagnostics=diagnostics)
    except subprocess.TimeoutExpired:
        result["reason"] = "CHECK_TIMEOUT"
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    finally:
        if attempted:
            result["cleanup"] = _remove(name)
            if result["cleanup"] != "REMOVED":
                result["cleanup_resource"] = name
    return result
