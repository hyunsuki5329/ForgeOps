"""Code-owned unittest adapter. Product runs execute this inside the container."""

import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import traceback
import unittest


class Outcomes(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.cases = {}
        self.diagnostics = {}

    def startTest(self, test):
        name = test.id()
        if name in self.cases or len(self.cases) >= 10000:
            raise ValueError("invalid test catalog")
        self.cases[name] = "UNAVAILABLE"
        super().startTest(test)

    def addSuccess(self, test):
        self.cases[test.id()] = "PASS"

    def addFailure(self, test, err):
        self.cases[test.id()] = "FAIL"
        self.note(test, err)

    def note(self, test, err):
        exception = err[1]
        frames = traceback.extract_tb(err[2])
        last = frames[-1] if frames else None
        detail = {"exception": type(exception).__name__}
        if last:
            detail.update(file=Path(last.filename).name, line=last.lineno)
        if type(exception) is RuntimeError and str(exception) == "can't start new thread":
            detail["reason"] = "THREAD_UNAVAILABLE"
        elif isinstance(exception, OSError):
            detail["errno"] = exception.errno
        elif isinstance(exception, AssertionError) and re.fullmatch(r"\d{1,20} != \d{1,20}", str(exception)):
            detail["comparison"] = str(exception)
        self.diagnostics[test.id()] = detail
        return detail

    def addError(self, test, err):
        detail = self.note(test, err)
        unavailable = (isinstance(err[1], (ImportError, SyntaxError, MemoryError))
                       or detail.get("reason") == "THREAD_UNAVAILABLE")
        if test.__class__.__module__ in ("unittest.loader", "unittest.suite"):
            unavailable = True
        self.cases[test.id()] = "UNAVAILABLE" if unavailable else "FAIL"

    def addSkip(self, test, reason):
        key = getattr(test, "test_case", test).id()
        if key not in self.diagnostics:
            self.cases[key] = "SKIP"

    def addExpectedFailure(self, test, err):
        self.cases[test.id()] = "SKIP"

    def addUnexpectedSuccess(self, test):
        self.cases[test.id()] = "FAIL"

    def addSubTest(self, test, subtest, err):
        if err:
            self.addError(test, err)


def main():
    # Keep both Python and native test output out of the result channel.
    response = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    with open(os.devnull, "w") as sink:
        os.dup2(sink.fileno(), sys.stdout.fileno())
        os.dup2(sink.fileno(), sys.stderr.fileno())
    sys.path.insert(0, os.getcwd())
    loader = unittest.TestLoader()
    empty_modules = []
    if len(sys.argv) == 2:
        suite = loader.discover(sys.argv[1])
    else:
        suite = unittest.TestSuite()
        for filename in sys.argv[2:]:
            name = ".".join(Path(filename).with_suffix("").parts)
            spec = importlib.util.spec_from_file_location(name, filename)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            collected = loader.loadTestsFromModule(module)
            if not collected.countTestCases():
                empty_modules.append(filename)
            suite.addTests(collected)
    outcomes = Outcomes()
    suite.run(outcomes)
    with response:
        json.dump({"cases": outcomes.cases, "diagnostics": outcomes.diagnostics, "empty_modules": empty_modules},
                  response, sort_keys=True)


if __name__ == "__main__":
    main()
