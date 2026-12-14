import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone

from tools.benchmark.design import canonical, checksum
from tools.lifecycle_trace.model import atomic_write_bytes


def now():
    return datetime.now(timezone.utc).isoformat()


def exclusive(path, value):
    data = canonical(value) + b"\n"
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "nt":
            # Windows rename is atomic and refuses to replace an existing file.
            os.rename(name, path)
        else:
            os.link(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class Ledger:
    def __init__(self, root, lock_sha256):
        self.root = root
        self.digest = lock_sha256

    def __enter__(self):
        self.root.mkdir(parents=True, exist_ok=True)
        self.guard = (self.root / "writer.lck").open("a+b")
        try:
            self.guard.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.guard.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            identity = self.root / "registration.json"
            if not identity.exists():
                exclusive(identity, {"lock_sha256": self.digest})
            if json.loads(identity.read_bytes()) != {"lock_sha256": self.digest}:
                raise ValueError("ledger already belongs to another lock")
            for directory in ("claims", "receipts"):
                (self.root / directory).mkdir(exist_ok=True)
        except BaseException:
            self.guard.close()
            raise
        return self

    def __exit__(self, *args):
        self.guard.close()

    def path(self, directory, key):
        return self.root / directory / (checksum(key) + ".json")

    def claim(self, key):
        if self.path("receipts", key).exists():
            return "DONE"
        claim = self.path("claims", key)
        if claim.exists():
            return "INTERRUPTED"
        exclusive(claim, {**key, "lock_sha256": self.digest, "started_at": now()})
        return "NEW"

    def finish(self, key, metrics, evidence):
        claim = json.loads(self.path("claims", key).read_bytes())
        if claim["lock_sha256"] != self.digest or any(claim[k] != v for k, v in key.items()):
            raise ValueError("claim mismatch")
        row = {**metrics, **key, "lock_sha256": self.digest, "observed_at": now()}
        exclusive(self.path("receipts", key), {"row": row, "started_at": claim["started_at"],
                                               "evidence": evidence})

    def export(self):
        data = bytearray()
        for path in sorted((self.root / "receipts").glob("*.json")):
            raw = path.read_bytes()
            row = json.loads(raw)["row"]
            key = {k: row[k] for k in ("case_id", "variant", "seed")}
            if row["lock_sha256"] != self.digest or path != self.path("receipts", key):
                raise ValueError("receipt identity mismatch")
            row["evidence_sha256"] = hashlib.sha256(raw).hexdigest()
            data.extend(canonical(row) + b"\n")
        atomic_write_bytes(self.root / "runs.jsonl", data)
