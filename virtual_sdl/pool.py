"""Candidate inputs. This module never reads reference outcomes."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch

import lifsi_smoke
from virtual_sdl.records import Recipe, ValidationError

INPUT_COLUMNS = [lifsi_smoke.ID, lifsi_smoke.SOLVENT, lifsi_smoke.MOLALITY]
MOLALITY_BOUNDS = (lifsi_smoke.MOLALITY_MINIMUM, lifsi_smoke.MOLALITY_MINIMUM + lifsi_smoke.MOLALITY_RANGE)


@dataclass(frozen=True)
class CandidatePool:
    recipes: tuple[Recipe, ...]
    inputs: torch.Tensor

    def __post_init__(self):
        identifiers = [recipe.candidate_id for recipe in self.recipes]
        if not identifiers:
            raise ValidationError("The candidate pool is empty")
        if len(set(identifiers)) != len(identifiers):
            raise ValidationError("Candidate IDs are not unique")
        if self.inputs.ndim != 2 or len(self.inputs) != len(identifiers):
            raise ValidationError("Encoded inputs do not match the number of candidates")
        if self.inputs.dtype != torch.float64 or not bool(torch.isfinite(self.inputs).all()):
            raise ValidationError("Encoded inputs must be finite float64 values")
        rows = self.inputs.numpy()
        _, inverse, counts = np.unique(rows, axis=0, return_inverse=True, return_counts=True)
        if (counts > 1).any():
            repeated = [identifiers[i] for i in np.flatnonzero(counts[inverse.ravel()] > 1)]
            raise ValidationError(f"Encoded GP inputs are not unique for candidate IDs {repeated}")

    def __len__(self) -> int:
        return len(self.recipes)


def validate_candidate_table(table: pd.DataFrame) -> None:
    """Accept exactly the allowed input columns with usable identifiers and compositions."""
    if list(table.columns) != INPUT_COLUMNS:
        raise ValidationError(f"Candidate columns must be exactly {INPUT_COLUMNS}, got {list(table.columns)}")
    if table.isna().any().any():
        raise ValidationError("Candidate table has missing values")
    if not pd.api.types.is_integer_dtype(table[lifsi_smoke.ID]):
        raise ValidationError("Candidate IDs must be integers")
    if not table[lifsi_smoke.SOLVENT].map(lambda value: isinstance(value, str) and bool(value.strip())).all():
        raise ValidationError("Solvent names must be non-empty text")
    molality = table[lifsi_smoke.MOLALITY].to_numpy(dtype=float)
    low, high = MOLALITY_BOUNDS
    if not (np.isfinite(molality) & (molality >= low) & (molality <= high)).all():
        raise ValidationError(f"Molality must lie within the known candidate range {MOLALITY_BOUNDS}")


def recipes_from_table(table: pd.DataFrame) -> tuple[Recipe, ...]:
    return tuple(
        Recipe(int(identifier), str(solvent), float(molality))
        for identifier, solvent, molality in table[INPUT_COLUMNS].itertuples(index=False, name=None)
    )


def load_lifsi_pool() -> CandidatePool:
    table = lifsi_smoke.load_candidates()
    validate_candidate_table(table)
    return CandidatePool(recipes_from_table(table), lifsi_smoke.encode_inputs(table))
