"""Bounded observations for the public example only."""
from dataclasses import dataclass
import math

from tools.benchmark_corpus.evaluate import matches


@dataclass(frozen=True)
class PublicResult:
    status: str
    details: dict


def describe_value(value):
    # Never reflect guest-provided text or mapping keys into the prompt.
    if value is None or isinstance(value, bool):
        return value
    if type(value) is int and value.bit_length() <= 64:
        return value
    if type(value) is float and math.isfinite(value):
        return value
    info = {"type": type(value).__name__}
    if isinstance(value, (list, str, dict)):
        info["length"] = len(value)
    return info


def public_result(runtime, source, function, example):
    response = runtime.observe(source.encode(), function, example["args"])
    if response["state"] != "RETURN":
        if response["state"] not in ("LIMIT", "ERROR", "INFRA_FAILURE"):
            raise ValueError("invalid public check state")
        return PublicResult(response["state"], {})
    actual = response["value"]
    if matches(function, example, actual):
        return PublicResult("PASS", {})
    return PublicResult("FAIL", {"mismatch": {"actual": describe_value(actual),
                                              "expected": describe_value(example["expected"])}})
