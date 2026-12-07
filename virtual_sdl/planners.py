"""Experiment planners. They see candidate inputs, accepted observations and a decision seed only."""

import math
import warnings
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import numpy as np
import torch
from botorch.exceptions.errors import ModelFittingError
from linear_operator.utils.errors import NanError, NotPSDError

from electrolyte_gp import BOUNDED_RESTART_FIT, NEIGHBOURS, FitPolicy, make_electrolyte_beacon
from virtual_sdl import numerics
from virtual_sdl.records import InsufficientObservations, NumericalFailure

OPERATING_FIT_POLICY = BOUNDED_RESTART_FIT
MINIMUM_MODEL_OBSERVATIONS = 2
TIE_RELATIVE_TOLERANCE = 1e-9
NEGATIVE_VARIANCE_TOLERANCE = 1e-8
COMPUTATION_ERRORS = (ModelFittingError, NanError, NotPSDError, torch.linalg.LinAlgError, ArithmeticError)


@dataclass(frozen=True)
class PlanningContext:
    inputs: torch.Tensor
    accepted_indices: tuple[int, ...]
    accepted_outcomes: np.ndarray
    eligible: np.ndarray
    decision_seed: int


@dataclass
class Proposal:
    index: int
    score: float | None = None
    diagnostics: dict = field(default_factory=dict)


class Planner(ABC):
    name: str

    @abstractmethod
    def propose(self, context: PlanningContext) -> Proposal:
        """Choose one eligible candidate index."""


class RandomPlanner(Planner):
    name = "random"

    def propose(self, context: PlanningContext) -> Proposal:
        generator = np.random.default_rng(context.decision_seed)
        return Proposal(int(generator.choice(np.flatnonzero(context.eligible))))


def fit_reasons(records: list[dict]) -> list[str]:
    reasons = []
    for output, record in enumerate(records):
        values = [*record["lengthscale"], record["outputscale"], record["noise_variance_standardized"]]
        values += [record["constant_mean_standardized"], record["outcome_mean"], record["outcome_sd"]]
        if not all(math.isfinite(value) for value in values):
            reasons.append(f"Non-finite hyperparameters for output {output}")
        if not record["objective_after"] >= record["objective_before"]:
            reasons.append(f"Final MAP objective is worse than the starting point for output {output}")
        results = record.get("optimizer_results")
        if results and results[-1]["status"] != "SUCCESS":
            reasons.append(f"Optimizer ended with status {results[-1]['status']} for output {output}")
    return reasons


class GaussianProcessPlanner(Planner):
    """Common handling of the verified independent isotropic Matern GPs and numerical failures."""

    def __init__(self, fit_policy: FitPolicy = OPERATING_FIT_POLICY):
        self.algorithm = make_electrolyte_beacon(fit_policy)

    def propose(self, context: PlanningContext) -> Proposal:
        if len(context.accepted_indices) < MINIMUM_MODEL_OBSERVATIONS:
            raise InsufficientObservations(
                [f"Only {len(context.accepted_indices)} accepted observations; at least {MINIMUM_MODEL_OBSERVATIONS} needed"]
            )
        train_x = context.inputs[list(context.accepted_indices)]
        train_y = torch.tensor(context.accepted_outcomes, dtype=torch.float64)
        self.algorithm.last_fit_records = []
        failure = None
        caught = []
        try:
            with torch.random.fork_rng(devices=[]), warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                torch.manual_seed(context.decision_seed)
                try:
                    proposal = self.select(context, train_x, train_y)
                except NumericalFailure as error:
                    failure = error.reasons, {}
                except COMPUTATION_ERRORS as error:
                    failure = (
                        [f"{type(error).__name__}: {error}"],
                        {
                            "fit_warnings_of_failed_fit": getattr(error, "fit_warnings", []),
                            "optimizer_results_of_failed_fit": getattr(error, "optimizer_results", []),
                            "restarts_of_failed_fit": getattr(error, "restarts", []),
                        },
                    )
        except Exception as error:
            error.captured_warnings = [numerics.describe_warning(record) for record in caught]
            raise
        records = self.algorithm.last_fit_records
        diagnostics = {
            "fits": records,
            "warnings": [numerics.describe_warning(record) for record in caught],
            "fit_retries": sum(record["optimization_warnings"] for record in records),
        }
        if failure:
            reasons, details = failure
            raise NumericalFailure(reasons, diagnostics | details)
        reasons = fit_reasons(records) + numerics.severe_reasons(diagnostics["warnings"])
        if reasons:
            raise NumericalFailure(reasons, diagnostics)
        proposal.diagnostics |= diagnostics
        return proposal

    @abstractmethod
    def select(self, context: PlanningContext, train_x: torch.Tensor, train_y: torch.Tensor) -> Proposal:
        """Fit the surrogate and score the pool."""


def near_maximum(scores: np.ndarray, eligible: np.ndarray) -> np.ndarray:
    best = scores[eligible].max()
    return np.flatnonzero(eligible & (scores >= best - TIE_RELATIVE_TOLERANCE * abs(best)))


class MaxVarPlanner(GaussianProcessPlanner):
    """Largest sum of latent posterior variances in the log10 outcome space, ties broken at random."""

    name = "maxvar"

    def select(self, context, train_x, train_y) -> Proposal:
        model = self.algorithm.fit(train_x, train_y)
        with torch.no_grad():
            variance = model.posterior(context.inputs).variance
        reasons = numerics.non_finite_reasons(posterior_variance=variance)
        if reasons:
            raise NumericalFailure(reasons)
        if float(variance.min()) < -NEGATIVE_VARIANCE_TOLERANCE:
            raise NumericalFailure([f"Negative posterior variance {float(variance.min()):.3e}"])
        scores = variance.sum(dim=-1).numpy()
        ties = near_maximum(scores, context.eligible)
        index = int(np.random.default_rng(context.decision_seed).choice(ties))
        self.last_model, self.last_scores = model, scores
        return Proposal(index, float(scores[index]), {"tied_candidates": len(ties), "tie_broken_at_random": len(ties) > 1})


class BeaconPlanner(GaussianProcessPlanner):
    """Official BEACON acquisition on a joint latent posterior sample with a denoised archive."""

    name = "beacon"

    def select(self, context, train_x, train_y) -> Proposal:
        index = self.algorithm.suggest(
            train_x, train_y, candidates=context.inputs, available=torch.tensor(context.eligible)
        )
        reasons = numerics.non_finite_reasons(
            archive=self.algorithm.last_archive,
            posterior_sample=self.algorithm.last_samples,
            acquisition_scores=self.algorithm.last_scores,
        )
        if reasons:
            raise NumericalFailure(reasons)
        scores = self.algorithm.last_scores.numpy()
        return Proposal(
            index,
            float(scores[index]),
            {
                "tied_candidates": len(near_maximum(scores, context.eligible)),
                "neighbours_used": min(NEIGHBOURS, len(train_x)),
                "sample_at_selection": self.algorithm.last_samples[index].tolist(),
            },
        )


PLANNERS = {planner.name: planner for planner in (RandomPlanner, MaxVarPlanner, BeaconPlanner)}


def make_planner(method: str, fit_policy: FitPolicy = OPERATING_FIT_POLICY) -> Planner:
    planner = PLANNERS[method]
    return planner(fit_policy) if issubclass(planner, GaussianProcessPlanner) else planner()
