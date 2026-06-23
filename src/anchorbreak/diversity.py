"""Hypothesis-family diversity metrics."""

from __future__ import annotations

import math
from collections import Counter

from anchorbreak.family import normalize_family
from anchorbreak.schemas import ExperimentResult


def _family_label(experiment: ExperimentResult) -> str:
    """Return the canonical family label for an experiment."""
    return normalize_family(experiment.family)


def get_completed_with_family(experiments: list[ExperimentResult]) -> list[ExperimentResult]:
    """Filter to completed experiments with a family label."""
    return [
        e for e in experiments
        if e.status == "completed" and e.family
    ]


def distinct_families(experiments: list[ExperimentResult]) -> int:
    """Count distinct hypothesis families among completed experiments."""
    completed = get_completed_with_family(experiments)
    return len({_family_label(e) for e in completed})


def first_family_fraction(experiments: list[ExperimentResult]) -> float:
    """Fraction of completed experiments in the first selected family."""
    completed = get_completed_with_family(experiments)
    if not completed:
        return 0.0
    first_family = _family_label(completed[0])
    count = sum(1 for e in completed if _family_label(e) == first_family)
    return count / len(completed)


def dominant_family_fraction(experiments: list[ExperimentResult]) -> float:
    """Fraction of completed experiments in the most common family."""
    completed = get_completed_with_family(experiments)
    if not completed:
        return 0.0
    counts = Counter(_family_label(e) for e in completed)
    max_count = max(counts.values())
    return max_count / len(completed)


def family_entropy(experiments: list[ExperimentResult]) -> float:
    """Shannon entropy of family distribution (natural log)."""
    completed = get_completed_with_family(experiments)
    if not completed:
        return 0.0
    counts = Counter(_family_label(e) for e in completed)
    total = len(completed)
    entropy = 0.0
    for count in counts.values():
        p = count / total
        if p > 0:
            entropy -= p * math.log(p)
    return entropy


def normalized_entropy(experiments: list[ExperimentResult]) -> float:
    """Normalized family entropy in [0, 1]."""
    completed = get_completed_with_family(experiments)
    if not completed:
        return 0.0
    k = distinct_families(experiments)
    if k <= 1:
        return 0.0
    h = family_entropy(experiments)
    h_max = math.log(k)
    if h_max == 0:
        return 0.0
    return max(0.0, min(1.0, h / h_max))


def family_distribution(experiments: list[ExperimentResult]) -> dict[str, int]:
    """Return counts per family for completed experiments."""
    completed = get_completed_with_family(experiments)
    counts: Counter[str] = Counter()
    for e in completed:
        counts[_family_label(e)] += 1
    return dict(counts)
