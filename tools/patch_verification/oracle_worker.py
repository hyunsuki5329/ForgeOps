"""Invoke a repository API inside the sandbox. The expected values stay on the host."""

import importlib
import json
import os
from pathlib import Path
import sys


def main():
    request = json.loads(sys.argv[1])
    response = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    with open(os.devnull, "w") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
    sys.path.insert(0, os.getcwd())
    module = importlib.import_module(request["module"])
    if not Path(module.__file__).resolve().is_relative_to(Path.cwd().resolve()):
        raise ValueError("module outside snapshot")
    operation = getattr(module, request["function"])
    observed = {}
    for case in request["cases"]:
        args = list(case["args"])
        iterators = {}
        for idx, value in enumerate(args):
            if isinstance(value, dict) and set(value) == {"$iterator"} and isinstance(value["$iterator"], list):
                args[idx] = iter(value["$iterator"])
                iterators[str(idx)] = args[idx]
        try:
            value = operation(*args, **case["kwargs"])
            outcome = {"return": value}
        except Exception as error:
            outcome = {"raises": type(error).__name__}
        outcome["remaining"] = {k: list(it) for k, it in iterators.items()}
        observed[case["id"]] = outcome
    with response:
        json.dump(observed, response, allow_nan=False)


if __name__ == "__main__":
    main()
