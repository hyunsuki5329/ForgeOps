"""Pinned CPython/WASI evaluator for Windows and Linux. Each call gets a fresh store."""
import hashlib
import io
from importlib.metadata import version
import json
from pathlib import Path
import tempfile
import threading
import zipfile

ARCHIVE_URL = ("https://github.com/brettcannon/cpython-wasi-build/releases/download/"
               "v3.13.9/python-3.13.9-wasi_sdk-24.zip")
ARCHIVE_SHA256 = "f974d681668b8a51bf548474c9999630fe83a316155a4e937eaff57ea3ea4f39"
WASMTIME_VERSION = "44.0.0"
FUEL = 4_000_000_000
MEMORY_BYTES = 96 * 1024 * 1024
OUTPUT_BYTES = 64 * 1024
MAX_SOURCE_BYTES = 32 * 1024
TIMEOUT = 10
GUEST = Path(__file__).with_name("guest_worker.txt")
WASI_PROFILE = {
    "id": "quixbugs-cpython-wasi-v1", "cpython": "3.13.9", "wasmtime": WASMTIME_VERSION,
    "archive_sha256": ARCHIVE_SHA256, "fuel": FUEL, "memory_bytes": MEMORY_BYTES,
    "output_bytes": OUTPUT_BYTES, "wall_seconds": TIMEOUT, "preopens": ["readonly-stdlib"],
}


class WasiRuntime:
    profile = WASI_PROFILE

    def __init__(self, archive_path):
        import wasmtime as wasm

        self.wasm = wasm
        archive_path = Path(archive_path)
        if version("wasmtime") != WASMTIME_VERSION:
            raise ValueError("wasmtime version mismatch")
        data = archive_path.read_bytes()
        if hashlib.sha256(data).hexdigest() != ARCHIVE_SHA256:
            raise ValueError("CPython WASI archive digest mismatch")
        self.directory = tempfile.TemporaryDirectory(prefix="forgeops-wasi-stdlib-")
        self.lock = threading.Lock()
        self.guest = GUEST.read_text(encoding="utf-8")
        config = wasm.Config()
        config.consume_fuel = True
        config.epoch_interruption = True
        self.engine = wasm.Engine(config)
        # Use a single read-only stdlib zip. No checkout, oracle, real environment,
        # native Python modules, or user directories are opened to the guest.
        with zipfile.ZipFile(io.BytesIO(data)) as distribution:
            self.module = wasm.Module(self.engine, distribution.read("python.wasm"))
            with zipfile.ZipFile(Path(self.directory.name) / "stdlib.zip", "w") as library:
                for name in distribution.namelist():
                    if name.startswith("lib/python3.13/") and name.endswith(".py"):
                        library.writestr(name.removeprefix("lib/python3.13/"), distribution.read(name))
        self.linker = wasm.Linker(self.engine)
        self.linker.define_wasi()
        # Block guest sleeps, which would otherwise enter a blocking host syscall
        # beyond WASM fuel and epoch accounting. No ambient descriptors are inherited.
        self.linker.allow_shadowing = True
        for item in self.module.imports:
            if item.name == "poll_oneoff" and item.module == "wasi_snapshot_preview1":
                self.linker.define_func(item.module, item.name, item.type, lambda *args: 58)
        probe = self.observe(b"def add_one(x): return x + 1", "add_one", [1])
        if probe != {"state": "RETURN", "value": 2}:
            self.close()
            raise RuntimeError("WASI runner startup self-test failed")

    def close(self):
        self.directory.cleanup()

    def observe(self, source, function, args):
        if len(source) > MAX_SOURCE_BYTES:
            return {"state": "LIMIT"}
        try:
            request = repr((source.decode("utf-8"), function, args))
        except UnicodeError:
            return {"state": "ERROR"}
        with self.lock:
            return self._observe(request)

    def _observe(self, request):
        wasm = self.wasm
        output = bytearray()

        def capture(data):
            available = max(0, OUTPUT_BYTES + 1 - len(output))
            output.extend(data[:available])
            return len(data)

        wasi = wasm.WasiConfig()
        wasi.argv = ["python", "-B", "-P", "-s", "-S", "-c", self.guest, request]
        wasi.env = [("PYTHONPATH", "/runtime/stdlib.zip"), ("PYTHONHASHSEED", "0")]
        wasi.preopen_dir(self.directory.name, "/runtime", wasm.DirPerms.READ_ONLY, wasm.FilePerms.READ_ONLY)
        wasi.stdout_custom = capture
        with wasm.Store(self.engine) as store:
            store.set_wasi(wasi)
            store.set_limits(memory_size=MEMORY_BYTES, instances=1, memories=1)
            store.set_fuel(FUEL)
            store.set_epoch_deadline(1)
            instance = self.linker.instantiate(store, self.module)
            watchdog = threading.Timer(TIMEOUT, self.engine.increment_epoch)
            watchdog.start()
            try:
                instance.exports(store)["_start"](store)
            except wasm.ExitTrap as error:
                if error.code != 0:
                    return {"state": "ERROR"}
            except wasm.Trap:
                return {"state": "LIMIT"}
            finally:
                watchdog.cancel()
                watchdog.join()
        if len(output) > OUTPUT_BYTES:
            return {"state": "LIMIT"}
        try:
            result = json.loads(output)
            if isinstance(result, dict) and set(result) == {"state", "value"} and result["state"] == "RETURN":
                return result
        except (ValueError, RecursionError):
            pass
        return {"state": "ERROR"}

