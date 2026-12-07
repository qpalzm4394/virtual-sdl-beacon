"""Shared records, experiment states and error types."""

from dataclasses import dataclass, field
from enum import Enum


class ValidationError(ValueError):
    """Candidate data or configuration is invalid."""


class RecipeError(ValueError):
    """A requested sample does not match the known candidate catalog."""


class InstrumentFailure(RuntimeError):
    """The (virtual) experiment equipment produced no measurement."""


class NumericalFailure(RuntimeError):
    """The planner could not compute a trustworthy decision. This is not an equipment failure."""

    def __init__(self, reasons: list[str], diagnostics: dict | None = None):
        super().__init__("; ".join(reasons))
        self.reasons = reasons
        self.diagnostics = diagnostics or {}


class InsufficientObservations(NumericalFailure):
    """A model-based planner has too few accepted observations to operate."""


class ProposalError(RuntimeError):
    """A planner proposed a candidate that may not be run."""


class State(str, Enum):
    PROPOSED = "PROPOSED"
    RUNNING = "RUNNING"
    MEASURED = "MEASURED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


ALLOWED_TRANSITIONS = {
    State.PROPOSED: {State.RUNNING},
    State.RUNNING: {State.MEASURED, State.FAILED},
    State.MEASURED: {State.ACCEPTED, State.REJECTED},
}


@dataclass(frozen=True)
class Recipe:
    candidate_id: int
    solvent: str
    molality: float


@dataclass(frozen=True)
class Sample:
    sample_id: str
    recipe: Recipe
    attempt_number: int = 0


@dataclass(frozen=True)
class Measurement:
    sample_id: str
    candidate_id: int
    solvent: str
    molality: float
    conductivity: float | None
    viscosity: float | None


@dataclass
class Attempt:
    attempt_id: str
    candidate_id: int
    candidate_index: int
    sample_id: str
    phase: str
    state: State = State.PROPOSED
    reasons: list[str] = field(default_factory=list)

    def advance(self, new_state: State) -> None:
        if new_state not in ALLOWED_TRANSITIONS.get(self.state, set()):
            raise RuntimeError(f"Illegal transition {self.state.value} -> {new_state.value} in {self.attempt_id}")
        self.state = new_state
