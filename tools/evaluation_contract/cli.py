"""Command line for immutable local evaluation studies."""
import argparse
from pathlib import Path
import sys

from .materials import FACTS, PROMPT, RUBRIC
from .ratings import rate, submit
from .report import report
from .storage import publish
from .study import freeze, prepare


def add_paths(parser, names):
    for name in names.split():
        parser.add_argument("--" + name, required=True, type=Path)


def guidance(args):
    publish(args.out, {"rubric": RUBRIC, "prompt": PROMPT, "allowed_facts": sorted(FACTS)})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    info = sub.add_parser("guidance", help="export public anchors and allowed observation codes")
    add_paths(info, "out")
    lock = sub.add_parser("freeze", help="pin evaluator, runtime, judge weights and materials")
    add_paths(lock, "model runner evaluator out")
    lock.add_argument("--model-version", required=True)
    lock.add_argument("--runner-version", default="content-addressed")
    lock.add_argument("--evaluator-version", required=True)
    lock.add_argument("--secondary-model", type=Path)
    lock.add_argument("--secondary-model-version")
    prep = sub.add_parser("prepare", help="allocate blind packets from the private observation cohort")
    add_paths(prep, "freeze observations out")
    prep.add_argument("--rerate-study", type=Path, help="prior study directory for full independent re-rating")
    prep.add_argument("--expected-observations-sha256", help="independently recorded original input digest")
    judge = sub.add_parser("rate", help="grade a blind packet with an owned local llama.cpp server")
    add_paths(judge, "freeze packet model runner out")
    judge.add_argument("--role", choices=["primary", "secondary"], required=True)
    human = sub.add_parser("submit", help="import an independent secondary human ballot")
    add_paths(human, "freeze packet ballot out")
    join = sub.add_parser("report", help="verify ratings, measure agreement and apply deterministic precedence")
    add_paths(join, "study primary secondary out")
    args = parser.parse_args(argv)
    commands = {"guidance": guidance, "freeze": freeze, "prepare": prepare, "rate": rate,
                "submit": submit, "report": report}
    try:
        return commands[args.action](args) or 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"evaluation contract: {exc}", file=sys.stderr)
        return 2
