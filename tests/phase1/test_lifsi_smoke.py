"""LiFSI smoke test: data separation, GP construction, fit health, leakage and reproducibility."""

import math

import gp_reference
import lifsi_smoke as smoke
import numpy as np
import pytest
import torch
from electrolyte_gp import describe_gp, make_electrolyte_beacon

pytestmark = pytest.mark.skipif(not smoke.RAW_PATH.exists(), reason="raw OEDB file is not available")
ALTERATION_SEED = 7


@pytest.fixture(scope="module")
def files():
    smoke.prepare_lifsi_files()
    return smoke.load_candidates(), smoke.load_reference()


@pytest.fixture(scope="module")
def baseline(files):
    _, reference = files
    return smoke.run_sequence(make_electrolyte_beacon(), reference)


def altered_reference(reference, identifiers):
    changed = reference.copy()
    rows = changed[smoke.ID].isin(identifiers)
    factors = 10 ** np.random.default_rng(ALTERATION_SEED).uniform(-3, 3, size=(int(rows.sum()), 2))
    changed.loc[rows, smoke.OUTCOMES] = changed.loc[rows, smoke.OUTCOMES].to_numpy() * factors
    return changed


def observed_state(files):
    candidates, reference = files
    inputs = smoke.encode_inputs(candidates)
    observed = smoke.initial_selection(len(candidates))
    lookup = smoke.ReferenceLookup(reference)
    outcomes = np.array([smoke.to_log_outcomes(lookup.measure(candidates[smoke.ID].iloc[i])) for i in observed])
    return inputs, observed, outcomes


def scores_for(inputs, observed, outcomes):
    algorithm = make_electrolyte_beacon()
    torch.manual_seed(smoke.DEVELOPMENT_SEED)
    index = smoke.propose(algorithm, inputs, observed, outcomes)
    return index, algorithm


def test_inputs_and_reference_outcomes_are_separated(files):
    candidates, reference = files
    assert list(candidates.columns) == [smoke.ID, smoke.SOLVENT, smoke.MOLALITY]
    assert list(reference.columns) == [smoke.ID, *smoke.OUTCOMES]
    assert len(candidates) == len(reference) == 208
    assert candidates[smoke.ID].tolist() == reference[smoke.ID].tolist()
    assert int((candidates[smoke.SOLVENT] == "SN").sum()) == 8


def test_input_encoding(files):
    candidates, _ = files
    inputs = smoke.encode_inputs(candidates)
    assert tuple(inputs.shape) == (208, 27)
    assert torch.equal(inputs[:, :26].sum(dim=1), torch.ones(208, dtype=torch.float64))
    assert float(inputs[:, 26].min()) == 0.0 and float(inputs[:, 26].max()) == 1.0
    same_molality = candidates.index[candidates[smoke.MOLALITY] == 1.0]
    distance = torch.linalg.vector_norm(inputs[same_molality[0]] - inputs[same_molality[1]])
    assert float(distance) == pytest.approx(math.sqrt(2.0), abs=1e-12)


def test_log_transform_by_hand():
    assert smoke.to_log_outcomes(np.array([10.0, 0.1])).tolist() == pytest.approx([1.0, -1.0], abs=1e-12)


def test_lookup_returns_only_requested_candidates_once(files):
    _, reference = files
    lookup = smoke.ReferenceLookup(reference)
    identifier = int(reference[smoke.ID].iloc[3])
    assert lookup.measure(identifier).tolist() == reference[smoke.OUTCOMES].iloc[3].tolist()
    with pytest.raises(ValueError, match="already measured"):
        lookup.measure(identifier)
    assert lookup.requested == [identifier]


def test_sequence_measures_only_selected_candidates_without_repeats(baseline):
    assert len(baseline["initial_indices"]) == 10
    assert len(baseline["selected_indices"]) == 5
    everything = baseline["initial_indices"] + baseline["selected_indices"]
    assert len(set(everything)) == 15
    assert baseline["requested_ids"] == baseline["selected_ids"]


