import ast
import warnings

import electrolyte_gp
import gp_reference
import lifsi_smoke
import numpy as np
import pytest
import torch
from sdl_fixtures import METHODS, outcomes_log10, random_state_snapshot, requires_raw_data, synthetic_pool

from virtual_sdl import PROJECT_ROOT, numerics
from virtual_sdl.planners import PlanningContext, fit_reasons, make_planner
from virtual_sdl.pool import load_lifsi_pool
from virtual_sdl.records import NumericalFailure

ACCEPTED = (0, 3, 5, 10)


def context_for(accepted=ACCEPTED, decision_seed=1, eligible=None) -> PlanningContext:
    pool = synthetic_pool()
    if eligible is None:
        eligible = np.ones(len(pool), dtype=bool)
        eligible[list(accepted)] = False
    return PlanningContext(pool.inputs, tuple(accepted), outcomes_log10(pool, list(accepted)), eligible, decision_seed)


@pytest.mark.parametrize("method", METHODS)
def test_common_interface_returns_a_reproducible_eligible_candidate(method):
    context = context_for()
    before = random_state_snapshot()
    first = make_planner(method).propose(context)
    second = make_planner(method).propose(context)
    assert context.eligible[first.index]
    assert (first.index, first.score) == (second.index, second.score)
    assert torch.equal(random_state_snapshot(), before)


@pytest.mark.parametrize("method", METHODS)
def test_single_eligible_candidate_is_chosen(method):
    eligible = np.zeros(12, dtype=bool)
    eligible[7] = True
    assert make_planner(method).propose(context_for(eligible=eligible)).index == 7


def test_random_search_covers_the_eligible_set_only():
    planner = make_planner("random")
    chosen = {planner.propose(context_for(decision_seed=seed)).index for seed in range(400)}
    assert chosen == set(range(12)) - set(ACCEPTED)


def test_maxvar_matches_independent_posterior_variances():
    context = context_for()
    planner = make_planner("maxvar")
    proposal = planner.propose(context)
    train_x = context.inputs[list(ACCEPTED)].numpy()
    total = np.zeros(12)
    for output, gp in enumerate(planner.last_model.models):
        _, covariance = gp_reference.posterior(
            "matern52", train_x, context.accepted_outcomes[:, output], context.inputs.numpy(), electrolyte_gp.describe_gp(gp)
        )
        total += np.diag(covariance)
    assert np.all(np.abs(planner.last_scores - total) <= 1e-9 + 1e-6 * np.abs(total))
    assert total[proposal.index] >= total[context.eligible].max() * (1 - 1e-6)
    assert proposal.score == planner.last_scores[proposal.index]


def test_maxvar_breaks_ties_between_equivalent_unseen_solvents_at_random():
    proposals = [make_planner("maxvar").propose(context_for(accepted=(0, 1, 2, 3), decision_seed=s)) for s in range(20)]
    assert all(p.diagnostics["tied_candidates"] >= 2 for p in proposals)
    assert len({p.index for p in proposals}) >= 2


@requires_raw_data
@pytest.mark.parametrize("policy", [electrolyte_gp.BOTORCH_DEFAULT_FIT, electrolyte_gp.BOUNDED_RESTART_FIT])
def test_beacon_planner_reproduces_the_verified_phase1_decision(policy):
    lifsi_smoke.prepare_lifsi_files()
    pool = load_lifsi_pool()
    observed = lifsi_smoke.initial_selection(len(pool))
    lookup = lifsi_smoke.ReferenceLookup(lifsi_smoke.load_reference())
    outcomes = np.array([lifsi_smoke.to_log_outcomes(lookup.measure(pool.recipes[i].candidate_id)) for i in observed])
    verified = electrolyte_gp.make_electrolyte_beacon(policy)
    torch.manual_seed(100)
    expected = lifsi_smoke.propose(verified, pool.inputs, observed, outcomes)
    eligible = np.ones(len(pool), dtype=bool)
    eligible[observed] = False
    planner = make_planner("beacon", policy)
    proposal = planner.propose(PlanningContext(pool.inputs, tuple(observed), outcomes, eligible, 100))
    assert proposal.index == expected
    assert torch.equal(planner.algorithm.last_scores, verified.last_scores)
    independent = gp_reference.knn_sum(planner.algorithm.last_samples.numpy(), planner.algorithm.last_archive.numpy(), 10)
    assert np.allclose(planner.algorithm.last_scores.numpy(), independent, rtol=1e-10, atol=1e-10)


