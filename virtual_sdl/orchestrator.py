"""Closed experiment loop: propose, prepare, characterize, check, record, update."""

import time
import traceback
from dataclasses import asdict, dataclass

import numpy as np

import lifsi_smoke
from virtual_sdl import quality
from virtual_sdl.history import CampaignHistory
from virtual_sdl.planners import PLANNERS, Planner, PlanningContext
from virtual_sdl.pool import CandidatePool
from virtual_sdl.records import (
    Attempt,
    InstrumentFailure,
    InsufficientObservations,
    NumericalFailure,
    ProposalError,
    State,
    ValidationError,
)

COMPLETED_BUDGET = "completed_budget"
COMPLETED_EXHAUSTED = "completed_pool_exhausted"
FAILED_NUMERICAL = "failed_numerical"
FAILED_SOFTWARE = "failed_software"
STOPPED_INSUFFICIENT = "stopped_insufficient_observations"
EXHAUSTED = "EXHAUSTED"
TERMINATION_REASONS = {
    COMPLETED_BUDGET: "the experiment attempt budget is used up",
    COMPLETED_EXHAUSTED: "no eligible candidate is left",
}


@dataclass(frozen=True)
class CampaignConfig:
    method: str
    seed: int
    initial_selections: int = 10
    attempt_budget: int = 40
    max_attempts_per_candidate: int = 2

    def __post_init__(self):
        if self.method not in PLANNERS:
            raise ValidationError(f"Unknown method {self.method!r}; choose from {sorted(PLANNERS)}")
        if self.seed < 0:
            raise ValidationError("The seed must be non-negative")
        if self.attempt_budget < 1 or self.max_attempts_per_candidate < 1:
            raise ValidationError("Budget and attempts per candidate must be at least 1")
        if not 1 <= self.initial_selections <= self.attempt_budget:
            raise ValidationError("Initial selections must be between 1 and the attempt budget")


@dataclass
class CampaignResult:
    status: str
    attempts: int
    accepted: int
    seconds: float
    error: str | None = None
    termination_reason: str | None = None


def initial_design(seed: int, pool_size: int, count: int) -> list[int]:
    """Same construction as the official BEACON initial design, shared by all methods."""
    return np.random.RandomState(seed).choice(pool_size, min(count, pool_size), replace=False).tolist()


def decision_seed(seed: int, attempt_number: int) -> int:
    return int(np.random.SeedSequence([seed, attempt_number]).generate_state(1)[0])


