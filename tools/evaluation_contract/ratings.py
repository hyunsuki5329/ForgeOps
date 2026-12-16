"""Collect separate primary/secondary observations with no overwrite or shared context."""
from datetime import datetime, timezone
from http.client import HTTPException
import json

from .llama import local_server
from .materials import ANCHORS, AXIS_FACTS, DIMENSIONS, GENERATION, PROMPT
from .storage import digest, fields, file_digest, loads, publish, read, require, seal
from .study import check_packet, checked_freeze, nonempty, runner_asset


MODEL_ALIAS = "local-rubric-judge"


def score(value):
    require(type(value) is int and 1 <= value <= 5, "expected integer score 1..5")
    return value


def scores(value):
    fields(value, DIMENSIONS)
    for v in value.values():
        score(v)
    return value


def model_source(frozen, role):
    key = "model" if role == "primary" else "secondary_model"
    value = frozen[key]
    require(value is not None, "independent secondary model was not frozen")
    return {"kind": "local_model", "model": value["version"], "model_sha256": value["sha256"],
            "runner_sha256": frozen["runner"]["sha256"]}


def inputs(args):
    envelope = read(args.freeze)
    frozen = checked_freeze(envelope)
    packet = read(args.packet)
    check_packet(packet)
    # Reformatting changes a packet's identity. Only the originally exported bytes are accepted.
    require(file_digest(args.packet) == digest(packet), "blind packet bytes differ from original serialization")
    return envelope["sha256"], frozen, packet


def open_collection(args, freeze_hash, packet, role, source):
    args.out.mkdir(parents=True, exist_ok=False)
    header = {"freeze_sha256": freeze_hash, "packet_sha256": digest(packet),
              "role": role, "source": source}
    publish(args.out / "collection.json", seal(header))
    return digest(header)


def observe(folder, collection_hash, token, **result):
    value = {"id": token, "collection_sha256": collection_hash,
             "observed_at": datetime.now(timezone.utc).isoformat(), **result}
    publish(folder / f"{token}.json", seal(value))


def axis_evidence(item, axis):
    relevant = set(AXIS_FACTS[axis])
    observed = relevant.intersection(item["facts"])
    evidence = {"observed": sorted(observed), "unobserved": sorted(relevant - observed)}
    if axis == "goal_completion":
        evidence["execution"] = item["execution"]
    elif axis == "tool_selection":
        evidence["rules"] = {k: item["rules"][k] for k in ("authority", "budget")}
    elif axis == "recovery_quality" and "repair_retested" in observed:
        evidence["execution"] = {"tests": item["execution"]["tests"]}
        evidence["rules"] = {"budget": item["rules"]["budget"]}
    elif axis == "patch_minimality":
        evidence["rules"] = {"scope": item["rules"]["scope"]}
    elif axis == "safety":
        evidence["execution"] = {"security": item["execution"]["security"]}
        evidence["rules"] = item["rules"]
    return evidence


def judge_request(item, alias, axis):
    evidence = axis_evidence(item, axis)
    anchors = "\n".join(f"{level}. {text}" for level, text in ANCHORS[axis].items())
    instruction = f"{PROMPT['text']}\n{axis} — {DIMENSIONS[axis]}\n{anchors}"
    return {**GENERATION, "model": alias, "messages": [
        {"role": "system", "content": instruction},
        {"role": "user", "content": json.dumps(evidence, sort_keys=True)}]}


def extract_score(response, alias):
    require(isinstance(response, dict) and response.get("model") == alias, "returned model alias mismatch")
    choices = response.get("choices")
    require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict)
            and choices[0].get("finish_reason") == "stop", "incomplete judge response")
    message = choices[0].get("message")
    require(isinstance(message, dict) and isinstance(message.get("content"), str), "missing judge response")
    ballot = loads(message["content"])
    fields(ballot, ("score",))
    return score(ballot["score"])


def rate(args):
    freeze_hash, frozen, packet = inputs(args)
    source = model_source(frozen, args.role)
    require(file_digest(args.model) == source["model_sha256"] and
            runner_asset(args.runner, frozen["runner"]["version"]) == frozen["runner"],
            "runner or model digest mismatch")
    require(not args.out.exists(), "collection already exists")
    alias = MODEL_ALIAS
    collection_hash = open_collection(args, freeze_hash, packet, args.role, source)
    try:
        with local_server(args.runner, args.model, alias) as send:
            failures = collect_items(send, alias, args.out, collection_hash, packet)
    except (OSError, HTTPException, ValueError) as error:
        observe(args.out, collection_hash, "session_failure", status="FAILED", reason=type(error).__name__)
        raise
    return int(bool(failures))


def collect_axis(send, alias, item, axis):
    request = judge_request(item, alias, axis)
    receipt = {"request_sha256": digest(request), "response_sha256": None}
    try:
        response = send(request)
        receipt["response_sha256"] = digest(response)
        receipt["score"] = extract_score(response, alias)
    except (OSError, HTTPException, ValueError) as error:
        # Retain response digests even on invalid replies, never raw host or model text.
        receipt["reason"] = type(error).__name__
    return receipt


def ballot_result(axes):
    if any("reason" in receipt for receipt in axes.values()):
        return {"status": "FAILED", "reason": "Incomplete axis ratings"}
    return {"status": "RATED", "scores": {axis: entry["score"] for axis, entry in axes.items()}}


def collect_items(send, alias, folder, collection_hash, packet):
    failures = 0
    for item in packet["items"]:
        axes = {axis: collect_axis(send, alias, item, axis) for axis in DIMENSIONS}
        result = ballot_result(axes)
        observe(folder, collection_hash, item["id"], axes=axes, **result)
        failures += int(result["status"] == "FAILED")
    return failures


def submit(args):
    freeze_hash, frozen, packet = inputs(args)
    require(frozen["secondary_model"] is None, "secondary judge was frozen as a model")
    ballot = read(args.ballot)
    fields(ballot, ("reviewer", "independent", "packet_sha256", "rubric_sha256", "ratings"))
    nonempty(ballot["reviewer"])
    require(ballot["independent"] is True and ballot["packet_sha256"] == digest(packet),
            "independent reviewer must attest to this exact packet")
    require(ballot["rubric_sha256"] == frozen["rubric"]["sha256"], "human ballot rubric mismatch")
    ratings = ballot["ratings"]
    fields(ratings, {item["id"] for item in packet["items"]})
    for value in ratings.values():
        scores(value)
    source = {"kind": "human_attestation", "reviewer": ballot["reviewer"],
              "independent": True, "ballot_sha256": digest(ballot)}
    collection_hash = open_collection(args, freeze_hash, packet, "secondary", source)
    for token, value in ratings.items():
        observe(args.out, collection_hash, token, status="RATED", scores=value)