def test_every_fit_is_healthy(baseline):
    records = [record for step in baseline["steps"] for record in step["fit_records"]]
    assert len(records) == 10
    for record in records:
        assert len(record["lengthscale"]) == 1
        assert record["optimization_warnings"] == 0, record["warnings"]
        assert record["objective_after"] >= record["objective_before"]
        assert record["healthy"], record


def test_isotropic_posterior_on_initial_observations_matches_reference(files):
    inputs, observed, outcomes = observed_state(files)
    _, algorithm = scores_for(inputs, observed, outcomes)
    for output, gp in enumerate(algorithm.last_model.models):
        mean, covariance = gp_reference.posterior(
            "matern52", inputs[observed].numpy(), outcomes[:, output], inputs.numpy(), describe_gp(gp)
        )
        with torch.no_grad():
            posterior = gp.posterior(inputs)
            actual_mean = posterior.mean.numpy().ravel()
            actual_covariance = posterior.distribution.covariance_matrix.numpy()
        assert np.all(np.abs(actual_mean - mean) <= 1e-8 + 1e-6 * np.abs(mean))
        assert np.all(np.abs(actual_covariance - covariance) <= 1e-9 + 1e-6 * np.abs(covariance))
    archive = algorithm.last_archive.numpy()
    scores = gp_reference.knn_sum(algorithm.last_samples.numpy(), archive, 10)
    assert np.allclose(algorithm.last_scores.numpy(), scores, rtol=1e-10, atol=1e-10)


def test_unobserved_outcomes_do_not_influence_scores_or_selection(files, baseline):
    candidates, reference = files
    never_measured = sorted(set(candidates[smoke.ID]) - set(baseline["requested_ids"]))
    assert len(never_measured) == 193
    changed = altered_reference(reference, never_measured)
    assert not np.allclose(changed[smoke.OUTCOMES].to_numpy(), reference[smoke.OUTCOMES].to_numpy())
    repeated = smoke.run_sequence(make_electrolyte_beacon(), changed)
    assert repeated["selected_indices"] == baseline["selected_indices"]
    for original, altered in zip(baseline["steps"], repeated["steps"]):
        assert altered["scores"] == original["scores"]


def test_altering_all_outcomes_unobserved_at_a_state_keeps_the_next_decision(files, baseline):
    candidates, reference = files
    initially_observed = set(candidates[smoke.ID].iloc[baseline["initial_indices"]])
    unobserved = sorted(set(candidates[smoke.ID]) - initially_observed)
    assert len(unobserved) == 198
    repeated = smoke.run_sequence(make_electrolyte_beacon(), altered_reference(reference, unobserved))
    assert repeated["steps"][0]["candidate_index"] == baseline["steps"][0]["candidate_index"]
    assert repeated["steps"][0]["scores"] == baseline["steps"][0]["scores"]
    assert repeated["steps"][0]["observed_raw"] != baseline["steps"][0]["observed_raw"]


def test_changing_an_observed_value_changes_the_scores(files):
    inputs, observed, outcomes = observed_state(files)
    first_index, first = scores_for(inputs, observed, outcomes)
    second_index, second = scores_for(inputs, observed, outcomes)
    assert first_index == second_index and torch.equal(first.last_scores, second.last_scores)
    changed = outcomes.copy()
    changed[0, 0] += 1.0
    _, third = scores_for(inputs, observed, changed)
    assert float((third.last_scores - first.last_scores).abs().max()) > 1e-3


def test_same_seed_reproduces_selections_and_scores(files, baseline):
    _, reference = files
    repeated = smoke.run_sequence(make_electrolyte_beacon(), reference)
    assert repeated["selected_indices"] == baseline["selected_indices"]
    assert [step["scores"] for step in repeated["steps"]] == [step["scores"] for step in baseline["steps"]]