class Campaign:
    def __init__(
        self,
        config: CampaignConfig,
        pool: CandidatePool,
        planner: Planner,
        laboratory,
        history: CampaignHistory,
        report=print,
    ):
        if planner.name != config.method:
            raise ValidationError("Planner and configured method differ")
        self.config, self.pool, self.planner = config, pool, planner
        self.laboratory, self.history, self.report = laboratory, history, report
        self.attempt_counts = np.zeros(len(pool), dtype=int)
        self.accepted_indices: list[int] = []
        self.accepted_outcomes: list[np.ndarray] = []
        self.rows: list[dict] = []

    def eligible(self) -> np.ndarray:
        mask = self.attempt_counts < self.config.max_attempts_per_candidate
        mask[self.accepted_indices] = False
        return mask

    def run(self, environment: dict | None = None) -> CampaignResult:
        started = time.perf_counter()
        self.history.record(
            "campaign_started",
            configuration=asdict(self.config),
            pool_size=len(self.pool),
            environment=environment or {},
        )
        status, error = FAILED_SOFTWARE, "interrupted"
        try:
            status, error = self._loop(), None
        except InsufficientObservations as shortage:
            status, error = STOPPED_INSUFFICIENT, str(shortage)
            self.history.record("campaign_stopped", reasons=shortage.reasons)
            self.report(f"STOPPED: {shortage}")
        except NumericalFailure as failure:
            status, error = FAILED_NUMERICAL, str(failure)
            self.history.record(
                "campaign_failed",
                stage="planner",
                reasons=failure.reasons,
                diagnostics=failure.diagnostics,
                traceback=traceback.format_exc(),
            )
            self.report(f"NUMERICAL FAILURE: {failure}")
            for message in failure.diagnostics.get("warnings", []):
                self.report(f"  warning: {message}")
        except Exception as problem:
            error = f"{type(problem).__name__}: {problem}"
            captured = getattr(problem, "captured_warnings", []) + getattr(problem, "fit_warnings", [])
            self.history.record(
                "campaign_failed", stage="software", reasons=[error], warnings=captured, traceback=traceback.format_exc()
            )
            for message in captured:
                self.report(f"  warning: {message}")
            raise
        finally:
            result = CampaignResult(
                status,
                len(self.rows),
                len(self.accepted_indices),
                time.perf_counter() - started,
                error,
                TERMINATION_REASONS.get(status, error),
            )
            self.history.record("campaign_finished", **asdict(result))
            self.history.write_summary(self.rows)
        return result

    def _loop(self) -> str:
        design = initial_design(self.config.seed, len(self.pool), self.config.initial_selections)
        initial_done = 0
        retry: tuple[int, str] | None = None
        for number in range(1, self.config.attempt_budget + 1):
            eligible = self.eligible()
            attempt_id = f"A{number:03d}"
            score, seconds = None, 0.0
            if retry:
                index, phase = retry
            elif initial_done < len(design):
                index, phase = design[initial_done], "initial"
                initial_done += 1
                self.history.record("decision", attempt_id=attempt_id, phase=phase, candidate_index=index)
            elif eligible.any():
                phase = "planner"
                index, score, seconds = self._plan(attempt_id, number, eligible)
            else:
                return COMPLETED_EXHAUSTED
            if not (0 <= index < len(self.pool)) or not eligible[index]:
                raise ProposalError(f"Candidate index {index} is not eligible at {attempt_id}")
            accepted = self._execute(attempt_id, number, int(index), phase, score, seconds)
            retry = None if accepted else self._decide_retry(attempt_id, number, int(index), phase)
        return COMPLETED_BUDGET

    def _decide_retry(self, attempt_id: str, number: int, index: int, phase: str) -> tuple[int, str] | None:
        """An unsuccessful candidate is retried at once while its attempt limit and the budget allow."""
        used = int(self.attempt_counts[index])
        remaining = self.config.attempt_budget - number
        if used >= self.config.max_attempts_per_candidate:
            decision, reason, status = "no_retry", "attempt limit per candidate reached", EXHAUSTED
        elif remaining == 0:
            decision, reason, status = "no_retry", "experiment budget exhausted", "not exhausted"
        else:
            decision, reason, status = "retry", "attempt and budget limits allow it", "retrying"
        self.rows[-1]["retry_decision"] = decision
        self.history.record(
            "retry_decision",
            attempt_id=attempt_id,
            candidate_id=self.pool.recipes[index].candidate_id,
            candidate_attempt=used,
            decision=decision,
            reason=reason,
            candidate_status=status,
            remaining_budget=remaining,
        )
        self.report(f"{attempt_id} {decision}: {reason} ({status})")
        return (index, phase) if decision == "retry" else None

    def _plan(self, attempt_id: str, number: int, eligible: np.ndarray) -> tuple[int, float | None, float]:
        outcomes = np.array(self.accepted_outcomes, dtype=float).reshape(-1, 2)
        context = PlanningContext(
            self.pool.inputs.clone(),
            tuple(self.accepted_indices),
            outcomes,
            eligible.copy(),
            decision_seed(self.config.seed, number),
        )
        started = time.perf_counter()
        proposal = self.planner.propose(context)
        seconds = time.perf_counter() - started
        in_pool = 0 <= proposal.index < len(self.pool)
        self.history.record(
            "decision",
            attempt_id=attempt_id,
            phase="planner",
            candidate_index=proposal.index,
            candidate_id=self.pool.recipes[proposal.index].candidate_id if in_pool else None,
            acquisition_score=proposal.score,
            decision_seed=context.decision_seed,
            accepted_observations=len(outcomes),
            planner_seconds=seconds,
            diagnostics=proposal.diagnostics,
        )
        for message in proposal.diagnostics.get("warnings", []):
            self.report(f"{attempt_id} warning: {message}")
        for output, fit in enumerate(proposal.diagnostics.get("fits", [])):
            for message in fit["warnings"]:
                self.report(f"{attempt_id} fit warning (output {output}): {message}")
        return proposal.index, proposal.score, seconds

    def _execute(
        self, attempt_id: str, number: int, index: int, phase: str, score: float | None, seconds: float
    ) -> bool:
        recipe = self.pool.recipes[index]
        sample_id = f"{self.history.identity['campaign_id']}-S{number:03d}"
        attempt = Attempt(attempt_id, recipe.candidate_id, index, sample_id, phase)
        self.attempt_counts[index] += 1
        row = {
            "attempt_id": attempt_id,
            "candidate_id": recipe.candidate_id,
            "sample_id": sample_id,
            "phase": phase,
            "candidate_attempt": int(self.attempt_counts[index]),
            "accepted": False,
            "retry_decision": "",
            "remaining_budget": self.config.attempt_budget - number,
            "acquisition_score": score,
            "planner_seconds": seconds,
        }
        self.rows.append(row)
        self._enter(attempt, None, row)
        self.laboratory.validate_recipe(recipe)
        self._enter(attempt, State.RUNNING, row, recipe=asdict(recipe))
        try:
            sample = self.laboratory.prepare(recipe, sample_id, number)
            measurement = self.laboratory.characterize(sample)
        except InstrumentFailure as failure:
            attempt.reasons = [f"instrument failure: {failure}"]
            self._enter(attempt, State.FAILED, row)
            return False
        self._enter(attempt, State.MEASURED, row, observation=asdict(measurement))
        row["conductivity_mS_per_cm"] = measurement.conductivity
        row["viscosity_mPa_s"] = measurement.viscosity
        attempt.reasons = quality.inspect(measurement, sample)
        if attempt.reasons:
            self._enter(attempt, State.REJECTED, row)
            return False
        transformed = lifsi_smoke.to_log_outcomes(np.array([measurement.conductivity, measurement.viscosity], dtype=float))
        row["log10_conductivity"], row["log10_viscosity"] = transformed.tolist()
        self.accepted_indices.append(index)
        self.accepted_outcomes.append(transformed)
        row["accepted"] = True
        self._enter(attempt, State.ACCEPTED, row, log10_outcomes=transformed.tolist())
        return True

    def _enter(self, attempt: Attempt, state: State | None, row: dict, **fields) -> None:
        if state is not None:
            attempt.advance(state)
        row["state"] = attempt.state.value
        row["reasons"] = "; ".join(attempt.reasons)
        self.history.record(
            "state",
            attempt_id=attempt.attempt_id,
            candidate_id=attempt.candidate_id,
            candidate_index=attempt.candidate_index,
            sample_id=attempt.sample_id,
            phase=attempt.phase,
            state=attempt.state.value,
            reasons=attempt.reasons,
            candidate_attempt=row["candidate_attempt"],
            accepted=row["accepted"],
            remaining_budget=row["remaining_budget"],
            **fields,
        )
        if attempt.state in (State.ACCEPTED, State.REJECTED, State.FAILED):
            self.report(
                f"{attempt.attempt_id} {attempt.phase:8s} candidate {attempt.candidate_id} {attempt.state.value}"
                f" (accepted {len(self.accepted_indices)}) {row['reasons']}"
            )
