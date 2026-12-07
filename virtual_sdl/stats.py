"""Trajectory aggregation and paired statistics with the seed as the unit."""

from typing import Mapping

import numpy as np


def pad_to_budget(series: list[float], budget: int, fill: float | None = None) -> list[float]:
    """Extend a trajectory to the budget with ``fill``, by default its last value (0 if empty)."""
    if len(series) > budget:
        raise ValueError(f"Trajectory of length {len(series)} exceeds the budget {budget}")
    if fill is None:
        fill = series[-1] if series else 0.0
    return list(series) + [fill] * (budget - len(series))


def area_under_curve(series: list[float]) -> float:
    return float(np.mean(series))


def describe(values: list[float]) -> dict:
    if not len(values):
        return {"n": 0, "mean": None, "sd": None, "median": None, "q25": None, "q75": None}
    array = np.asarray(values, dtype=float)
    q25, median, q75 = np.quantile(array, [0.25, 0.5, 0.75])
    return {
        "n": len(array),
        "mean": float(array.mean()),
        "sd": float(array.std(ddof=1)) if len(array) > 1 else None,
        "median": float(median),
        "q25": float(q25),
        "q75": float(q75),
    }


def bootstrap_mean_interval(
    differences: list[float], seed: int, resamples: int, confidence: float
) -> tuple[float | None, float | None]:
    """Percentile interval of the mean, resampling seeds with their pairing kept."""
    if len(differences) < 2:
        return None, None
    array = np.asarray(differences, dtype=float)
    indices = np.random.default_rng(seed).integers(len(array), size=(resamples, len(array)))
    tail = (1 - confidence) / 2
    lower, upper = np.quantile(array[indices].mean(axis=1), [tail, 1 - tail])
    return float(lower), float(upper)


def paired_summary(
    first: Mapping[int, float | None], second: Mapping[int, float | None], bootstrap: dict
) -> tuple[dict, dict[int, float]]:
    """Summary and per-seed values of first minus second over the seeds where both exist."""
    seeds = sorted(set(first) | set(second))
    differences = {
        seed: first[seed] - second[seed]
        for seed in seeds
        if first.get(seed) is not None and second.get(seed) is not None
    }
    values = list(differences.values())
    lower, upper = bootstrap_mean_interval(values, **bootstrap)
    zero = 1e-12
    summary = describe(values) | {
        "ci_low": lower,
        "ci_high": upper,
        "positive_seeds": sum(v > zero for v in values),
        "zero_seeds": sum(abs(v) <= zero for v in values),
        "negative_seeds": sum(v < -zero for v in values),
        "missing_seeds": " ".join(str(seed) for seed in seeds if seed not in differences),
    }
    return summary, differences
