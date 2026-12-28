"""Read pinned HumanEvalPack Python records as data. Only a guest may run them."""
import ast
import json
from pathlib import Path
import re
from textwrap import dedent

from .corpus import HERE, digest, evaluator_identity, sha256_bytes

COMMIT = "7980d99405b56c9745d51040cabbd9e86a056397"
PATH = "data/python/data/humanevalpack.jsonl"
URL = f"https://huggingface.co/datasets/bigcode/humanevalpack/resolve/{COMMIT}/{PATH}"
JSONL_SHA256 = "b1376d72be4bd016a62ad043d9de3846edb8d63edf1222da802a31330c14c3a7"
BASELINE_SHA256 = "09e96a023fcf1fe49c9bc230a906c0c443f0b7291c21087cedecd47f97f8601b"
LICENSES = {
    "LICENSE.HumanEval": "bcba3de214851cce46ed5af42d6698044616eeace887c3231bc7a20474ab639e",
    "LICENSE.Octopack": "3b7c23d92d638156be8b3fbb40b702fe2585dd540f5c0d9de0ee5542145416e8",
}


def pinned(path, expected):
    data = path.read_bytes()
    if sha256_bytes(data) != expected:
        raise ValueError(f"{path.name} digest mismatch")
    return data


def stable(value):
    # Calibration used compact sorted JSON without the repository's trailing LF.
    return json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True)


def literal_rows(t):
    """Admit direct positional equality asserts with round-trippable JSON values."""
    rows = []
    for key in ('example_test', 'test'):
        raw = dedent(t[key])
        if t['task_id'] == 'Python/119' and key == 'example_test':
            # A duplicated solution body precedes the actual example checker.
            raw = raw[raw.index('def check(match_parens):'):]
        for stmt in ast.walk(ast.parse(raw)):
            if not isinstance(stmt, ast.Assert):
                continue
            x = stmt.test
            if not (isinstance(x, ast.Compare) and len(x.ops) == 1 and isinstance(x.ops[0], ast.Eq)):
                continue
            call = x.left
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                    and call.func.id == t['entry_point'] and not call.keywords):
                continue
            try:
                args = [ast.literal_eval(arg) for arg in call.args]
                expected = ast.literal_eval(x.comparators[0])
                if json.loads(stable([args, expected])) != [args, expected] or isinstance(expected, dict):
                    continue
            except (TypeError, ValueError):
                continue
            previous = next((r for r in rows if stable(r['args']) == stable(args)), None)
            if previous:
                if previous['expected'] != expected:
                    raise ValueError('conflicting upstream expected values')
                continue
            rows.append({'id': f'{key}-{stmt.lineno}', 'args': args, 'expected': expected,
                         'origin': key, 'source_line': stmt.lineno})
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('duplicate row ID')
    return rows


def sources(t):
    return [(t['declaration'] + t[key]).encode('utf-8') for key in ('buggy_solution', 'canonical_solution')]


def specification(task):
    """Keep requirements only. The pinned source uses several example formats."""
    task_id = task["task_id"]
    if task_id == "Python/130":
        # The worked calculation separates the recurrence and the requested output.
        return ("Return the first n + 1 terms starting at index zero. At index one the value is 3. "
                "At even indices i the value is 1 + i / 2. At odd indices i above one, sum the "
                "terms at indices i - 1, i - 2 and i + 1.")
    marker = r"(?im)^\s*(?:>>>|(?:for )?examples?\b|e\.g\.|" + re.escape(task["entry_point"]) + r"\()"
    spec = re.split(marker, task["docstring"], maxsplit=1)[0].strip().lstrip('"')
    if task_id == "Python/108":
        spec = spec.removesuffix(":") + "."
    elif task_id == "Python/123":
        spec = spec.split("\nNote:")[0] + " Stop at the first occurrence of 1."
    elif task_id == "Python/125":
        spec = spec.split(", ord(")[0] + " using zero-based alphabetical order."
    # Some tasks put input constraints after the worked examples.
    if "\nConstraints:" in task["docstring"]:
        spec += "\nConstraints:" + task["docstring"].split("\nConstraints:")[-1]
    if task_id == "Python/110":
        spec += "\nIt is assumed that the input lists will be non-empty."
    if task_id == "Python/151":
        spec += "\nIf the input list is empty, return 0."
    if not spec or re.search(r"(?i)>>>|\bexamples?\b|=>", spec):
        raise ValueError("unrecognized example syntax")
    return spec


def clean_source(task, source):
    if task["task_id"] == "Python/64":
        # Drop the unrelated module-level FIX note from both implementations.
        return source[source.index(b"def vowels_count("):]
    return source


def load(cohort):
    """Bind every admitted row and both implementations to the operator's WASI record."""
    cohort = Path(cohort)
    lines = pinned(cohort / "humanevalpack.jsonl", JSONL_SHA256).splitlines()
    notices = {name: pinned(cohort / name, sha) for name, sha in LICENSES.items()}
    record = json.loads(pinned(HERE / "humanevalpack-baseline.json", BASELINE_SHA256))
    observations = record.pop("observations")
    evaluator = evaluator_identity()
    if record != {"schema_version": 1, "commit": COMMIT, "url": URL, "sha256": JSONL_SHA256,
                  "guest_sha256": evaluator["source_hashes"]["guest_worker.txt"],
                  "profile": evaluator["wasi_profile"]} or len(observations) != len(lines):
        raise ValueError("HumanEvalPack calibration identity mismatch")
    selected = []
    excluded = []
    seen = set()
    for index, raw in enumerate(lines):
        task = json.loads(raw)
        key = task["task_id"]
        entry = observations[key]
        name = task["entry_point"]
        if key != f"Python/{index}" or entry["name"] != name:
            raise ValueError("HumanEvalPack inventory mismatch")
        reason = entry.get("skip")
        if not reason:
            rows = literal_rows(task)
            outcomes = entry["rows"]
            if (entry["case_digest"] != sha256_bytes(stable(rows).encode())
                    or entry["source_digests"] != [sha256_bytes(s) for s in sources(task)]
                    or set(outcomes) != {r["id"] for r in rows}):
                raise ValueError("HumanEvalPack row or source mismatch")
            if any(r["reference"] != "PASS" or r["original"] not in {"PASS", "FAIL", "ERROR"}
                   for r in outcomes.values()):
                raise ValueError("unusable calibration")
            passed = sum(r["original"] == "PASS" for r in outcomes.values())
            failed = sum(r["original"] == "FAIL" for r in outcomes.values())
            if not passed or not failed or passed + failed < 3:
                reason = "insufficient-independent-pass-fail-rows"
            elif name in seen:
                reason = "duplicate-entry-point"
        if reason:
            excluded.append({"function": name, "upstream_id": key, "reason": reason})
        else:
            seen.add(name)
            selected.append((task, rows, entry, sha256_bytes(raw)))
    if len(lines) != 164 or len(selected) != 100:
        raise ValueError("HumanEvalPack inventory drift")
    return notices, selected, excluded


def split_assignments(selected):
    ids = [task["task_id"] for task, *_ in selected]
    order = sorted(ids, key=lambda key: digest(["humanevalpack-split-v1", key]))
    return {key: "test" if i < 50 else "hidden" for i, key in enumerate(order)}
