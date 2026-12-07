import math
from dataclasses import replace

import lifsi_smoke
import pandas as pd
import pytest
import torch
from sdl_fixtures import requires_raw_data, synthetic_laboratory, synthetic_pool, synthetic_reference

from virtual_sdl import quality
from virtual_sdl.pool import INPUT_COLUMNS, CandidatePool, load_lifsi_pool, validate_candidate_table
from virtual_sdl.records import Attempt, Measurement, Recipe, RecipeError, State, ValidationError


def small_table() -> pd.DataFrame:
    return pd.DataFrame(dict(zip(INPUT_COLUMNS, [[1, 2], ["A", "B"], [0.5, 4.0]])))


def test_pool_rejects_duplicate_ids():
    pool = synthetic_pool()
    recipes = (pool.recipes[0], replace(pool.recipes[1], candidate_id=pool.recipes[0].candidate_id), *pool.recipes[2:])
    with pytest.raises(ValidationError, match="IDs are not unique"):
        CandidatePool(recipes, pool.inputs)


def test_pool_rejects_duplicate_encoded_inputs_without_removing_them():
    pool = synthetic_pool()
    inputs = pool.inputs.clone()
    inputs[5] = inputs[2]
    with pytest.raises(ValidationError, match=r"not unique for candidate IDs \[502, 505\]"):
        CandidatePool(pool.recipes, inputs)


def test_pool_rejects_non_finite_inputs():
    pool = synthetic_pool()
    inputs = pool.inputs.clone()
    inputs[0, 0] = math.nan
    with pytest.raises(ValidationError, match="finite"):
        CandidatePool(pool.recipes, inputs)


def test_candidate_table_allows_only_input_columns():
    validate_candidate_table(small_table())
    with pytest.raises(ValidationError, match="exactly"):
        validate_candidate_table(small_table().assign(**{"Density (g/cm³)": [1.0, 1.1]}))


@pytest.mark.parametrize(
    ("column", "values"),
    [(0, [1.5, 2.0]), (1, ["A", " "]), (2, [0.5, 4.5]), (2, [0.5, math.nan])],
)
def test_candidate_table_rejects_invalid_identifiers_and_compositions(column, values):
    table = small_table()
    table[INPUT_COLUMNS[column]] = values
    with pytest.raises(ValidationError):
        validate_candidate_table(table)


@requires_raw_data
def test_lifsi_pool_has_208_unique_inputs_and_matches_phase1_encoding():
    lifsi_smoke.prepare_lifsi_files()
    pool = load_lifsi_pool()
    assert len(pool) == 208
    assert len({recipe.candidate_id for recipe in pool.recipes}) == 208
    assert len(torch.unique(pool.inputs, dim=0)) == 208
    assert sum(recipe.solvent == "SN" for recipe in pool.recipes) == 8
    assert torch.equal(pool.inputs, lifsi_smoke.encode_inputs(lifsi_smoke.load_candidates()))


def test_laboratory_returns_only_the_requested_candidate():
    pool = synthetic_pool()
    laboratory = synthetic_laboratory(pool)
    sample = laboratory.prepare(pool.recipes[7], "S1")
    measurement = laboratory.characterize(sample)
    assert (measurement.sample_id, measurement.candidate_id) == ("S1", 507)
    assert (measurement.conductivity, measurement.viscosity) == synthetic_reference(pool)[507]
    assert laboratory.measured_candidate_ids == [507]


def test_laboratory_validates_recipe_and_sample():
    pool = synthetic_pool()
    laboratory = synthetic_laboratory(pool)
    for wrong in (Recipe(999, "A", 0.5), replace(pool.recipes[0], molality=1.0), replace(pool.recipes[0], solvent="B")):
        with pytest.raises(RecipeError):
            laboratory.prepare(wrong, "S1")
    sample = laboratory.prepare(pool.recipes[0], "S1")
    with pytest.raises(RecipeError):
        laboratory.prepare(pool.recipes[1], "S1")
    laboratory.characterize(sample)
    with pytest.raises(RecipeError):
        laboratory.characterize(sample)


def valid_measurement(sample) -> Measurement:
    recipe = sample.recipe
    return Measurement(sample.sample_id, recipe.candidate_id, recipe.solvent, recipe.molality, 1.0, 2.0)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"sample_id": "other"}, "sample ID differs"),
        ({"candidate_id": 501}, "candidate ID differs"),
        ({"molality": 3.5}, "composition differs"),
        ({"conductivity": None}, "conductivity is missing"),
        ({"viscosity": math.nan}, "viscosity is not finite"),
        ({"conductivity": math.inf}, "conductivity is not finite"),
        ({"viscosity": 0.0}, "viscosity is not positive"),
        ({"conductivity": -1.0}, "conductivity is not positive"),
        ({"viscosity": "2.0"}, "viscosity is not a number"),
    ],
)
def test_quality_control_rejects_invalid_measurements(change, reason):
    sample = synthetic_laboratory(synthetic_pool()).prepare(synthetic_pool().recipes[0], "S1")
    assert quality.inspect(valid_measurement(sample), sample) == []
    assert any(reason in found for found in quality.inspect(replace(valid_measurement(sample), **change), sample))


@pytest.mark.parametrize("value", [1e-12, 1e9])
def test_quality_control_keeps_extreme_but_positive_values(value):
    sample = synthetic_laboratory(synthetic_pool()).prepare(synthetic_pool().recipes[0], "S1")
    assert quality.inspect(replace(valid_measurement(sample), conductivity=value, viscosity=value), sample) == []


@pytest.mark.parametrize(
    "path",
    [
        [State.RUNNING, State.MEASURED, State.ACCEPTED],
        [State.RUNNING, State.MEASURED, State.REJECTED],
        [State.RUNNING, State.FAILED],
    ],
)
def test_allowed_state_paths(path):
    attempt = Attempt("A001", 1, 0, "S1", "planner")
    for state in path:
        attempt.advance(state)
    assert attempt.state is path[-1]
    for state in State:
        with pytest.raises(RuntimeError, match="Illegal transition"):
            attempt.advance(state)


@pytest.mark.parametrize("state", [State.MEASURED, State.ACCEPTED, State.REJECTED, State.FAILED])
def test_states_cannot_be_skipped(state):
    with pytest.raises(RuntimeError, match="Illegal transition"):
        Attempt("A001", 1, 0, "S1", "planner").advance(state)
