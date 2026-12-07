import csv
import math
import warnings
from collections import Counter
from dataclasses import replace

import electrolyte_gp
import pytest
from botorch.exceptions.errors import ModelFittingError
from sdl_fixtures import (
    METHODS,
    decisions,
    final_states,
    run_synthetic,
    synthetic_laboratory,
    synthetic_pool,
    synthetic_reference,
)

from virtual_sdl.history import read_history
from virtual_sdl.laboratory import VirtualLaboratory
from virtual_sdl.orchestrator import CampaignConfig, initial_design
from virtual_sdl.planners import Planner, Proposal
from virtual_sdl.records import InstrumentFailure, ProposalError, ValidationError

FAULTY_ID = 505


@pytest.mark.parametrize("method", METHODS)
def test_closed_loop_runs_to_budget_and_records_everything(tmp_path, method):
    result, campaign, events = run_synthetic(tmp_path, method)
    assert (result.status, result.attempts, result.accepted) == ("completed_budget", 8, 8)
    states = final_states(events)
    assert [s["state"] for s in states] == ["ACCEPTED"] * 8
    assert len({s["candidate_id"] for s in states}) == 8
    assert len({s["sample_id"] for s in states}) == 8
    assert [s["phase"] for s in states] == ["initial"] * 4 + ["planner"] * 4
    transitions = [e["state"] for e in events if e["event"] == "state" and e["attempt_id"] == "A005"]
    assert transitions == ["PROPOSED", "RUNNING", "MEASURED", "ACCEPTED"]
    planned = [e for e in events if e["event"] == "decision" and e["phase"] == "planner"]
    assert [e["accepted_observations"] for e in planned] == [4, 5, 6, 7]
    if method != "random":
        assert all(len(e["diagnostics"]["fits"]) == 2 for e in planned)
        assert all(math.isfinite(e["acquisition_score"]) for e in planned)
    assert events[0]["event"] == "campaign_started" and events[-1]["event"] == "campaign_finished"
    with (tmp_path / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 8 and {row["method"] for row in rows} == {method}


def test_methods_share_the_initial_candidates(tmp_path):
    initial = [
        [s["candidate_index"] for s in final_states(run_synthetic(tmp_path / method, method)[2])[:4]] for method in METHODS
    ]
    assert initial[0] == initial[1] == initial[2] == initial_design(100, 12, 4)


@pytest.mark.parametrize("method", METHODS)
def test_pool_exhaustion_ends_normally(tmp_path, method):
    result, _, events = run_synthetic(tmp_path, method, attempt_budget=40)
    assert (result.status, result.attempts, result.accepted) == ("completed_pool_exhausted", 12, 12)
    assert sorted(s["candidate_index"] for s in final_states(events)) == list(range(12))


@pytest.mark.parametrize("method", METHODS)
def test_same_seed_gives_the_same_campaign(tmp_path, method):
    first = run_synthetic(tmp_path / "first", method)[2]
    second = run_synthetic(tmp_path / "second", method)[2]
    assert decisions(first) == decisions(second)


@pytest.mark.parametrize("method", METHODS)
def test_unmeasured_reference_outcomes_cannot_change_decisions_or_enter_history(tmp_path, method):
    pool = synthetic_pool()
    original = synthetic_laboratory(pool)
    first = run_synthetic(tmp_path / "first", method, laboratory=original)[2]
    unmeasured = set(synthetic_reference(pool)) - set(original.measured_candidate_ids)
    assert len(unmeasured) == 4
    changed = {
        key: (value[0] * 937.0, value[1] / 731.0) if key in unmeasured else value
        for key, value in synthetic_reference(pool).items()
    }
    second = run_synthetic(tmp_path / "second", method, laboratory=synthetic_laboratory(pool, changed))[2]
    assert decisions(first) == decisions(second)
    text = (tmp_path / "second" / "history.jsonl").read_text(encoding="utf-8")
    for key in unmeasured:
        assert repr(changed[key][0]) not in text and repr(changed[key][1]) not in text


class FaultyEquipment(VirtualLaboratory):
    def characterize(self, sample):
        if sample.recipe.candidate_id == FAULTY_ID:
            raise InstrumentFailure("no response")
        return super().characterize(sample)


class InvalidReading(VirtualLaboratory):
    def characterize(self, sample):
        measurement = super().characterize(sample)
        if sample.recipe.candidate_id == FAULTY_ID:
            return replace(measurement, viscosity=math.nan)
        return measurement


@pytest.mark.parametrize(("laboratory_type", "terminal"), [(FaultyEquipment, "FAILED"), (InvalidReading, "REJECTED")])
def test_unsuccessful_attempts_consume_budget_and_are_bounded(tmp_path, laboratory_type, terminal):
    pool = synthetic_pool()
    laboratory = laboratory_type(pool.recipes, synthetic_reference(pool))
    result, _, events = run_synthetic(tmp_path, "random", laboratory=laboratory, attempt_budget=40)
    assert (result.status, result.attempts, result.accepted) == ("completed_pool_exhausted", 13, 11)
    states = final_states(events)
    faulty = [s for s in states if s["candidate_id"] == FAULTY_ID]
    assert [s["state"] for s in faulty] == [terminal, terminal]
    assert len({s["sample_id"] for s in faulty}) == 2
    assert Counter(s["state"] for s in states) == {"ACCEPTED": 11, terminal: 2}
    accepted = [s["candidate_id"] for s in states if s["state"] == "ACCEPTED"]
    assert FAULTY_ID not in accepted and len(set(accepted)) == 11


def test_rejected_values_never_reach_the_planner(tmp_path):
    pool = synthetic_pool()
    laboratory = InvalidReading(pool.recipes, synthetic_reference(pool))
    result, campaign, _ = run_synthetic(tmp_path, "beacon", laboratory=laboratory, attempt_budget=14)
    assert 5 not in campaign.accepted_indices
    assert len(campaign.accepted_outcomes) == result.accepted


@pytest.mark.parametrize("method", ["maxvar", "beacon"])
def test_fit_failure_stops_the_campaign_without_fallback(tmp_path, monkeypatch, method):
    def failing_fit(mll, **kwargs):
        warnings.warn("optimizer diverged", RuntimeWarning)
        raise ModelFittingError("all attempts failed")

    monkeypatch.setattr(electrolyte_gp, "fit_gpytorch_mll", failing_fit)
    result, _, events = run_synthetic(tmp_path, method)
    assert (result.status, result.attempts, result.accepted) == ("failed_numerical", 4, 4)
    failure = next(e for e in events if e["event"] == "campaign_failed")
    assert failure["stage"] == "planner" and "ModelFittingError" in failure["reasons"][0]
    assert any("optimizer diverged" in m for m in failure["diagnostics"]["fit_warnings_of_failed_fit"])
    assert events[-1]["status"] == "failed_numerical"
    assert len(final_states(events)) == 4


class BrokenPlanner(Planner):
    name = "random"

    def propose(self, context):
        warnings.warn("about to break", RuntimeWarning)
        raise KeyError("bug")


class RepeatingPlanner(Planner):
    name = "random"

    def propose(self, context):
        return Proposal(context.accepted_indices[0])


def test_software_errors_are_recorded_and_raised(tmp_path):
    with pytest.raises(KeyError):
        run_synthetic(tmp_path, "random", planner=BrokenPlanner())
    events = read_history(tmp_path)
    assert events[-2]["stage"] == "software" and events[-1]["status"] == "failed_software"


def test_proposing_an_accepted_candidate_is_refused(tmp_path):
    with pytest.raises(ProposalError):
        run_synthetic(tmp_path, "random", planner=RepeatingPlanner())
    assert len(final_states(read_history(tmp_path))) == 4


def test_existing_history_is_not_overwritten(tmp_path):
    run_synthetic(tmp_path, "random")
    with pytest.raises(FileExistsError):
        run_synthetic(tmp_path, "random")


@pytest.mark.parametrize(
    "settings",
    [
        {"method": "other"},
        {"attempt_budget": 0},
        {"initial_selections": 0},
        {"initial_selections": 41},
        {"max_attempts_per_candidate": 0},
        {"seed": -1},
    ],
)
def test_invalid_configuration_is_rejected(settings):
    with pytest.raises(ValidationError):
        CampaignConfig(**({"method": "random", "seed": 1} | settings))
