"""Small synthetic laboratory shared by the Phase 2 tests."""

from pathlib import Path

import lifsi_smoke
import numpy as np
import pytest
import torch

from virtual_sdl.history import CampaignHistory, read_history
from virtual_sdl.laboratory import VirtualLaboratory
from virtual_sdl.orchestrator import Campaign, CampaignConfig
from virtual_sdl.planners import make_planner
from virtual_sdl.pool import CandidatePool
from virtual_sdl.records import Recipe

SOLVENTS = ["A", "B", "C"]
MOLALITIES = [0.5, 1.5, 2.5, 3.5]
CONDUCTIVITY_OFFSET = {"A": 1.0, "B": 0.2, "C": -0.5}
VISCOSITY_OFFSET = {"A": -0.2, "B": 0.5, "C": 1.1}
METHODS = ["random", "maxvar", "beacon"]

requires_raw_data = pytest.mark.skipif(not lifsi_smoke.RAW_PATH.exists(), reason="raw OEDB file is not available")


def synthetic_pool() -> CandidatePool:
    compositions = [(solvent, molality) for solvent in SOLVENTS for molality in MOLALITIES]
    recipes = tuple(Recipe(500 + i, solvent, molality) for i, (solvent, molality) in enumerate(compositions))
    rows = [[float(s == solvent) for s in SOLVENTS] + [(molality - 0.5) / 3.5] for solvent, molality in compositions]
    return CandidatePool(recipes, torch.tensor(rows, dtype=torch.float64))


def synthetic_reference(pool: CandidatePool) -> dict[int, tuple[float, float]]:
    return {
        r.candidate_id: (
            10 ** (CONDUCTIVITY_OFFSET[r.solvent] - 0.3 * r.molality),
            10 ** (VISCOSITY_OFFSET[r.solvent] + 0.4 * r.molality),
        )
        for r in pool.recipes
    }


def synthetic_laboratory(pool: CandidatePool, reference: dict | None = None) -> VirtualLaboratory:
    return VirtualLaboratory(pool.recipes, reference or synthetic_reference(pool))


def run_synthetic(directory: Path, method: str, laboratory=None, planner=None, **overrides):
    settings = {"method": method, "seed": 100, "initial_selections": 4, "attempt_budget": 8} | overrides
    config = CampaignConfig(**settings)
    pool = synthetic_pool()
    laboratory = laboratory or synthetic_laboratory(pool)
    history = CampaignHistory(directory, "test-campaign", method, config.seed)
    campaign = Campaign(config, pool, planner or make_planner(method), laboratory, history, report=lambda _: None)
    result = campaign.run()
    return result, campaign, read_history(directory)


def final_states(events: list[dict]) -> list[dict]:
    last = {}
    for event in events:
        if event["event"] == "state":
            last[event["attempt_id"]] = event
    return [last[key] for key in sorted(last)]


def decisions(events: list[dict]) -> list[tuple]:
    """Everything a campaign decided, without wall-clock values."""
    rows = []
    for event in events:
        if event["event"] != "decision":
            continue
        fits = event.get("diagnostics", {}).get("fits", [])
        hyperparameters = [{k: v for k, v in fit.items() if k != "seconds"} for fit in fits]
        rows.append((event["attempt_id"], event["candidate_index"], event.get("acquisition_score"), hyperparameters))
    return rows


def random_state_snapshot() -> torch.Tensor:
    return torch.random.get_rng_state().clone()


def outcomes_log10(pool: CandidatePool, indices: list[int]) -> np.ndarray:
    reference = synthetic_reference(pool)
    return np.log10(np.array([reference[pool.recipes[i].candidate_id] for i in indices]))
