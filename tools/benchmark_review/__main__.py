"""Reconcile the registered cohort and export private observations for VG-017 prepare."""
import argparse
from pathlib import Path
import sys

from tools.evaluation_contract.storage import publish, require
from .observations import observations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "lock", "freeze", "corpus", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--expected-lock-sha256", required=True)
    parser.add_argument("--cohort", choices=("dev", "primary"), required=True)
    parser.add_argument("--description", type=Path, help="registered description for nondefault budgets")
    args = parser.parse_args()
    try:
        require(not any(args.out.resolve().is_relative_to(root.resolve()) for root in (args.ledger, args.corpus)),
                "output must be outside the ledger and corpus")
        result = observations(args)
        publish(args.out, result)
        print(f"Scheduled samples: {len(result['samples'])}")
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError, RecursionError) as exc:
        # Do not echo untrusted candidate text, private identifiers or paths.
        print(f"benchmark review: cannot reconcile or publish ({type(exc).__name__})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
