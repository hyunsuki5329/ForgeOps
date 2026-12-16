"""Recompute the publicly available pilot statistics without requiring model weights."""
from pathlib import Path

from tools.evaluation_contract.agreement import agreement
from tools.evaluation_contract.ratings import scores
from tools.evaluation_contract.storage import file_digest, loads, read, unseal


def test_pilot_and_all_reratings_cover_the_original_receipts():
    folder = Path(__file__).resolve().parents[2] / "artifacts/benchmark/quixbugs-dev-v1"
    ledger = folder / "runs.jsonl"
    rows = [loads(line) for line in ledger.read_bytes().splitlines()]
    expected = {row["evidence_sha256"] for row in rows}
    assert len(rows) == len(expected) == 50
    original = read(folder / "pilot.json")
    assert original["ledger_sha256"] == file_digest(ledger)
    previous = read(folder / "judge.json")
    original_judge = unseal(previous)
    study = None
    for version in range(1, 5):
        report = original if version == 1 else read(folder / f"rerating-v{version}.json")
        assert report["observations_sha256"] == original["observations_sha256"]
        if version > 1:
            prior = report["rerating"]
            assert prior["observations_sha256"] == original["observations_sha256"]
            assert prior["freeze_sha256"] == previous["sha256"]
            assert prior["rubric_sha256"] == unseal(previous)["rubric"]["sha256"]
            assert prior["required_pairs"] == len(expected)
            if study:
                assert prior["study_sha256"] == study
            study = report["study_sha256"]
            previous = report["freeze"]
            judge = unseal(previous)
            assert judge["rubric"]["sha256"] != prior["rubric_sha256"]
            for key in ("model", "secondary_model", "runner", "evaluator"):
                assert judge[key] == original_judge[key]
        ballots = report["ratings"]
        assert len(ballots) == len(expected)
        assert {b["receipt_sha256"] for b in ballots} == expected
        primary = [scores(b["primary"]) for b in ballots]
        secondary = {i: scores(b["secondary"]) for i, b in enumerate(ballots) if b["secondary"] is not None}
        assert len(secondary) == {1: 10, 2: 50, 3: 50, 4: 37}[version]
        if version == 4:
            failures = [b["secondary_failures"] for b in ballots if b["secondary"] is None]
            assert len(failures) == 13
            assert all(set(f) == {"reviewability"} and f["reviewability"]["reason"] == "ValueError"
                       for f in failures)
        assert agreement(primary, secondary) == report["agreement"]
