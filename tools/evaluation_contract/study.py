"""Freeze inputs, validate four-layer observations, allocate anonymous ballot IDs."""
import hashlib
from pathlib import Path
import random
import re
import secrets

from .materials import FACTS, GENERATION, PROMPT, RUBRIC
from .storage import digest, fields, file_digest, loads, publish, read, require, seal, unseal

EXECUTION = ("task", "tests", "build", "security")
RULES = ("scope", "authority", "budget", "secret", "test_integrity")
STATUSES = ("PASSED", "FAILED", "NOT_RUN", "BASELINE_UNHEALTHY", "inconclusive", "policy_blocked")
ROLES = ("primary", "secondary")


def nonempty(value):
    require(isinstance(value, str) and value.strip(), "expected nonempty text")
    return value


def materials():
    sources = sorted(Path(__file__).parent.glob("*.py"))
    # Universal newlines keep a source checkout's identity stable on Windows and Linux.
    sources_hash = digest({p.name: p.read_text(encoding="utf-8") for p in sources})
    return {"implementation": {"version": "4.0", "sha256": sources_hash},
            "rubric": {"version": RUBRIC["version"], "sha256": digest(RUBRIC)},
            "prompt": {"version": PROMPT["version"], "sha256": digest(PROMPT)},
            "generation": GENERATION}


def asset(path, version):
    return {"version": nonempty(version), "sha256": file_digest(path)}


def runner_asset(path, version):
    binaries = [p for p in path.parent.iterdir() if p.is_file() and
                (p.suffix.lower() in (".dll", ".dylib", ".so") or ".so." in p.name)]
    return {**asset(path, version), "libraries": {p.name: file_digest(p) for p in binaries}}


def freeze(args):
    require(bool(args.secondary_model) == bool(args.secondary_model_version), "secondary model and version are a pair")
    model = asset(args.model, args.model_version)
    secondary = asset(args.secondary_model, args.secondary_model_version) if args.secondary_model else None
    if secondary:
        require(secondary["sha256"] != model["sha256"] and secondary["version"] != model["version"],
                "secondary judge requires a distinct model identity")
    frozen = {**materials(), "model": model, "secondary_model": secondary,
              "runner": runner_asset(args.runner, args.runner_version),
              "evaluator": asset(args.evaluator, args.evaluator_version)}
    publish(args.out, seal(frozen))


def checked_freeze(envelope):
    frozen = unseal(envelope)
    require(all(frozen.get(k) == v for k, v in materials().items()), "frozen evaluation materials changed")
    return frozen


def check_result(check):
    status = check.get("status") if isinstance(check, dict) else None
    require(status in STATUSES, "unknown check status")
    keys = {"status"}
    if status != "NOT_RUN":
        keys.add("evidence_ref")
    if status != "PASSED":
        keys.add("reason")
    fields(check, keys)
    for k in keys:
        nonempty(check[k])


def check_facts(facts):
    require(isinstance(facts, list) and all(isinstance(f, str) and f in FACTS for f in facts)
            and len(set(facts)) == len(facts), "facts must be unique public observation codes")


def check_sample(sample):
    fields(sample, ("run_id", "variant", "execution", "rules", "facts", "human"))
    nonempty(sample["run_id"])
    nonempty(sample["variant"])
    for layer, names in (("execution", EXECUTION), ("rules", RULES)):
        fields(sample[layer], names)
        for check in sample[layer].values():
            check_result(check)
    check_facts(sample["facts"])
    human = sample["human"]
    if human is not None:
        fields(human, ("decision", "revert_14d", "reason"))
        require(human["decision"] in ("ACCEPT", "REJECT", "REVISE"), "invalid human decision")
        require(human["revert_14d"] is None or
                (type(human["revert_14d"]) is bool and human["decision"] == "ACCEPT"),
                "14-day follow-up requires an accepted change")
        nonempty(human["reason"])


def blind(sample, token):
    return {"id": token, "facts": sorted(sample["facts"]),
            "execution": {k: sample["execution"][k]["status"] for k in EXECUTION},
            "rules": {k: sample["rules"][k]["status"] for k in RULES}}


def check_packet(packet):
    fields(packet, ("items",))
    items = packet["items"]
    require(isinstance(items, list) and items, "empty packet")
    seen = set()
    for item in items:
        fields(item, ("id", "facts", "execution", "rules"))
        token = item["id"]
        require(isinstance(token, str) and re.fullmatch(r"[0-9a-f]{32}", token) and token not in seen,
                "invalid or duplicate anonymous token")
        seen.add(token)
        check_facts(item["facts"])
        for layer, names in (("execution", EXECUTION), ("rules", RULES)):
            fields(item[layer], names)
            require(all(v in STATUSES for v in item[layer].values()), "invalid blind check")


def rerating(args, frozen, observations_sha256, samples):
    if args.rerate_study is None:
        require(args.expected_observations_sha256 is None, "expected digest requires a prior study")
        return None
    # A previous study may use a retired collector. Verify its seals without loading old code or ratings.
    envelope = read(args.rerate_study / "private.json")
    prior = unseal(envelope)
    previous = unseal(prior["freeze"])
    require(args.expected_observations_sha256 == observations_sha256 == prior["observations_sha256"]
            and digest(samples) == digest(prior["samples"]), "original observations or cohort changed")
    require(previous["rubric"]["sha256"] != frozen["rubric"]["sha256"], "re-rating requires a revised rubric")
    require(previous["evaluator"]["sha256"] == frozen["evaluator"]["sha256"], "original evaluator changed")
    return {"study_sha256": envelope["sha256"], "freeze_sha256": prior["freeze"]["sha256"],
            "rubric_sha256": previous["rubric"]["sha256"], "observations_sha256": observations_sha256,
            "required_pairs": len(samples)}


def prepare(args):
    envelope = read(args.freeze)
    frozen = checked_freeze(envelope)
    raw = args.observations.read_bytes()
    observations = loads(raw.decode("utf-8-sig"))
    fields(observations, ("samples",))
    samples = observations["samples"]
    require(isinstance(samples, list) and samples, "no scheduled samples")
    for sample in samples:
        check_sample(sample)
    require(len({s["run_id"] for s in samples}) == len(samples), "duplicate run identity")
    observations_sha256 = hashlib.sha256(raw).hexdigest()
    prior = rerating(args, frozen, observations_sha256, samples)
    rng = random.SystemRandom()
    secondary = list(range(len(samples))) if prior else rng.sample(range(len(samples)), (len(samples) + 4) // 5)
    packets, mapping = {}, {}
    for role, indexes in (("primary", list(range(len(samples)))), ("secondary", secondary)):
        rng.shuffle(indexes)
        mapping[role] = {secrets.token_hex(16): i for i in indexes}
        packets[role] = {"items": [blind(samples[i], token) for token, i in mapping[role].items()]}
    require(not mapping["primary"].keys() & mapping["secondary"].keys(), "ballot ID collision")
    manifest = {"freeze": envelope, "observations_sha256": observations_sha256, "rerating": prior,
                "samples": samples, "mapping": mapping, "packets": {r: digest(p) for r, p in packets.items()}}
    args.out.mkdir(parents=True, exist_ok=False)
    for role, packet in packets.items():
        publish(args.out / f"{role}.json", packet)
    # The final manifest is the commit marker for a fully prepared study.
    publish(args.out / "private.json", seal(manifest))
