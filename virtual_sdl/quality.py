"""Basic quality control. No unvalidated physical ranges are applied to property values."""

import math
from numbers import Real

from virtual_sdl.records import Measurement, Sample


def inspect(measurement: Measurement, sample: Sample) -> list[str]:
    """Return the reasons to reject a measurement; an empty list means accepted."""
    recipe = sample.recipe
    reasons = []
    if measurement.sample_id != sample.sample_id:
        reasons.append("returned sample ID differs from the requested sample")
    if measurement.candidate_id != recipe.candidate_id:
        reasons.append("returned candidate ID differs from the requested candidate")
    if (measurement.solvent, measurement.molality) != (recipe.solvent, recipe.molality):
        reasons.append("returned composition differs from the requested recipe")
    for name, value in (("conductivity", measurement.conductivity), ("viscosity", measurement.viscosity)):
        if value is None:
            reasons.append(f"{name} is missing")
        elif isinstance(value, bool) or not isinstance(value, Real):
            reasons.append(f"{name} is not a number")
        elif not math.isfinite(value):
            reasons.append(f"{name} is not finite")
        elif value <= 0:
            reasons.append(f"{name} is not positive")
    return reasons
