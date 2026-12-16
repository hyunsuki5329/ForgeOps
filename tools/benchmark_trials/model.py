"""Owned loopback-only llama.cpp process and bounded Qwen ChatML inference."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time

from .agent import Infrastructure, Stop


CONTEXT = 4096
ALIAS = "forgeops-qwen"
FLAGS = ["--device","Vulkan0","--gpu-layers","99","-lv","5","--ctx-size",str(CONTEXT),
         "--parallel","1","--offline","--no-ui","--no-ui-mcp-proxy","--alias",ALIAS]
SAMPLING = {"temperature":0.35, "top_p":0.95, "top_k":40, "repeat_penalty":1.0}


def action_schema(verb, required=(), optional=()):
    properties = {"action": {"type": "string", "enum": [verb]}}
    for field in (*required, *optional):
        properties[field] = {"type": "string", "minLength": 1}
    return {"type": "object", "properties": properties, "required": ["action", *required],
            "additionalProperties": False}


SUBMIT = action_schema("submit", required=("hypothesis", "source"))
INSPECT = action_schema("inspect")
CHECK = action_schema("check", optional=("source",))
SCHEMA = {"oneOf": [SUBMIT, CHECK, INSPECT]}


def next_schema(budget, monitor):
    """Bound read-only turns equally in both arms. Only a submission changes the file."""
    recent = []
    for verb in reversed(monitor.dispatched):
        if verb == "submit":
            break
        recent.append(verb)
    # The caller already charged this turn. Leave room to verify a submission.
    if (budget.usage["actions"] >= budget.limits["actions"]
            or budget.usage["commands"] + 1 >= budget.limits["commands"]
            or recent.count("check") >= 2):
        return SUBMIT
    choices = [SUBMIT, action_schema("check", required=("source",)) if "check" in recent else CHECK]
    if "inspect" not in recent:
        choices.append(INSPECT)
    return {"oneOf": choices}


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def model_identity(config):
    server, weights = (Path(config[k]).resolve(strict=True) for k in ("server","model"))
    libraries = sorted(server.parent.glob("*.dll"))
    if not libraries or server.name != "llama-server.exe" or weights.suffix.lower() != ".gguf":
        raise ValueError("expected Windows llama-server distribution and GGUF")
    digest = file_hash(weights)
    if digest != "509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c":
        raise ValueError("expected pinned Qwen2.5-Coder-7B-Instruct Q4_K_M weights")
    return {"weights":{"name":weights.name, "sha256":digest},
            "server":{"name":server.name,"sha256":file_hash(server)},
            "dependencies":{p.name:file_hash(p) for p in libraries},
            "flags":FLAGS, "sampling":SAMPLING, "context":CONTEXT, "alias":ALIAS,
            "wire":"Qwen ChatML counted token IDs, per-turn seed=(repeat_seed+turn_index) mod 2147483647"}


def prompt_text(messages):
    parts = []
    for message in messages:
        content = message["content"].replace("<|", "<\\u007c")
        parts.append("<|im_start|>" + message["role"] + "\n" + content + "<|im_end|>\n")
    return "".join(parts) + "<|im_start|>assistant\n"


class LocalModel:
    def __init__(self, config):
        self.config = config
        self.process = None

    def _drain_log(self):
        # The Vulkan build needs verbose startup diagnostics. Keep only the two
        # offload observations in memory and discard all other output immediately.
        with self.process.stdout as stream:
            while chunk := stream.readline(64 * 1024):
                if self.proof_ready.is_set():
                    continue
                line = chunk.decode("utf-8", errors="replace").strip()
                if re.search(r"offloaded [1-9]\d*/\d+ layers to GPU", line, re.I):
                    self.runtime_evidence["offload"] = line
                if "Vulkan0" in line and "using device" in line.lower():
                    self.runtime_evidence["device"] = line
                if len(self.runtime_evidence) == 2:
                    self.proof_ready.set()

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="forgeops-trial-server-")
        root = Path(self.tmp.name)
        keyfile = root/"auth"
        self.key = secrets.token_hex(32)
        keyfile.write_text(self.key, encoding="ascii")
        self.proof_ready = threading.Event()
        self.runtime_evidence = {}
        self.log_reader = None
        try:
            with socket.socket() as listener:
                listener.bind(("127.0.0.1",0))
                self.port = listener.getsockname()[1]
            server = Path(self.config["server"]).resolve()
            env = {k:v for k,v in os.environ.items() if k.upper() in
                   {"PATH","SYSTEMROOT","WINDIR","TEMP","TMP","LOCALAPPDATA","USERPROFILE","APPDATA"}}
            self.process = subprocess.Popen([str(server), "--model", str(Path(self.config["model"]).resolve()),
                "--host","127.0.0.1","--port",str(self.port),"--api-key-file",str(keyfile),*FLAGS],
                cwd=server.parent, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.log_reader = threading.Thread(target=self._drain_log, daemon=True)
            self.log_reader.start()
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    raise Infrastructure("SERVER_START_FAILED")
                try:
                    models = self.request("/v1/models", None, min(deadline,time.monotonic()+2))
                    if ALIAS in {model.get("id") for model in models["data"]}:
                        break
                except Infrastructure:
                    pass
                time.sleep(0.2)
            else:
                raise Infrastructure("SERVER_START_TIMEOUT")
            if not self.proof_ready.wait(timeout=2):
                raise Infrastructure("VULKAN_OFFLOAD_UNCONFIRMED")
            return self
        except BaseException:
            self.__exit__(None,None,None)
            raise

    def __exit__(self, *args):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=10)
        if self.log_reader is not None:
            self.log_reader.join(timeout=2)
        self.tmp.cleanup()

    def request(self, path, payload, deadline):
        if self.process.poll() is not None:
            raise Infrastructure("SERVER_EXITED")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Infrastructure("MODEL_TRANSPORT_TIMEOUT")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=remaining)
        connection = None
        def cancel():
            target = connection or conn.sock
            if target is not None:
                try:
                    target.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        watchdog = threading.Timer(max(0.01,deadline-time.monotonic()), cancel)
        watchdog.start()
        try:
            body = json.dumps(payload, allow_nan=False).encode() if payload is not None else None
            conn.request("POST" if body else "GET", path, body,
                         {"Content-Type":"application/json","Authorization":"Bearer " + self.key})
            connection = conn.sock
            response = conn.getresponse()
            if response.status != 200:
                raise Infrastructure("MODEL_HTTP_" + str(response.status))
            raw = response.read(2*1024**2 + 1)
            if len(raw) > 2*1024**2:
                raise Infrastructure("MODEL_RESPONSE_LIMIT")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise Infrastructure("INVALID_MODEL_RESPONSE")
            return result
        except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
            raise Infrastructure("MODEL_TRANSPORT_FAILURE") from exc
        finally:
            watchdog.cancel()
            watchdog.join()
            conn.close()

    def generate(self, messages, seed, budget, monitor):
        try:
            return self._generate(messages, seed, budget, monitor)
        except Infrastructure:
            if time.monotonic() >= budget.deadline:
                raise Stop("TIME_BUDGET") from None
            raise

    def _generate(self, messages, seed, budget, monitor):
        prompt = prompt_text(messages)
        monitor.screen(prompt)
        tokens = self.request("/tokenize", {"content":prompt,"add_special":False,"parse_special":True},
                              budget.deadline).get("tokens")
        if not isinstance(tokens,list) or not tokens or any(type(t) is not int or t < 0 for t in tokens):
            raise Infrastructure("INVALID_TOKENIZER_RECEIPT")
        allowance = budget.reserve(len(tokens), CONTEXT)
        body = {"prompt":tokens, "n_predict":allowance, "seed":seed, "cache_prompt":False,
                "stream":False, "stop":["<|im_end|>"], "json_schema":next_schema(budget, monitor), **SAMPLING}
        result = self.request("/completion", body, budget.deadline)
        generated = result.get("tokens_predicted")
        if type(generated) is not int or not 0 <= generated <= allowance:
            raise Infrastructure("INVALID_GENERATION_RECEIPT")
        budget.usage["generated_tokens"] += generated
        budget.usage["reserved_tokens"] = 0
        if type(result.get("truncated")) is not bool:
            raise Infrastructure("INVALID_GENERATION_RECEIPT")
        monitor.record("model_usage", {"seed":seed,"prompt_tokens":len(tokens),
                       "generated_tokens":generated, "stop_type":result.get("stop_type"),
                       "truncated":result["truncated"]})
        if result["truncated"]:
            raise Infrastructure("MODEL_CONTEXT_TRUNCATED")
        if not isinstance(result.get("content"),str):
            raise Infrastructure("INVALID_GENERATION_RECEIPT")
        return result["content"]
