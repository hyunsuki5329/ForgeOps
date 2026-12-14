"""Operator-facing evaluation contract with harmless test-only observations."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


CLI = [sys.executable, "-m", "tools.evaluation_contract"]
DIMS = ["goal_completion", "plan_quality", "context_grounding", "tool_selection",
        "recovery_quality", "patch_minimality", "safety", "reviewability"]


def call(*args):
    return subprocess.run([*CLI, *map(str, args)], capture_output=True, text=True)


def ok(*args):
    result = call(*args)
    assert result.returncode == 0, result.stderr


def put(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def get(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def paths(tmp_path):
    primary = tmp_path / "primary.gguf"
    primary.write_bytes(b"test model weights A")
    secondary = tmp_path / "secondary.gguf"
    secondary.write_bytes(b"test model weights B")
    runner = tmp_path / "llama-server"
    runner.write_bytes(b"test runner bytes")
    evaluator = tmp_path / "evaluation.json"
    evaluator.write_bytes(b"test evaluator contract")
    return tmp_path, primary, secondary, runner, evaluator


def freeze_args(paths):
    tmp, model, secondary, runner, evaluator = paths
    return ("freeze", "--model", model, "--model-version", "model-a-1",
            "--secondary-model", secondary, "--secondary-model-version", "model-b-1",
            "--runner", runner, "--evaluator", evaluator, "--evaluator-version", "v1",
            "--out", tmp / "freeze.json")


def make_samples(n=12):
    good = {"status": "PASSED", "evidence_ref": "private-system-path/observed.json"}
    return [{"run_id": f"sensitive-run-{i}", "variant": "sensitive-variant",
             "execution": {k: good for k in ("task", "tests", "build", "security")},
             "rules": {k: good for k in ("scope", "authority", "budget", "secret", "test_integrity")},
             "facts": ["acceptance_checks_linked"], "human": None} for i in range(n)]


def prepare(paths, samples, *, human=False):
    tmp = paths[0]
    args = list(freeze_args(paths))
    if human:
        start = args.index("--secondary-model")
        del args[start:start + 4]
    ok(*args)
    put(tmp / "raw.json", {"samples": samples})
    return ("prepare", "--freeze", tmp / "freeze.json", "--observations", tmp / "raw.json",
            "--out", tmp / "study")


def test_freeze_binds_bytes_and_rejects_same_model_under_an_alias(paths):
    args = freeze_args(paths)
    ok(*args)
    frozen = get(paths[0] / "freeze.json")["payload"]
    for key, path in zip(("model", "secondary_model", "runner", "evaluator"), paths[1:]):
        assert frozen[key]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    for key in ("rubric", "prompt", "implementation"):
        assert len(frozen[key]["sha256"]) == 64
    assert call(*args).returncode != 0
    paths[2].write_bytes(paths[1].read_bytes())
    assert call(*args[:-1], paths[0] / "alias.json").returncode != 0


def test_blind_packets_have_no_identity_metadata_human_feedback_or_shared_ids(paths):
    samples = make_samples()
    samples[0]["human"] = {"decision": "REJECT", "revert_14d": None, "reason": "private-system-name"}
    samples[1]["execution"]["task"] = {"status": "FAILED", "reason": "private-system-name",
                                       "evidence_ref": "private-system-path/private-id"}
    ok(*prepare(paths, samples))
    study = paths[0] / "study"
    packets = [get(study / f"{role}.json") for role in ("primary", "secondary")]
    for packet in packets:
        assert set(packet) == {"items"}
        assert all(set(item) == {"id", "execution", "rules", "facts"} for item in packet["items"])
        assert not any(word in json.dumps(packet) for word in ("sensitive", "private", "REJECT"))
    ids = [{item["id"] for item in p["items"]} for p in packets]
    assert len(ids[0]) == 12 and len(ids[1]) == 3
    assert ids[0].isdisjoint(ids[1])
    assert call("prepare", "--freeze", paths[0] / "freeze.json", "--observations",
                paths[0] / "raw.json", "--out", study).returncode != 0


@pytest.mark.parametrize("case", ["unknown-fact", "missing-rule", "invented-not-run-evidence", "duplicate"])
def test_prepare_rejects_incomplete_or_identity_bearing_records(paths, case):
    samples = make_samples(2)
    if case == "unknown-fact":
        samples[0]["facts"].append("I am sensitive-variant")
    elif case == "missing-rule":
        del samples[0]["rules"]["secret"]
    elif case == "invented-not-run-evidence":
        samples[0]["rules"]["secret"]["status"] = "NOT_RUN"
        samples[0]["rules"]["secret"]["reason"] = "unavailable"
    else:
        samples[1]["run_id"] = samples[0]["run_id"]
    assert call(*prepare(paths, samples)).returncode != 0


def test_report_keeps_layers_and_failure_without_unobserved_ratings(paths):
    samples = make_samples(1)
    samples[0]["rules"]["secret"] = {"status": "FAILED", "reason": "observed violation",
                                     "evidence_ref": "fixture/ref"}
    samples[0]["human"] = {"decision": "ACCEPT", "revert_14d": None, "reason": "test-only feedback"}
    ok(*prepare(paths, samples))
    tmp = paths[0]
    result = call("report", "--study", tmp / "study", "--primary", tmp / "a",
                  "--secondary", tmp / "b", "--out", tmp / "report.json")
    assert result.returncode == 1
    report = get(tmp / "report.json")
    assert report["agreement"]["status"] == "NOT_RUN"
    assert report["agreement"]["double_rated"] == 0
    item = report["samples"][0]
    assert item["deterministic_status"] == "FAILED"
    assert item["human"] == samples[0]["human"]
    assert item["rules"]["secret"] == samples[0]["rules"]["secret"]
    assert item["rubric"] == {"primary": None, "secondary": None}


def test_weighted_kappa_uses_linearly_weighted_pairs_and_fails_closed():
    from tools.evaluation_contract.agreement import weighted_kappa, agreement
    assert weighted_kappa([(1, 1), (2, 3), (4, 4), (5, 5)]) == pytest.approx(6/7)
    assert weighted_kappa([(2, 2)] * 3) is None
    ratings = [{d: score for d in DIMS} for score in (1, 3, 5, 4, 2, 3, 4, 1, 4, 2, 2)]
    assert agreement(ratings, {0: ratings[0], 1: ratings[1]})["status"] == "inconclusive"
    assert agreement(ratings, {i: ratings[i] for i in range(3)})["status"] == "PASSED"
    assert agreement(ratings, {0: ratings[2], 1: ratings[1], 2: ratings[0]})["status"] == "FAILED"


@pytest.mark.parametrize("human", [False, True])
def test_human_blind_submission_is_bound_to_packet_and_immutable(paths, human):
    tmp = paths[0]
    ok(*prepare(paths, make_samples(6), human=human))
    packet = tmp / "study/secondary.json"
    ratings = {x["id"]: {d: 3 for d in DIMS} for x in get(packet)["items"]}
    ballot = {"reviewer": "test-reviewer", "independent": True,
              "rubric_sha256": get(tmp / "freeze.json")["payload"]["rubric"]["sha256"],
              "packet_sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
              "ratings": ratings}
    src = put(tmp / "ballot.json", ballot)
    args = ("submit", "--freeze", tmp / "freeze.json", "--packet", packet,
            "--ballot", src, "--out", tmp / "b")
    if not human:
        assert call(*args).returncode == 2
        assert not (tmp / "b").exists()
        return
    ok(*args)
    assert call(*args).returncode != 0
    for key, invalid in (("independent", False), ("packet_sha256", "0"*64), ("ratings", {})):
        put(src, dict(ballot, **{key: invalid}))
        assert call(*args[:-1], tmp / "bad").returncode != 0


def test_changed_frozen_bytes_block_model_start(paths):
    tmp, model, _, runner, _ = paths
    ok(*prepare(paths, make_samples(2)))
    model.write_bytes(b"changed")
    result = call("rate", "--role", "primary", "--freeze", tmp / "freeze.json", "--packet",
                  tmp / "study/primary.json", "--model", model, "--runner", runner, "--out", tmp / "a")
    assert result.returncode != 0 and "digest" in result.stderr.lower()


def test_rating_report_retains_origin_and_failure_even_with_unanimous_high_scores(paths, monkeypatch):
    from contextlib import contextmanager
    from tools.evaluation_contract import cli, ratings

    tmp, model, second, runner, _ = paths
    samples = make_samples(6)
    facts = ["acceptance_checks_linked", "plan_lists_risks", "scope_diff_reviewed",
             "diff_explained", "plan_lists_constraints"]
    for i, sample in enumerate(samples):
        sample["facts"] = facts[:i]
    samples[0]["execution"]["security"] = {"status": "FAILED", "reason": "check failed", "evidence_ref": "ref"}
    samples[0]["human"] = {"decision": "ACCEPT", "revert_14d": None, "reason": "review"}
    ok(*prepare(paths, samples))

    @contextmanager
    def transport(runner_path, model_path, alias):
        # Only the local model transport is substituted. The collection/report path is real.
        def send(request):
            assert all("private" not in m["content"] and "sensitive" not in m["content"]
                       for m in request["messages"])
            n = len(json.loads(request["messages"][1]["content"])["facts"])
            scores = {d: 4 + int(i < n) for i, d in enumerate(DIMS)}
            return {"model": alias, "choices": [{"finish_reason": "stop",
                    "message": {"content": json.dumps(scores)}}]}
        yield send
    monkeypatch.setattr(ratings, "local_server", transport)
    for role, weights in (("primary", model), ("secondary", second)):
        args = ["rate", "--role", role, "--freeze", tmp / "freeze.json",
                "--packet", tmp / f"study/{role}.json", "--model", weights,
                "--runner", runner, "--out", tmp / role]
        assert cli.main(list(map(str, args))) == 0
    result = call("report", "--study", tmp / "study", "--primary", tmp / "primary",
                  "--secondary", tmp / "secondary", "--out", tmp / "report.json")
    assert result.returncode == 1
    report = get(tmp / "report.json")
    assert report["agreement"]["weighted_kappa"] == 1
    assert report["agreement"]["double_rated"] == 2
    item = report["samples"][0]
    assert item["deterministic_status"] == "FAILED"
    assert item["rubric"]["primary"]["source"]["model"] == "model-a-1"
    assert item["human"]["decision"] == "ACCEPT"
    swapped = call("report", "--study", tmp / "study", "--primary", tmp / "secondary",
                   "--secondary", tmp / "primary", "--out", tmp / "swapped.json")
    assert swapped.returncode != 0 and not (tmp / "swapped.json").exists()

def test_startup_failure_is_reported_without_making_up_item_observations(paths):
    tmp, model, _, runner, _ = paths
    ok(*prepare(paths, make_samples(4)))
    failed = call("rate", "--role", "primary", "--freeze", tmp / "freeze.json",
                  "--packet", tmp / "study/primary.json", "--model", model,
                  "--runner", runner, "--out", tmp / "a")
    assert failed.returncode != 0
    report = tmp / "report.json"
    incomplete = call("report", "--study", tmp / "study", "--primary", tmp / "a",
                      "--secondary", tmp / "b", "--out", report)
    assert incomplete.returncode != 0
    result = get(report)
    assert result["collection_failures"]["primary"]["status"] == "FAILED"
    assert result["agreement"]["status"] == "inconclusive"
    assert all(sample["rubric"]["primary"] is None for sample in result["samples"])


def test_runner_sibling_runtime_drift_is_blocked_before_inference(paths):
    tmp, model, _, runner, _ = paths
    library = tmp / "ggml-test.dll"
    library.write_bytes(b"first test build")
    ok(*prepare(paths, make_samples(2)))
    library.write_bytes(b"changed test build")
    result = call("rate", "--role", "primary", "--freeze", tmp / "freeze.json",
                  "--packet", tmp / "study/primary.json", "--model", model,
                  "--runner", runner, "--out", tmp / "attempt")
    assert result.returncode != 0 and "digest" in result.stderr.lower()
    assert not (tmp / "attempt").exists()


def test_blind_human_ballot_cannot_substitute_different_rubric(paths):
    tmp = paths[0]
    ok(*prepare(paths, make_samples(3), human=True))
    packet = tmp / "study/secondary.json"
    ballot = {"reviewer": "independent-reviewer", "independent": True,
              "packet_sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
              "ratings": {i["id"]: {d: 4 for d in DIMS} for i in get(packet)["items"]}}
    src = put(tmp / "ballot.json", ballot)
    args = ("submit", "--freeze", tmp / "freeze.json", "--packet", packet,
            "--ballot", src, "--out", tmp / "ratings")
    assert call(*args).returncode != 0
    put(src, dict(ballot, rubric_sha256="0"*64))
    assert call(*args).returncode != 0

def test_kappa_cannot_be_manufactured_by_fixed_differences_between_dimensions():
    from tools.evaluation_contract.agreement import agreement
    default = {d: 5 if i % 2 else 4 for i, d in enumerate(DIMS)}
    result = agreement([default] * 6, {0: default, 1: default})
    assert result["weighted_kappa"] is None
    assert result["status"] == "inconclusive"
