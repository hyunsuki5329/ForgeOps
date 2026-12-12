"""Linear weighted Cohen's kappa with exact arithmetic at the decision threshold."""
from collections import Counter
from fractions import Fraction

from .materials import DIMENSIONS


def disagreements(pairs):
    if not pairs:
        return 0, 0
    left, right = (Counter(scores) for scores in zip(*pairs))
    expected = sum(abs(a - b) * na * nb for a, na in left.items() for b, nb in right.items())
    observed = sum(abs(a - b) for a, b in pairs) * len(pairs)
    return observed, expected


def weighted_kappa(pairs):
    observed, expected = disagreements(pairs)
    return 1 - Fraction(observed, expected) if expected else None


def agreement(primary, secondary):
    paired = [(primary[i], other) for i, other in secondary.items() if primary[i] is not None]
    by_axis = {axis: [(a[axis], b[axis]) for a, b in paired] for axis in DIMENSIONS}
    # Every paired sample has all eight axes. Estimate chance disagreement inside
    # each dimension before summing; fixed differences between axes give no signal.
    observed, expected = map(sum, zip(*(disagreements(group) for group in by_axis.values())))
    kappa = 1 - Fraction(observed, expected) if expected else None
    axes = {axis: weighted_kappa(group) for axis, group in by_axis.items()}
    if not any(primary):
        status, reason = "NOT_RUN", "No complete primary rating."
    elif len(paired) * 5 < len(primary) or any(score is None for score in primary):
        status, reason = "inconclusive", "Primary coverage or 20 percent independent overlap incomplete."
    elif kappa is None:
        status, reason = "inconclusive", "Kappa undefined due to zero expected disagreement."
    elif kappa < Fraction(3, 5):
        status, reason = "FAILED", "Revise the rubric and independently re-rate affected samples."
    else:
        status, reason = "PASSED", "Independent coverage and agreement thresholds met."
    return {"status": status, "reason": reason, "scheduled": len(primary),
            "primary_rated": sum(item is not None for item in primary), "double_rated": len(paired),
            "weighting": "linear", "unit": "sample, expected disagreement stratified by dimension",
            "weighted_kappa": None if kappa is None else float(kappa),
            "by_dimension": {d: None if v is None else float(v) for d, v in axes.items()}}
