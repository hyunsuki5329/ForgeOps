"""Collect separate primary/secondary observations with no overwrite or shared context."""
from datetime import datetime, timezone
from http.client import HTTPException
import json

from .llama import local_server
from .materials import DIMENSIONS, GENERATION, PROMPT, RUBRIC
from .storage import digest, fields, file_digest, loads, publish, read, require, seal
from .study import check_packet, checked_freeze, nonempty, runner_asset


def scores(value):
    fields(value, DIMENSIONS)
    require(all(type(v) is int and 1 <= v <= 5 for v in value.values()), "expected integer scores 1..5")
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


def judge_request(item, alias):
    evidence = {key: item[key] for key in ("execution", "rules", "facts")}
    return {**GENERATION, "model": alias, "messages": [
        {"role": "system", "content": PROMPT["text"] + "\n" + json.dumps(RUBRIC, sort_keys=True)},
        {"role": "user", "content": json.dumps(evidence, sort_keys=True)}]}


def extract_scores(response, alias):
    require(isinstance(response, dict) and response.get("model") == alias, "returned model alias mismatch")
    choices = response.get("choices")
    require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict)
            and choices[0].get("finish_reason") == "stop", "incomplete judge response")
    message = choices[0].get("message")
    require(isinstance(message, dict) and isinstance(message.get("content"), str), "missing judge response")
    return scores(loads(message["content"]))


def rate(args):
    freeze_hash, frozen, packet = inputs(args)
    source = model_source(frozen, args.role)
    require(file_digest(args.model) == source["model_sha256"] and
            runner_asset(args.runner, frozen["runner"]["version"]) == frozen["runner"],
            "runner or model digest mismatch")
    require(not args.out.exists(), "collection already exists")
    alias = "local-rubric-judge"
    collection_hash = open_collection(args, freeze_hash, packet, args.role, source)
    try:
        with local_server(args.runner, args.model, alias) as send:
            failures = collect_items(send, alias, args.out, collection_hash, packet)
    except (OSError, HTTPException, ValueError) as error:
        observe(args.out, collection_hash, "session_failure", status="FAILED", reason=type(error).__name__)
        raise
    return int(bool(failures))


def collect_items(send, alias, folder, collection_hash, packet):
    failures = 0
    for item in packet["items"]:
        request = judge_request(item, alias)
        response_digest = None
        try:
            response = send(request)
            response_digest = digest(response)
            result = {"status": "RATED", "scores": extract_scores(response, alias)}
        except (OSError, HTTPException, ValueError) as error:
            # No raw host or model text is copied into failure records.
            result = {"status": "FAILED", "reason": type(error).__name__}
            failures += 1
        observe(folder, collection_hash, item["id"], **result,
                request_sha256=digest(request), response_sha256=response_digest)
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
