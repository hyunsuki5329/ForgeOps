"""Exercise actual loopback HTTP and child cleanup with an explicitly inert test server."""
from pathlib import Path
import sys

from tools.evaluation_contract import llama


SERVER = '''
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import sys

def arg(name):
    return sys.argv[sys.argv.index(name) + 1]

class TestServer(BaseHTTPRequestHandler):
    def send_json(self, value):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())

    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer " + arg("--api-key"):
            self.send_error(401)
        elif self.path == "/health":
            self.send_json({"status": "ok"})
        elif self.path == "/v1/models":
            self.send_json({"data": [{"id": arg("--alias")}]})
        else:
            self.send_error(404)

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v1/chat/completions" and request["model"] == arg("--alias"):
            self.send_json({"model": request["model"], "received": request["messages"]})
        else:
            self.send_error(404)

HTTPServer((arg("--host"), int(arg("--port"))), TestServer).serve_forever()
'''


def test_owned_loopback_child_and_request_lifecycle(tmp_path, monkeypatch):
    fixture = tmp_path / "serve.py"
    fixture.write_text(SERVER, encoding="utf-8")
    launch = llama.subprocess.Popen
    children = []

    def run_fixture(command, **options):
        # Python is the actual child runtime for this protocol test on Windows and POSIX.
        child = launch([sys.executable, *command], **options)
        children.append(child)
        return child

    monkeypatch.setattr(llama.subprocess, "Popen", run_fixture)
    with llama.local_server(fixture, Path("unused.gguf"), "test-model") as send:
        result = send({"model": "test-model", "messages": [{"role": "user", "content": "test observation"}]})
        assert result == {"model": "test-model", "received": [{"role": "user", "content": "test observation"}]}
    assert len(children) == 1 and children[0].poll() is not None
