"""Numerical warning classification. The policy was fixed before the Phase 2 campaigns."""

import re

import torch

SEVERE_JITTER = 1e-4
JITTER_PATTERN = re.compile(r"added jitter of ([0-9.]+e[-+]?[0-9]+)")


def describe_warning(record) -> str:
    return f"{record.category.__name__}: {record.message} ({record.filename}:{record.lineno})"


def severe_reasons(messages: list[str]) -> list[str]:
    """Reasons to abort, from warnings raised outside hyperparameter optimization."""
    reasons = []
    for message in messages:
        found = JITTER_PATTERN.search(message)
        if found and float(found.group(1)) >= SEVERE_JITTER:
            reasons.append(f"Cholesky needed jitter {found.group(1)} (limit below {SEVERE_JITTER:g})")
        if "symeig" in message.lower():
            reasons.append("Cholesky failed and an eigendecomposition fallback was used")
    return sorted(set(reasons))


def non_finite_reasons(**tensors: torch.Tensor) -> list[str]:
    return [f"Non-finite values in {name}" for name, values in tensors.items() if not bool(torch.isfinite(values).all())]