@requires_raw_data
def test_phase1_smoke_selections_are_unchanged():
    lifsi_smoke.prepare_lifsi_files()
    result = lifsi_smoke.run_sequence(electrolyte_gp.make_electrolyte_beacon(), lifsi_smoke.load_reference())
    assert [step["candidate_id"] for step in result["steps"]] == [2706, 2736, 2761, 2720, 2778]


@pytest.mark.parametrize(
    ("message", "severe"),
    [
        ("NumericalWarning: A not p.d., added jitter of 1.0e-08 to the diagonal", False),
        ("NumericalWarning: A not p.d., added jitter of 1.0e-05 to the diagonal", False),
        ("NumericalWarning: A not p.d., added jitter of 1.0e-04 to the diagonal", True),
        ("NumericalWarning: A not p.d., added jitter of 1.0e-03 to the diagonal", True),
        ("NumericalWarning: Matrix not positive definite after repeatedly adding jitter. Using symeig method.", True),
        ("UserWarning: something else", False),
    ],
)
def test_warning_severity(message, severe):
    assert bool(numerics.severe_reasons([message])) is severe


def test_worse_final_objective_and_non_finite_hyperparameters_are_reasons():
    record = {
        "lengthscale": [0.5],
        "outputscale": 1.0,
        "noise_variance_standardized": 0.01,
        "constant_mean_standardized": 0.0,
        "outcome_mean": 0.0,
        "outcome_sd": 1.0,
        "objective_before": -2.0,
        "objective_after": -1.5,
    }
    assert fit_reasons([record]) == []
    assert "worse" in fit_reasons([record | {"objective_after": -2.5}])[0]
    assert "Non-finite" in fit_reasons([record | {"outputscale": float("nan")}])[0]


def add_warning_before_suggest(planner, message):
    original = planner.algorithm.suggest

    def suggest(*args, **kwargs):
        warnings.warn(message, RuntimeWarning)
        return original(*args, **kwargs)

    planner.algorithm.suggest = suggest


def test_routine_jitter_is_recorded_and_severe_jitter_stops():
    routine = make_planner("beacon")
    add_warning_before_suggest(routine, "A not p.d., added jitter of 1.0e-08 to the diagonal")
    recorded = routine.propose(context_for()).diagnostics["warnings"]
    assert any("1.0e-08" in message for message in recorded)
    severe = make_planner("beacon")
    add_warning_before_suggest(severe, "A not p.d., added jitter of 1.0e-03 to the diagonal")
    with pytest.raises(NumericalFailure, match="1.0e-03") as failure:
        severe.propose(context_for())
    assert any("1.0e-03" in message for message in failure.value.diagnostics["warnings"])


def test_non_finite_sample_stops_beacon():
    planner = make_planner("beacon")
    planner.algorithm.sample_candidates = lambda model, candidates: torch.full((len(candidates), 2), float("nan"))
    with pytest.raises(NumericalFailure, match="Non-finite"):
        planner.propose(context_for())


@pytest.mark.parametrize("method", ["maxvar", "beacon"])
def test_model_planners_need_observations(method):
    with pytest.raises(NumericalFailure, match="accepted observations"):
        make_planner(method).propose(context_for(accepted=(0,)))


def test_planner_module_cannot_reach_reference_outcomes():
    tree = ast.parse((PROJECT_ROOT / "virtual_sdl" / "planners.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported |= {node.module, *(f"{node.module}.{alias.name}" for alias in node.names)}
    forbidden = ("lifsi_smoke", "pandas", "virtual_sdl.laboratory", "virtual_sdl.evaluation", "virtual_sdl.history")
    assert not [name for name in imported if name.startswith(forbidden)]
    assert set(PlanningContext.__dataclass_fields__) == {
        "inputs",
        "accepted_indices",
        "accepted_outcomes",
        "eligible",
        "decision_seed",
    }
