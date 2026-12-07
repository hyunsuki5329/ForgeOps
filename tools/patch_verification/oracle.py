"""Keep task expectations and the comparison of API responses outside the candidate."""

import hashlib
import json
import re
from pathlib import Path

from .container import execute_worker
from .local_diff import LocalPatchError


NAME = r"[A-Za-z][A-Za-z0-9_]*"
MAX_POLICY_BYTES = 32768


def _wire(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _response(value):
    if not isinstance(value, dict) or not isinstance(value.get("remaining"), dict):
        return False
    if set(value) == {"return", "remaining"}:
        return True
    return (set(value) == {"raises", "remaining"} and isinstance(value["raises"], str)
            and bool(re.fullmatch(NAME, value["raises"])))


class Oracle:
    def __init__(self, data: bytes):
        try:
            if not data or len(data) > MAX_POLICY_BYTES:
                raise ValueError
            spec = json.loads(data)
            if (set(spec) != {"module", "function", "cases"}
                    or not re.fullmatch(NAME + r"(?:\." + NAME + ")*", spec["module"])
                    or not re.fullmatch(NAME, spec["function"]) or not isinstance(spec["cases"], list)
                    or not 1 <= len(spec["cases"]) <= 64):
                raise ValueError
            self.module = spec["module"]
            self.function = spec["function"]
            self.expected = {}
            self.inputs = []
            for case in spec["cases"]:
                if (set(case) != {"id", "args", "kwargs", "expected"}
                        or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", case["id"])
                        or case["id"] in self.expected or not isinstance(case["args"], list)
                        or not isinstance(case["kwargs"], dict) or not _response(case["expected"])):
                    raise ValueError
                self.expected[case["id"]] = _wire(case["expected"])
                self.inputs.append({k: case[k] for k in ("id", "args", "kwargs")})
            _wire(self.inputs)
        except (ValueError, UnicodeError, TypeError, KeyError, RecursionError) as error:
            raise LocalPatchError("ORACLE_INPUT_INVALID") from error
        self.digest = hashlib.sha256(data).hexdigest()

    def request(self):
        return {"module": self.module, "function": self.function, "cases": self.inputs}

    def expected_hashes(self):
        return {key: hashlib.sha256(value.encode()).hexdigest() for key, value in self.expected.items()}

    def confirm_transitions(self, checks):
        expected = self.expected_hashes()
        scored = []
        for check in checks:
            observed = check.get("response_sha256")
            if (not isinstance(observed, dict) or observed.keys() != expected.keys()
                    or any(not isinstance(h, str) or not re.fullmatch("[0-9a-f]{64}", h) for h in observed.values())):
                raise LocalPatchError("WORK_ORACLE_EVIDENCE_MISMATCH")
            cases = {key: "PASS" if actual == expected[key] else "FAIL" for key, actual in observed.items()}
            if cases != check["cases"]:
                raise LocalPatchError("WORK_ORACLE_EVIDENCE_MISMATCH")
            scored.append(cases)
        if len(scored) != 2 or "FAIL" not in scored[0].values() or "FAIL" in scored[1].values():
            raise LocalPatchError("WORK_ORACLE_EVIDENCE_MISMATCH")
        return {key: scored[0][key] + "_TO_" + scored[1][key] for key in expected}

    def grade(self, observed):
        missing = dict.fromkeys(self.expected, "UNAVAILABLE")
        if not isinstance(observed, dict) or observed.keys() != self.expected.keys():
            return missing
        try:
            return {key: ("PASS" if _wire(observed[key]) == wanted else "FAIL")
                    if _response(observed[key]) else "UNAVAILABLE" for key, wanted in self.expected.items()}
        except (ValueError, RecursionError):
            return missing

    def run(self, files, profile, *, scratch=None):
        module = self.module.replace(".", "/")
        if module + ".py" not in files and module + "/__init__.py" not in files:
            return {"reason": "ORACLE_MODULE_UNAVAILABLE", "cases": {}, "cleanup": "NOT_CREATED"}
        script = Path(__file__).with_name("oracle_worker.py").read_text(encoding="utf-8")
        result = execute_worker(files, profile, script, [_wire(self.request())], scratch=scratch)
        observed = result.pop("payload", None)
        if result["reason"] == "CHECK_EXECUTED":
            result["cases"] = self.grade(observed)
            result["response_sha256"] = {
                key: hashlib.sha256(_wire(observed[key]).encode()).hexdigest()
                for key, status in result["cases"].items() if status in {"PASS", "FAIL"}}
        return result
