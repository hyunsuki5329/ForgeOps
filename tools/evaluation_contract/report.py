"""Verify saved collections before joining observations to private run identities."""
import re

from .agreement import agreement
from .ratings import judge_request, model_source, scores
from .storage import digest, fields, file_digest, publish, read, require, unseal
from .study import ROLES, STATUSES, blind, check_packet, checked_freeze


def load_collection(folder, expected, frozen, packet):
    if not folder.exists():
        return {}, None
    header = unseal(read(folder / "collection.json"))
    fields(header, (*expected, "source"))
    require(all(header[k] == v for k, v in expected.items()), "wrong packet, freeze or reviewer role")
    source = header["source"]
    role = expected["role"]
    if role == "secondary" and source.get("kind") == "human_attestation":
        require(frozen["secondary_model"] is None, "secondary judge was frozen as a model")
        fields(source, ("kind", "reviewer", "independent", "ballot_sha256"))
        require(source["independent"] is True and source["reviewer"]
                and re.fullmatch("[a-f0-9]{64}", source["ballot_sha256"]), "invalid human attestation")
    else:
        require(source == model_source(frozen, role), "wrong frozen judge identity")
    items = {item["id"]: item for item in packet["items"]}
    allowed = {f"{token}.json" for token in items} | {"collection.json", "session_failure.json"}
    require(all(p.name in allowed for p in folder.iterdir()), "unbound rating record")
    collected = {}
    session_failure = None
    for token in [*items, "session_failure"]:
        path = folder / f"{token}.json"
        if not path.exists():
            continue
        item = unseal(read(path))
        require(item.get("id") == token and item.get("collection_sha256") == digest(header),
                "rating record provenance mismatch")
        base = {"id", "collection_sha256", "observed_at", "status"}
        if token == "session_failure":
            fields(item, base | {"reason"})
            require(item["status"] == "FAILED" and item["reason"], "invalid collection failure")
            session_failure = item
            continue
        if source["kind"] == "local_model":
            base.update(("request_sha256", "response_sha256"))
            request = judge_request(items[token], "local-rubric-judge")
            require(item.get("request_sha256") == digest(request), "recorded judge request mismatch")
        if item.get("status") == "RATED":
            fields(item, base | {"scores"})
            scores(item["scores"])
            if source["kind"] == "local_model":
                require(re.fullmatch("[a-f0-9]{64}", item["response_sha256"]), "missing response digest")
        else:
            fields(item, base | {"reason"})
            require(item.get("status") == "FAILED" and item.get("reason"), "invalid rating observation")
        collected[token] = {**item, "source": source}
    return collected, session_failure


def precedence(sample):
    statuses = {check["status"] for layer in ("execution", "rules") for check in sample[layer].values()}
    for status in ("FAILED", "policy_blocked", "BASELINE_UNHEALTHY", "inconclusive", "NOT_RUN", "PASSED"):
        if status in statuses:
            return status
    raise ValueError(f"expected one of {STATUSES}")


def report(args):
    envelope = read(args.study / "private.json")
    study = unseal(envelope)
    frozen = checked_freeze(study["freeze"])
    samples = study["samples"]
    prior = study["rerating"]
    if prior is not None:
        require(prior["observations_sha256"] == study["observations_sha256"]
                and prior["required_pairs"] == len(samples)
                and prior["rubric_sha256"] != frozen["rubric"]["sha256"], "invalid re-rating binding")
    require(not study["mapping"]["primary"].keys() & study["mapping"]["secondary"].keys(),
            "reviewers share ballot identities")
    ratings, failures = {}, {}
    for role in ROLES:
        packet_path = args.study / f"{role}.json"
        packet = read(packet_path)
        check_packet(packet)
        packet_hash = study["packets"][role]
        require(file_digest(packet_path) == packet_hash, "study packet digest mismatch")
        mapping = study["mapping"][role]
        require(set(mapping) == {i["id"] for i in packet["items"]}, "study ballot mapping mismatch")
        required = len(samples) if role == "primary" or prior is not None else (len(samples) + 4) // 5
        require(len(mapping) == len(set(mapping.values())) == required
                and all(type(i) is int and 0 <= i < len(samples) for i in mapping.values()),
                "incomplete or duplicate sample allocation")
        for item in packet["items"]:
            require(item == blind(samples[mapping[item["id"]]], item["id"]), "ballot differs from observation")
        header = {"role": role, "packet_sha256": packet_hash, "freeze_sha256": study["freeze"]["sha256"]}
        records, failures[role] = load_collection(getattr(args, role), header, frozen, packet)
        ratings[role] = {mapping[t]: r for t, r in records.items()}
    joined = [{**s, "deterministic_status": precedence(s),
               "rubric": {r: ratings[r].get(i) for r in ROLES}} for i, s in enumerate(samples)]
    primary = [(ratings["primary"].get(i) or {}).get("scores") for i in range(len(samples))]
    secondary = {i: r["scores"] for i, r in ratings["secondary"].items() if r["status"] == "RATED"}
    result = agreement(primary, secondary)
    collection_failed = any(failures.values()) or any(
        r["status"] == "FAILED" for group in ratings.values() for r in group.values())
    if result["status"] != "FAILED" and collection_failed:
        result.update(status="inconclusive", reason="A judge collection or item failed. See immutable observations.")
    if prior is not None and result["double_rated"] != len(samples) and result["status"] == "PASSED":
        result.update(status="inconclusive", reason="Re-rating requires both reviewers for every scheduled sample.")
    output = {"contract": "VG-017", "study_sha256": envelope["sha256"],
              "freeze": study["freeze"], "observations_sha256": study["observations_sha256"],
              "rerating": prior, "agreement": result, "collection_failures": failures, "samples": joined}
    publish(args.out, output)
    if result["status"] == "FAILED" or any(s["deterministic_status"] == "FAILED" for s in joined):
        return 1
    if result["status"] != "PASSED" or any(s["deterministic_status"] != "PASSED" for s in joined):
        return 2
    return 0
