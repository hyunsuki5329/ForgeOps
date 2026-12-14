"""Strict JSON and atomic, no-clobber records for a local collection."""
import hashlib
import json
import os
from pathlib import Path
import tempfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(obj, names):
    require(isinstance(obj, dict) and set(obj) == set(names), f"expected fields {sorted(names)}")


def unique_keys(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate JSON key")
    return result


def loads(data):
    return json.loads(data, object_pairs_hook=unique_keys)


def read(path):
    return loads(path.read_bytes().decode("utf-8-sig"))


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def file_digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def publish(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as target:
        tmp = Path(target.name)
    try:
        with tmp.open("wb") as output:
            output.write(encode(obj))
            output.flush()
            os.fsync(output.fileno())
        os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def seal(obj):
    return {"sha256": digest(obj), "payload": obj}


def unseal(envelope):
    fields(envelope, ("sha256", "payload"))
    require(envelope["sha256"] == digest(envelope["payload"]), "record digest mismatch")
    return envelope["payload"]
