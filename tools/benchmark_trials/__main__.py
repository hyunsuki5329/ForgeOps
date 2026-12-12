import argparse
import json
from pathlib import Path
import sys

from .agent import Infrastructure
from .ledger import exclusive
from .runner import describe, run_trials


def main():
    parser = argparse.ArgumentParser(description="Run paired, preregistered local inference trials")
    commands = parser.add_subparsers(dest="command",required=True)
    for name in ("describe","run"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--config",required=True,type=Path)
        cmd.add_argument("--corpus",required=True,type=Path)
        cmd.add_argument("--out",required=True,type=Path)
        if name == "run":
            cmd.add_argument("--lock",required=True,type=Path)
            cmd.add_argument("--expected-lock-sha256",required=True)
            cmd.add_argument("--split",choices=["dev","test","hidden"],action="append", required=True)
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_bytes())
        if args.command == "describe":
            data = describe(config,args.corpus)
            args.out.parent.mkdir(parents=True,exist_ok=True)
            exclusive(args.out,data)
        else:
            lock = json.loads(args.lock.read_bytes())
            run_trials(config,args.corpus,lock,args.expected_lock_sha256,args.out,args.split)
        return 0
    except (KeyError, ValueError, TypeError, OSError, RuntimeError, Infrastructure) as exc:
        print("benchmark trials:",str(exc),file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
