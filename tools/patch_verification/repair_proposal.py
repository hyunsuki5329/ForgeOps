"""Produce bounded local model proposals and stage only authorized Python files."""

from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import PurePosixPath
import socket
import threading
import time
from urllib.parse import urlsplit

from tools.secret_artifact_security.verify import TEST_MARKER, _contains_unsafe_text, _marker_variants
from .local_diff import LocalPatchError, _git, _read, _resource


MAX_SOURCE_BYTES = 128 * 1024
MAX_RESPONSE_BYTES = 512 * 1024
MARKERS = _marker_variants((TEST_MARKER,))


def require_model_safe(text):
    if _contains_unsafe_text(text, MARKERS):
        raise LocalPatchError("REPAIR_PROTECTED_DATA")


def local_server(origin):
    url = urlsplit(origin)
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
            or url.username is not None or url.password is not None or url.path not in ("", "/")
            or url.query or url.fragment):
        raise ValueError("local model URL must be http://127.0.0.1:PORT")
    return url.port


def editable_sources(prepared, paths, allowed, test_dir):
    files = {}
    total = 0
    for name in paths:
        path = PurePosixPath(_resource(name))
        if (name not in allowed or path.is_relative_to(test_dir) or path.suffix != ".py"
                or path.name.startswith("test_") or path.name.endswith("_test.py")
                or path.name == "conftest.py" or any(p.startswith(".") or "secret" in p.casefold()
                or "credential" in p.casefold() for p in path.parts)):
            raise LocalPatchError("REPAIR_EDIT_SCOPE_INVALID")
        entry = _read(prepared.git_dir, "--literal-pathspecs", "ls-tree", "-z", prepared.changed_tree, "--", name)
        if not entry.startswith((b"100644 blob ", b"100755 blob ")):
            raise LocalPatchError("REPAIR_EDIT_SCOPE_INVALID")
        ref = prepared.changed_tree + ":" + name
        total += int(_read(prepared.git_dir, "cat-file", "-s", ref))
        if total > MAX_SOURCE_BYTES:
            raise LocalPatchError("REPAIR_INPUT_TOO_LARGE")
        files[name] = _read(prepared.git_dir, "cat-file", "blob", ref).decode("utf-8")
        require_model_safe(files[name])
    if not files:
        raise LocalPatchError("REPAIR_EDIT_SCOPE_INVALID")
    return files


def revised_patch(prepared, sources, replacements):
    if not isinstance(replacements, dict) or not replacements or not replacements.keys() <= sources.keys():
        raise LocalPatchError("REPAIR_EDIT_SCOPE_INVALID")
    size = 0
    for name, content in replacements.items():
        if not isinstance(content, str) or "\0" in content:
            raise LocalPatchError("REPAIR_PROPOSAL_INVALID")
        encoded = content.encode("utf-8")
        size += len(encoded)
        if size > MAX_SOURCE_BYTES:
            raise LocalPatchError("REPAIR_INPUT_TOO_LARGE")
        mode = _read(prepared.git_dir, "--literal-pathspecs", "ls-tree", prepared.changed_tree, "--", name).split()[0]
        obj = _git(prepared.git_dir, "hash-object", "-w", "--stdin", data=encoded)
        if obj.returncode:
            raise LocalPatchError("REPAIR_STAGING_FAILED")
        _read(prepared.git_dir, "update-index", "--cacheinfo", mode.decode(), obj.stdout.decode().strip(), name)
    return _read(prepared.git_dir, "diff", "--cached", "--binary", "--no-renames", "--no-ext-diff",
                 "--no-textconv", prepared.base_commit, "--")


def model_proposal(port, model, task, sources, diagnosis, check, *, timeout, max_tokens):
    if not diagnosis["repairable"] or check.get("check") not in {"existing_after", "regression_after"}:
        raise LocalPatchError("REPAIR_FEEDBACK_UNAVAILABLE")
    observed = {"stage": check.get("check"), "failed_tests": check.get("failed_tests", [])[:32],
                "reason": diagnosis["reason"]}
    # Hidden oracle values, unrelated repository files and raw subprocess logs stay outside the prompt.
    if check.get("check") in {"existing_after", "regression_after"}:
        observed["diagnostics"] = {name: check.get("diagnostics", {}).get(name, {})
                                   for name in observed["failed_tests"]}
    instructions = ("Propose one repair to the supplied Python implementation. Use the task and observed failure. "
                    "Return a JSON object with a short hypothesis and files mapping supplied paths to complete "
                    "replacement UTF-8 source. No commands or test edits.")
    require_model_safe(task)
    public_input = json.dumps({"task":task, "sources":sources, "observed":observed})
    require_model_safe(public_input)
    request = {"model": model, "messages": [{"role":"system", "content":instructions},
               {"role":"user", "content":public_input}],
               "max_tokens": max_tokens, "temperature": 0.2, "response_format": {"type":"json_object"}}
    conn = HTTPConnection("127.0.0.1", port, timeout=timeout)
    cutoff = time.monotonic() + timeout
    timer = None
    headers = {"Content-Type":"application/json"}
    token = os.environ.get("FORGEOPS_LOCAL_MODEL_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        conn.connect()
        # Socket inactivity timeouts alone allow a slow response to exceed the run deadline.
        transport = conn.sock
        def stop_reading():
            try:
                transport.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        timer = threading.Timer(max(0, cutoff - time.monotonic()), stop_reading)
        timer.daemon = True
        timer.start()
        conn.request("POST","/v1/chat/completions",json.dumps(request).encode("utf-8"),headers)
        response = conn.getresponse()
        if response.status != 200:
            raise LocalPatchError("REPAIR_MODEL_UNAVAILABLE")
        content = response.read(MAX_RESPONSE_BYTES + 1)
        if len(content) > MAX_RESPONSE_BYTES:
            raise LocalPatchError("REPAIR_RESPONSE_TOO_LARGE")
        record = json.loads(content)
        if record["choices"][0]["finish_reason"] != "stop":
            raise LocalPatchError("REPAIR_RESPONSE_INCOMPLETE")
        proposal = json.loads(record["choices"][0]["message"]["content"])
        usage = record["usage"]
        if any(type(usage[k]) is not int or usage[k] < 0 for k in ("prompt_tokens","completion_tokens")):
            raise ValueError("invalid usage")
        if usage["completion_tokens"] > max_tokens:
            raise ValueError("invalid completion count")
        return proposal, {"prompt_tokens":usage["prompt_tokens"], "completion_tokens":usage["completion_tokens"]}
    except (HTTPException, OSError) as error:
        raise LocalPatchError("REPAIR_MODEL_UNAVAILABLE") from error
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise LocalPatchError("REPAIR_PROPOSAL_INVALID") from error
    finally:
        if timer is not None:
            timer.cancel()
        conn.close()
