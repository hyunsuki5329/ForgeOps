"""Freeze run identities and prospective precision and power assumptions."""

import hashlib
import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from statistics import NormalDist


ENDPOINTS = ("task_success", "regression_rate")
ARMS = ("full", "tool_only")
SPLITS = {"dev", "test", "hidden"}
STRATA = ("split", "task_type", "risk_stratum")
IDENTITIES = ("dataset", "model", "image", "policy", "verification_profile",
              "tool_schema", "budget", "evaluator", "judge", "rubric")
LOCK_VERSION = "forgeops-benchmark/1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def checksum(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def sha256(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def nonnegative_int(value):
    return type(value) is int and value >= 0


def timestamp(value):
    require(isinstance(value, str), "expected ISO 8601 timestamp with timezone")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(parsed.utcoffset() is not None, "timestamp requires a timezone")
    return parsed


def identity(value, key):
    require(isinstance(value, dict) and nonempty(value.get("version"))
            and sha256(value.get("sha256")), f"{key} requires a version and SHA-256")


def validate_cases(cases):
    require(isinstance(cases, list) and cases, "expected nonempty cases")
    seen_ids, seen_inputs, splits = set(), set(), set()
    for case in cases:
        require(isinstance(case, dict) and all(nonempty(case.get(k)) for k in ("id", *STRATA)),
                "case requires id, split, task_type and risk_stratum")
        require(case["split"] in SPLITS, "invalid split")
        require(case["id"] not in seen_ids, "duplicate case id")
        inputs = tuple(case.get(k) for k in ("snapshot_sha256", "contract_sha256",
                                              "visible_input_sha256"))
        require(all(sha256(v) for v in inputs), "case requires frozen snapshot, contract and input")
        require(inputs not in seen_inputs, "duplicate case input across the schedule")
        seen_inputs.add(inputs)
        seen_ids.add(case["id"])
        splits.add(case["split"])
    require(splits == SPLITS, "dataset requires dev, test and hidden splits")


def number(field, key, lower, upper, *, inclusive_lower=False):
    value = field[key]
    require(type(value) in (int, float) and math.isfinite(value), f"invalid number: {key}")
    valid = lower <= value if inclusive_lower else lower < value
    require(valid and value <= upper, f"{key} outside the supported range")
    return value


def power_design(plan):
    planning = plan["planning"]
    require(isinstance(planning, dict) and nonempty(planning.get("assumptions")),
            "supply a prospective rationale for effects and variance components")
    power = number(planning, "power", 0.5, 1)
    require(power < 1, "joint power must be below one")
    require(nonnegative_int(planning["bootstrap_seed"]), "invalid bootstrap seed")
    require(type(planning["bootstrap_resamples"]) is int and planning["bootstrap_resamples"] >= 1000,
            "at least 1000 bootstrap draws required")
    require(isinstance(planning["endpoints"], dict) and set(planning["endpoints"]) == set(ENDPOINTS),
            "both co-primary endpoints are required")

    primary = [c for c in plan["cases"] if c["split"] != "dev"]
    strata = Counter(tuple(c[field] for field in STRATA) for c in primary)
    repeats = len(plan["repeat_seeds"])
    normal = NormalDist()
    z95 = normal.inv_cdf(0.975)
    z_power = normal.inv_cdf((1 + power) / 2)
    endpoints = {}
    for key in ENDPOINTS:
        params = planning["endpoints"][key]
        effect = number(params, "effect", 0, 1)
        width = number(params, "target_ci_width", 0, 2)
        between = number(params, "between_case_sd", 0, 1, inclusive_lower=True)
        within = number(params, "within_case_sd", 0, 1, inclusive_lower=True)
        sd = math.sqrt(between**2 + within**2 / repeats)
        require(sd > 0, "positive anticipated variance required")
        n_power = math.ceil(((z95 + z_power) * sd / effect) ** 2)
        n_width = math.ceil((2 * z95 * sd / width) ** 2)
        endpoints[key] = {
            "required_for_power": n_power, "required_for_precision": n_width,
            "required_cases": max(n_power, n_width), "anticipated_case_delta_sd": sd,
            "anticipated_ci_width": 2 * z95 * sd / math.sqrt(len(primary)),
        }
    required = max(value["required_cases"] for value in endpoints.values())
    return {
        "primary_cases": len(primary), "repeats_per_case_variant": repeats,
        "required_primary_cases": required, "endpoints": endpoints,
        "strata": [dict(zip(STRATA, group), cases=n) for group, n in sorted(strata.items())],
        "adequate": len(primary) >= required and min(strata.values()) >= 2,
    }


def validate_plan(plan):
    require(isinstance(plan, dict), "expected plan object")
    for key in IDENTITIES:
        identity(plan.get(key), key)
    variants = plan["variants"]
    require(isinstance(variants, dict) and set(ARMS) <= set(variants)
            and set(variants) <= {*ARMS, "one_shot", "verify_only"}, "invalid variant set")
    for key, variant in variants.items():
        identity(variant, key)
    require(len({v["sha256"] for v in variants.values()}) == len(variants),
            "each arm requires a distinct implementation identity")
    seeds = plan["repeat_seeds"]
    require(isinstance(seeds, list) and len(seeds) >= 5 and all(nonnegative_int(s) for s in seeds)
            and len(set(seeds)) == len(seeds), "supply at least five distinct repeat seeds")
    validate_cases(plan["cases"])
    return power_design(plan)


def freeze(plan):
    design = validate_plan(plan)
    lock = {"schema_version": LOCK_VERSION, "frozen_at": datetime.now(timezone.utc).isoformat(),
            "plan": plan, "design": design}
    return dict(lock, lock_sha256=checksum(lock))


def check_lock(lock, expected_digest):
    require(isinstance(lock, dict) and lock.get("schema_version") == LOCK_VERSION,
            "unsupported lock format")
    require(lock.get("lock_sha256") == checksum({k: v for k, v in lock.items() if k != "lock_sha256"}),
            "lock digest mismatch")
    require(expected_digest == lock["lock_sha256"],
            "lock differs from externally pinned digest")
    require(timestamp(lock["frozen_at"]) <= datetime.now(timezone.utc), "future registration")
    require(lock["design"] == validate_plan(lock["plan"]), "locked design differs from plan")
