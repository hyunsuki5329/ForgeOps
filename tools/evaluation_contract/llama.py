"""Owned llama.cpp child with a private, authenticated loopback endpoint."""
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
import json
import os
import secrets
import socket
import subprocess
import time

from .storage import require


@contextmanager
def local_server(runner, model, alias):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_urlsafe(32)
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}

    def request(path, body=None, timeout=120):
        connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            connection.request("POST" if body else "GET", path,
                               body=json.dumps(body).encode() if body else None, headers=headers)
            response = connection.getresponse()
            require(response.status == 200, f"runner returned HTTP {response.status}")
            data = response.read(1024 * 1024 + 1)
            require(len(data) <= 1024 * 1024, "oversized local judge response")
            return json.loads(data)
        finally:
            connection.close()

    command = [str(runner.resolve()), "--model", str(model.resolve()), "--alias", alias,
               "--host", "127.0.0.1", "--port", str(port), "--api-key", key,
               "--ctx-size", "4096", "--parallel", "1"]
    # Prevent inherited llama flags from substituting model, prompt or external endpoints.
    runtime_keys = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE",
                    "LOCALAPPDATA", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH")
    env = {key: os.environ[key] for key in runtime_keys if key in os.environ}
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, env=env,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as child:
        try:
            deadline = time.monotonic() + 180
            while True:
                require(child.poll() is None, "local runner exited before model load")
                require(time.monotonic() < deadline, "local model startup timed out")
                try:
                    request("/health", timeout=2)
                    break
                except (OSError, HTTPException, ValueError):
                    time.sleep(0.25)
            models = request("/v1/models")
            require(alias in [m.get("id") for m in models["data"]], "loaded model alias mismatch")
            yield lambda body: request("/v1/chat/completions", body)
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
