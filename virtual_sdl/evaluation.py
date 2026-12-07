"""Post hoc evaluation. Only this module and the virtual laboratory read reference outcomes."""

from collections import Counter
from pathlib import Path
from typing import Mapping

import numpy as np
import torch

import lifsi_smoke
from beacon.metrics import GridPartition, Reachability
from virtual_sdl.history import read_history

PRIMARY_BINS = 8
BIN_COUNTS = (PRIMARY_BINS, 5, 10)


class ReachabilityEvaluator:
    """Occupied reference cells of accepted candidates over cells occupied by the whole pool."""

    def __init__(self, reference: Mapping[int, tuple[float, float]]):
        identifiers = sorted(reference)
        values = lifsi_smoke.to_log_outcomes(np.array([reference[i] for i in identifiers], dtype=float))
        lower, upper = values.min(axis=0), values.max(axis=0)
        if not np.all(upper > lower):
            raise ValueError("Each outcome needs a non-zero reference range")
        self._values = {identifier: values[row] for row, identifier in enumerate(identifiers)}
        everything = torch.tensor(values)
        self._metrics = {
            bins: Reachability.from_dataset(GridPartition(lower.tolist(), upper.tolist(), bins), everything)
            for bins in BIN_COUNTS
        }

    def reachable_cells(self, bins: int) -> int:
        return int(self._metrics[bins].normalizer)

    def reachability(self, candidate_ids: list[int], bins: int) -> float:
        if not candidate_ids:
            return 0.0
        return self._metrics[bins](torch.tensor(np.array([self._values[i] for i in candidate_ids])))

    def series(self, accepted_per_attempt: list[int | None], bins: int) -> list[float]:
        """Reachability after each attempt; ``None`` marks an attempt without an accepted result."""
        accepted: list[int] = []
        values = []
        for identifier in accepted_per_attempt:
            if identifier is not None:
                accepted.append(identifier)
            values.append(self.reachability(accepted, bins))
        return values


def load_lifsi_evaluator() -> ReachabilityEvaluator:
    reference = lifsi_smoke.load_reference()
    return ReachabilityEvaluator(
        {
            int(row[0]): (float(row[1]), float(row[2]))
            for row in reference[[lifsi_smoke.ID, *lifsi_smoke.OUTCOMES]].itertuples(index=False, name=None)
        }
    )


def evaluate_campaign(directory: Path, evaluator: ReachabilityEvaluator) -> dict:
    events = read_history(directory)
    configuration = next(e for e in events if e["event"] == "campaign_started")["configuration"]
    finished = [e for e in events if e["event"] == "campaign_finished"]
    states: dict[str, dict] = {}
    for event in events:
        if event["event"] == "state":
            states[event["attempt_id"]] = event
    attempts = [states[key] for key in sorted(states)]
    accepted = [a["candidate_id"] if a["state"] == "ACCEPTED" else None for a in attempts]
    accepted_ids = [identifier for identifier in accepted if identifier is not None]
    per_candidate = Counter(a["candidate_id"] for a in attempts)
    counts = Counter(a["state"] for a in attempts)
    retries = [a for a in attempts if a.get("candidate_attempt", 1) > 1]
    exhausted = [e for e in events if e["event"] == "retry_decision" and e["candidate_status"] == "EXHAUSTED"]
    failures = Counter(e["stage"] for e in events if e["event"] == "campaign_failed")
    return {
        "campaign_id": events[0]["campaign_id"],
        "method": configuration["method"],
        "seed": configuration["seed"],
        "status": finished[-1]["status"] if finished else "unfinished",
        "attempts": len(attempts),
        "attempt_budget": configuration["attempt_budget"],
        "within_budget": len(attempts) <= configuration["attempt_budget"],
        "accepted": len(accepted_ids),
        "states": dict(Counter(a["state"] for a in attempts)),
        "repeated_accepted_candidates": len(accepted_ids) - len(set(accepted_ids)),
        "most_attempts_on_one_candidate": max(per_candidate.values(), default=0),
        "termination_reason": finished[-1].get("termination_reason") if finished else None,
        "response_failures": counts["FAILED"],
        "invalid_observations": counts["REJECTED"],
        "retries": len(retries),
        "successful_retries": sum(a["state"] == "ACCEPTED" for a in retries),
        "exhausted_candidates": len(exhausted),
        "accepted_per_attempt": len(accepted_ids) / len(attempts) if attempts else None,
        "computational_failures": failures["planner"],
        "software_failures": failures["software"],
        "reachability": {
            f"{bins}x{bins}": {
                "reachable_cells": evaluator.reachable_cells(bins),
                "series": evaluator.series(accepted, bins),
                "series_by_accepted_count": evaluator.series(accepted_ids, bins),
                "final": evaluator.reachability(accepted_ids, bins),
            }
            for bins in BIN_COUNTS
        },
    }
