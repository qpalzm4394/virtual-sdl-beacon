"""Software stand-in for sample preparation and characterization.

Characterization is a lookup of computational (MD) reference values. No robot motion,
synthesis or instrument physics is simulated.
"""

from typing import Mapping

import lifsi_smoke
from virtual_sdl.pool import recipes_from_table, validate_candidate_table
from virtual_sdl.records import Measurement, Recipe, RecipeError, Sample


class VirtualLaboratory:
    def __init__(self, recipes: tuple[Recipe, ...], reference: Mapping[int, tuple[float, float]]):
        self._catalog = {recipe.candidate_id: recipe for recipe in recipes}
        self._reference = dict(reference)
        missing = sorted(set(self._catalog) - set(self._reference))
        if missing:
            raise RecipeError(f"No reference values for candidate IDs {missing}")
        self._prepared: dict[str, Sample] = {}
        self._characterized: set[str] = set()
        self.measured_candidate_ids: list[int] = []

    def validate_recipe(self, recipe: Recipe) -> None:
        if self._catalog.get(recipe.candidate_id) != recipe:
            raise RecipeError(f"Recipe does not match the candidate catalog: {recipe}")

    def prepare(self, recipe: Recipe, sample_id: str, attempt_number: int = 0) -> Sample:
        self.validate_recipe(recipe)
        if not sample_id or sample_id in self._prepared:
            raise RecipeError(f"Sample ID must be new and non-empty: {sample_id!r}")
        self._prepared[sample_id] = Sample(sample_id, recipe, attempt_number)
        return self._prepared[sample_id]

    def characterize(self, sample: Sample) -> Measurement:
        """Return the reference values of the requested sample's candidate only."""
        if self._prepared.get(sample.sample_id) != sample or sample.sample_id in self._characterized:
            raise RecipeError(f"Sample was not prepared here or was already characterized: {sample.sample_id}")
        self._characterized.add(sample.sample_id)
        recipe = sample.recipe
        self.measured_candidate_ids.append(recipe.candidate_id)
        conductivity, viscosity = self._reference[recipe.candidate_id]
        return Measurement(
            sample.sample_id, recipe.candidate_id, recipe.solvent, recipe.molality, conductivity, viscosity
        )


def load_lifsi_laboratory() -> VirtualLaboratory:
    candidates = lifsi_smoke.load_candidates()
    validate_candidate_table(candidates)
    reference = lifsi_smoke.load_reference()
    values = {
        int(row[0]): (float(row[1]), float(row[2]))
        for row in reference[[lifsi_smoke.ID, *lifsi_smoke.OUTCOMES]].itertuples(index=False, name=None)
    }
    return VirtualLaboratory(recipes_from_table(candidates), values)
