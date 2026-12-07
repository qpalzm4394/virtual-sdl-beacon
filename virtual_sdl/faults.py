"""Fault injection for the virtual laboratory.

The schedule depends only on the campaign seed and the attempt number. The rates are assumed
test conditions, not measured equipment behaviour. Injected labels are kept by the laboratory
and never enter planner inputs, quality control or the campaign history.
"""

import math
from dataclasses import asdict, dataclass, replace
from enum import Enum
from typing import Callable

import numpy as np

from virtual_sdl.records import InstrumentFailure, Measurement, Recipe, Sample, ValidationError

FAULT_STREAM = 0xFA17
OUTCOME_NAMES = ("conductivity", "viscosity")
INVALID_VALUES = {"nan": math.nan, "inf": math.inf, "missing": None, "zero": 0.0, "negative": -1.0}


class FaultKind(str, Enum):
    NORMAL = "normal"
    RESPONSE_FAILURE = "response_failure"
    INVALID_OBSERVATION = "invalid_observation"


@dataclass(frozen=True)
class FaultRates:
    response_failure: float = 0.0
    invalid_observation: float = 0.0

    def __post_init__(self):
        rates = (self.response_failure, self.invalid_observation)
        if not all(math.isfinite(rate) and rate >= 0 for rate in rates) or sum(rates) > 1 + 1e-12:
            raise ValidationError(f"Fault rates must be non-negative and sum to at most 1: {rates}")

    @property
    def enabled(self) -> bool:
        return self.response_failure > 0 or self.invalid_observation > 0


@dataclass(frozen=True)
class InjectedFault:
    kind: FaultKind
    variant: str | None = None
    outcome: str | None = None


def scheduled_fault(seed: int, attempt_number: int, rates: FaultRates) -> InjectedFault:
    generator = np.random.default_rng(np.random.SeedSequence([seed, attempt_number, FAULT_STREAM]))
    draw = generator.random()
    variant = list(INVALID_VALUES)[generator.integers(len(INVALID_VALUES))]
    outcome = OUTCOME_NAMES[generator.integers(len(OUTCOME_NAMES))]
    if draw < rates.response_failure:
        return InjectedFault(FaultKind.RESPONSE_FAILURE)
    if draw < rates.response_failure + rates.invalid_observation:
        return InjectedFault(FaultKind.INVALID_OBSERVATION, variant, outcome)
    return InjectedFault(FaultKind.NORMAL)


class FaultInjectingLaboratory:
    """A virtual laboratory whose attempts may fail to respond or return an invalid value."""

    def __init__(self, laboratory, schedule: Callable[[int], InjectedFault]):
        self.laboratory = laboratory
        self.schedule = schedule
        self.injected: list[dict] = []

    @property
    def measured_candidate_ids(self) -> list[int]:
        return self.laboratory.measured_candidate_ids

    def validate_recipe(self, recipe: Recipe) -> None:
        self.laboratory.validate_recipe(recipe)

    def prepare(self, recipe: Recipe, sample_id: str, attempt_number: int) -> Sample:
        return self.laboratory.prepare(recipe, sample_id, attempt_number)

    def characterize(self, sample: Sample) -> Measurement:
        fault = self.schedule(sample.attempt_number)
        self.injected.append({"attempt_number": sample.attempt_number, "sample_id": sample.sample_id} | asdict(fault))
        if fault.kind is FaultKind.RESPONSE_FAILURE:
            raise InstrumentFailure("the virtual instrument returned no response")
        measurement = self.laboratory.characterize(sample)
        if fault.kind is FaultKind.INVALID_OBSERVATION:
            return replace(measurement, **{fault.outcome: INVALID_VALUES[fault.variant]})
        return measurement
