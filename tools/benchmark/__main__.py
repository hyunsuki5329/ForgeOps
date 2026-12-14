"""CLI for creating a preregistration and analyzing its run ledger."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from .design import freeze
from .statistics import analyze


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def decode(text):
    return json.loads(text, object_pairs_hook=unique_keys)


def save(path, value, *, exclusive):
    # Stage complete bytes on the same volume before exposing the destination.
    data = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        tmp.write_bytes(data.encode("utf-8"))
        if exclusive:
            os.link(tmp, path)
        else:
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    register = subs.add_parser("freeze", help="create an exclusive preregistration")
    register.add_argument("--plan", type=Path, required=True)
    register.add_argument("--out", type=Path, required=True)
    stats = subs.add_parser("analyze", help="analyze the preregistered schedule")
    stats.add_argument("--lock", type=Path, required=True)
    stats.add_argument("--observations", type=Path, required=True)
    stats.add_argument("--expected-lock-sha256", required=True)
    stats.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "freeze":
            lock = freeze(decode(args.plan.read_text(encoding="utf-8-sig")))
            save(args.out, lock, exclusive=True)
            print(lock["lock_sha256"])
            return 0
        inputs = (args.lock, args.observations)
        if args.out.resolve() in {p.resolve() for p in inputs}:
            raise ValueError("output would overwrite a benchmark input")
        lock = decode(args.lock.read_text(encoding="utf-8-sig"))
        raw = args.observations.read_bytes()
        lines = raw.decode("utf-8-sig").splitlines()
        result = analyze(lock, (decode(line) for line in lines if line.strip()),
                         args.expected_lock_sha256)
        result["observations_sha256"] = hashlib.sha256(raw).hexdigest()
        save(args.out, result, exclusive=False)
        print(result["decision"], *result["blockers"])
        return 0 if result["decision"] == "GO" else 1
    except (OSError, KeyError, TypeError, ValueError, OverflowError) as error:
        print(f"benchmark: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
