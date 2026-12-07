from dataclasses import replace
from types import SimpleNamespace

import electrolyte_gp
import gp_reference
import numpy as np
import pytest
import torch
from botorch.optim.core import OptimizationStatus
from sdl_fixtures import outcomes_log10, random_state_snapshot, run_synthetic, synthetic_pool

from virtual_sdl.planners import PlanningContext, make_planner
from virtual_sdl.records import NumericalFailure

ACCEPTED = [0, 3, 5, 10]
NEVER_SETTLES = electrolyte_gp.FitPolicy("never_settles", maximum_restarts=2, restart_gain_tolerance=-1.0)


def synthetic_gp():
    pool = synthetic_pool()
    outcomes = torch.tensor(outcomes_log10(pool, ACCEPTED))
    return pool, electrolyte_gp.build_isotropic_gp(pool.inputs[ACCEPTED], outcomes[:, :1])


def context(decision_seed=1) -> PlanningContext:
    pool = synthetic_pool()
    eligible = np.ones(len(pool), dtype=bool)
    eligible[ACCEPTED] = False
    return PlanningContext(pool.inputs, tuple(ACCEPTED), outcomes_log10(pool, ACCEPTED), eligible, decision_seed)


def test_default_policy_does_not_restart():
    _, gp = synthetic_gp()
    record = electrolyte_gp.fit_and_record(gp)
    assert (record["policy"], record["restart_count"], record["restarts"]) == ("botorch_default", 0, [])
    assert record["objective_after"] == record["objective_initial_fit"]


def test_restart_policy_settles_and_records_each_run():
    pool, gp = synthetic_gp()
    before = random_state_snapshot()
    record = electrolyte_gp.fit_and_record(gp, electrolyte_gp.BOUNDED_RESTART_FIT)
    assert torch.equal(random_state_snapshot(), before)
    assert 1 <= record["restart_count"] <= 5
    assert -1e-10 <= record["restarts"][-1]["gain"] <= 1e-6
    assert record["objective_after"] >= record["objective_initial_fit"] >= record["objective_before"]
    assert record["healthy"] and record["optimizer_results"][-1]["status"] == "SUCCESS"
    for entry in record["restarts"]:
        assert {"status", "message", "iterations", "gain", "largest_projected_gradient", "lengthscale"} <= set(entry)
    train_y = outcomes_log10(pool, ACCEPTED)[:, 0]
    mean, covariance = gp_reference.posterior(
        "matern52", pool.inputs[ACCEPTED].numpy(), train_y, pool.inputs.numpy(), electrolyte_gp.describe_gp(gp)
    )
    with torch.no_grad():
        posterior = gp.posterior(pool.inputs)
    assert np.all(np.abs(posterior.mean.reshape(-1).numpy() - mean) <= 1e-8 + 1e-6 * np.abs(mean))
    variance = np.diag(covariance)
    assert np.all(np.abs(posterior.variance.reshape(-1).numpy() - variance) <= 1e-9 + 1e-6 * np.abs(variance))


def test_reaching_the_restart_limit_is_a_failure():
    _, gp = synthetic_gp()
    with pytest.raises(electrolyte_gp.RestartFailure, match="after 2 restarts") as failure:
        electrolyte_gp.fit_and_record(gp, NEVER_SETTLES)
    assert len(failure.value.restarts) == 2


def alter_restarts(monkeypatch, alteration):
    real = electrolyte_gp.fit_gpytorch_mll_scipy
    calls = []

    def altered(mll, *args, **kwargs):
        result = real(mll, *args, **kwargs)
        calls.append(result)
        return result if len(calls) == 1 else alteration(mll, result)

    monkeypatch.setattr(electrolyte_gp, "fit_gpytorch_mll_scipy", altered)


def test_deterioration_fails_and_keeps_the_best_state(monkeypatch):
    _, reference = synthetic_gp()
    electrolyte_gp.fit_and_record(reference)

    def worsen(mll, result):
        with torch.no_grad():
            mll.model.covar_module.base_kernel.raw_lengthscale.add_(2.0)
        return result

    alter_restarts(monkeypatch, worsen)
    _, gp = synthetic_gp()
    with pytest.raises(electrolyte_gp.RestartFailure, match="deteriorated"):
        electrolyte_gp.fit_and_record(gp, electrolyte_gp.BOUNDED_RESTART_FIT)
    assert electrolyte_gp.describe_gp(gp) == electrolyte_gp.describe_gp(reference)


def test_unsuccessful_restart_status_is_a_failure(monkeypatch):
    alter_restarts(monkeypatch, lambda mll, result: replace(result, status=OptimizationStatus.FAILURE))
    _, gp = synthetic_gp()
    with pytest.raises(electrolyte_gp.RestartFailure, match="status FAILURE"):
        electrolyte_gp.fit_and_record(gp, electrolyte_gp.BOUNDED_RESTART_FIT)


@pytest.mark.parametrize("method", ["maxvar", "beacon"])
def test_restart_limit_stops_the_campaign_without_fallback(tmp_path, method):
    result, _, events = run_synthetic(tmp_path, method, planner=make_planner(method, NEVER_SETTLES))
    assert (result.status, result.attempts) == ("failed_numerical", 4)
    failure = next(e for e in events if e["event"] == "campaign_failed")
    assert "RestartFailure" in failure["reasons"][0]
    assert len(failure["diagnostics"]["restarts_of_failed_fit"]) == 2


@pytest.mark.parametrize("method", ["maxvar", "beacon"])
def test_operating_planners_share_the_bounded_restart_policy(method):
    planner = make_planner(method)
    assert planner.algorithm.fit_policy is electrolyte_gp.BOUNDED_RESTART_FIT
    fits = planner.propose(context()).diagnostics["fits"]
    assert [fit["policy"] for fit in fits] == ["bounded_restart"] * 2


def constant_variance_planner(value: float):
    planner = make_planner("maxvar")
    posterior = SimpleNamespace(variance=torch.full((12, 2), value, dtype=torch.float64))
    planner.algorithm.fit = lambda train_x, train_y: SimpleNamespace(posterior=lambda inputs: posterior)
    return planner


def test_all_zero_variances_are_tied_and_chosen_reproducibly():
    proposals = [constant_variance_planner(0.0).propose(context(seed)) for seed in range(60)]
    assert all(p.score == 0.0 and p.diagnostics["tied_candidates"] == 8 for p in proposals)
    assert all(p.diagnostics["tie_broken_at_random"] and context().eligible[p.index] for p in proposals)
    assert len({p.index for p in proposals}) >= 4
    assert constant_variance_planner(0.0).propose(context(7)).index == proposals[7].index


def test_non_finite_variance_is_a_computation_failure():
    with pytest.raises(NumericalFailure, match="Non-finite"):
        constant_variance_planner(float("nan")).propose(context())
