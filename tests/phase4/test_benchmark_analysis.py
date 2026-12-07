"""Metrics, missing-campaign handling and statistics on synthetic campaigns with hand-set expectations."""

import csv
import json

import numpy as np
import pytest
from sdl_fixtures import synthetic_laboratory, synthetic_pool, synthetic_reference

from virtual_sdl import analysis, stats
from virtual_sdl.benchmark import campaign_directory
from virtual_sdl.evaluation import ReachabilityEvaluator
from virtual_sdl.faults import FaultInjectingLaboratory, FaultKind, InjectedFault
from virtual_sdl.history import CampaignHistory
from virtual_sdl.orchestrator import Campaign, CampaignConfig, initial_design
from virtual_sdl.planners import make_planner

RATES = {"response_failure": 0.1, "invalid_observation": 0.1}
PROTOCOL = {
    "name": "synthetic",
    "methods": ["random", "maxvar", "beacon"],
    "scenarios": {"fault_free": {"response_failure": 0.0, "invalid_observation": 0.0}, "fault_injected": RATES},
    "benchmark_seeds": [0],
    "development_seeds": [100, 101],
    "initial_selections": 4,
    "attempt_budget": 20,
    "max_attempts_per_candidate": 2,
    "primary_bins": 8,
    "sensitivity_bins": [5, 10],
    "accepted_checkpoint": 5,
    "bootstrap": {"seed": 7, "resamples": 500, "confidence": 0.95},
    "representative_seed": 100,
    "frozen": {},
}


@pytest.fixture
def pool():
    return synthetic_pool()


@pytest.fixture
def evaluator(pool):
    return ReachabilityEvaluator(synthetic_reference(pool))


def occupied_cells(pool, candidate_ids, bins):
    reference = synthetic_reference(pool)
    everything = np.log10(np.array(list(reference.values())))
    lower, upper = everything.min(axis=0), everything.max(axis=0)
    chosen = np.log10(np.array([reference[i] for i in candidate_ids]))
    cells = np.clip(np.floor((chosen - lower) / (upper - lower) * bins).astype(int), 0, bins - 1)
    return len({tuple(row) for row in cells})


def only_first_attempt_succeeds(number):
    return InjectedFault(FaultKind.NORMAL if number == 1 else FaultKind.RESPONSE_FAILURE)


def write_campaign(root, pool, scenario="fault_injected", method="maxvar", seed=100, schedule=only_first_attempt_succeeds):
    directory = campaign_directory(root, scenario, method, seed)
    rates = PROTOCOL["scenarios"][scenario]
    laboratory = synthetic_laboratory(pool)
    if any(rates.values()):
        laboratory = FaultInjectingLaboratory(laboratory, schedule)
    config = CampaignConfig(method, seed, PROTOCOL["initial_selections"], PROTOCOL["attempt_budget"], 2)
    history = CampaignHistory(directory, f"{scenario}-{method}-s{seed}", method, seed)
    injection = rates if any(rates.values()) else "disabled"
    Campaign(config, pool, make_planner(method), laboratory, history, report=lambda _: None).run(
        {"fault_injection": injection}
    )
    return directory


def analyzed(directory, pool, evaluator, scenario="fault_injected", method="maxvar", seed=100):
    return analysis.analyze_campaign(directory, PROTOCOL, scenario, method, seed, evaluator, pool.recipes)


def test_padding_and_area_under_curve_by_hand():
    padded = stats.pad_to_budget([0.2, 0.4], 4)
    assert padded == [0.2, 0.4, 0.4, 0.4]
    assert stats.area_under_curve(padded) == pytest.approx(0.35)
    assert stats.pad_to_budget([], 3) == [0.0, 0.0, 0.0]
    assert stats.pad_to_budget([0.2], 3, fill=1.0) == [0.2, 1.0, 1.0]
    with pytest.raises(ValueError):
        stats.pad_to_budget([0.1, 0.2], 1)


def test_descriptive_statistics_by_hand():
    result = stats.describe([1.0, 2.0, 3.0, 4.0])
    assert result["mean"] == 2.5 and result["median"] == 2.5
    assert result["sd"] == pytest.approx(1.2909944487)
    assert (result["q25"], result["q75"]) == (1.75, 3.25)
    assert stats.describe([1.0])["sd"] is None
    assert stats.describe([])["mean"] is None


def test_paired_differences_keep_seeds_and_report_missing_ones():
    first = {0: 0.5, 1: 0.7, 2: 0.6, 3: None}
    second = {0: 0.4, 1: 0.7, 2: 0.8, 3: 0.1}
    summary, differences = stats.paired_summary(first, second, PROTOCOL["bootstrap"])
    assert differences == pytest.approx({0: 0.1, 1: 0.0, 2: -0.2})
    assert summary["n"] == 3 and summary["mean"] == pytest.approx(-1 / 30)
    assert (summary["positive_seeds"], summary["zero_seeds"], summary["negative_seeds"]) == (1, 1, 1)
    assert summary["missing_seeds"] == "3"
    assert -0.2 - 1e-12 <= summary["ci_low"] <= summary["mean"] <= summary["ci_high"] <= 0.1 + 1e-12


def test_bootstrap_is_reproducible_and_exact_for_constant_differences():
    values = [0.1, -0.05, 0.2, 0.0, 0.07]
    first = stats.bootstrap_mean_interval(values, 3, 1000, 0.95)
    assert first == stats.bootstrap_mean_interval(values, 3, 1000, 0.95)
    assert first != stats.bootstrap_mean_interval(values, 4, 1000, 0.95)
    assert stats.bootstrap_mean_interval([0.25] * 6, 3, 100, 0.95) == pytest.approx((0.25, 0.25))
    assert stats.bootstrap_mean_interval([0.25], 3, 100, 0.95) == (None, None)


def test_replay_finds_disallowed_selections(pool):
    def attempt(index, state):
        return {"candidate_index": index, "candidate_id": pool.recipes[index].candidate_id, "state": state}

    attempts = [
        attempt(0, "FAILED"),
        attempt(0, "REJECTED"),
        attempt(1, "ACCEPTED"),
        attempt(1, "ACCEPTED"),
        attempt(0, "ACCEPTED"),
        attempt(2, "FAILED"),
        attempt(3, "ACCEPTED"),
    ]
    result = analysis.replay_policy(attempts, pool.recipes, budget=10, max_attempts=2)
    assert result["accepted_candidate_reselections"] == 1
    assert result["exhausted_candidate_selections"] == 1
    assert result["immediate_retry_violations"] == 1
    assert result["budget_violations"] == 0
    assert (result["retries"], result["successful_retries"]) == (3, 2)
    assert result["exhausted_candidates"] == 0
    assert analysis.replay_policy(attempts, pool.recipes, budget=6, max_attempts=2)["budget_violations"] == 1
    wrong = [attempt(0, "ACCEPTED") | {"candidate_id": 999}]
    assert analysis.replay_policy(wrong, pool.recipes, 10, 2)["unknown_candidate_selections"] == 1


def test_early_stop_is_carried_forward_over_the_whole_budget(tmp_path, pool, evaluator):
    directory = write_campaign(tmp_path, pool)
    result = analyzed(directory, pool, evaluator)
    row = result["row"]
    first = pool.recipes[initial_design(100, len(pool), 4)[0]].candidate_id
    everything = [r.candidate_id for r in pool.recipes]
    expected = 1 / occupied_cells(pool, everything, 8)
    assert row["evaluable"] and row["status"] == "stopped_insufficient_observations"
    assert (row["attempts"], row["accepted"], row["response_failures"]) == (7, 1, 6)
    assert (row["retries"], row["successful_retries"], row["retry_success_rate"]) == (3, 0, 0.0)
    assert row["exhausted_candidates"] == 3
    assert row["accepted_per_attempted"] == pytest.approx(1 / 7)
    assert result["trajectories"][8] == pytest.approx([expected] * 20)
    assert row["final_8"] == pytest.approx(expected) and row["aurc_8"] == pytest.approx(expected)
    assert row["accepted5_8"] is None
    assert row["initial_attempts"] == 7 and row["planner_attempts"] == 0
    assert row["planner_unobserved_solvent_frequency"] is None
    assert row["initial_first_attempts"] == 4 and row["distinct_solvents"] == 1
    assert row["tie_frequency"] is None
    for name in analysis.OPERATIONAL_COUNTS[-4:]:
        assert row[name] == 0


def test_history_without_a_finish_record_is_bounded_not_reconstructed(tmp_path, pool, evaluator):
    directory = write_campaign(tmp_path, pool)
    path = directory / "history.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    result = analyzed(directory, pool, evaluator)
    value = 1 / occupied_cells(pool, [r.candidate_id for r in pool.recipes], 8)
    assert not result["row"]["evaluable"]
    assert result["row"]["issue"] == "0 campaign_finished records"
    assert "final_8" not in result["row"] and result["trajectories"] == {}
    lower, upper = result["bounds"][8]
    assert lower == pytest.approx([value] * 20)
    assert upper == pytest.approx([value] * 7 + [1.0] * 13)


def test_missing_and_unreadable_histories(tmp_path, pool, evaluator):
    absent = analyzed(tmp_path / "nothing", pool, evaluator)
    assert absent["row"]["issue"] == "no history file"
    assert absent["bounds"][8] == ([0.0] * 20, [1.0] * 20)
    directory = write_campaign(tmp_path, pool)
    with (directory / "history.jsonl").open("a", encoding="utf-8") as handle:
        handle.write('{"cut off')
    assert analyzed(directory, pool, evaluator)["row"]["issue"].startswith("unreadable history line")


def test_campaign_of_another_configuration_is_not_used(tmp_path, pool, evaluator):
    directory = write_campaign(tmp_path, pool)
    result = analyzed(directory, pool, evaluator, seed=101)
    assert result["row"]["issue"] == "configuration differs from the protocol"
    assert result["bounds"][8][0] == [0.0] * 20


def test_full_analysis_writes_labelled_tables(tmp_path, pool, evaluator, monkeypatch):
    monkeypatch.setattr(analysis, "load_protocol", lambda _: PROTOCOL)
    for scenario in PROTOCOL["scenarios"]:
        for method in PROTOCOL["methods"]:
            for seed in (100, 101):
                if (scenario, method, seed) != ("fault_free", "random", 101):
                    write_campaign(tmp_path / "runs", pool, scenario, method, seed)
    overview = analysis.analyze("unused", [100, 101], tmp_path / "runs", tmp_path / "out", evaluator, pool.recipes)
    assert overview["campaigns"] == 12 and len(overview["not_evaluable"]) == 1

    def table(name):
        with (tmp_path / "out" / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    campaigns = table("campaigns")
    clean = next(r for r in campaigns if r["scenario"] == "fault_free" and r["method"] == "maxvar")
    assert clean["status"] == "completed_pool_exhausted" and clean["attempts"] == "12"
    assert float(clean["final_8"]) == 1.0
    assert clean["retry_success_rate"] == "not applicable"
    stopped = next(r for r in campaigns if r["scenario"] == "fault_injected" and r["method"] == "maxvar")
    assert stopped["accepted5_8"] == "missing"
    paired = table("paired")
    versus_random = next(
        r for r in paired if r["comparison"] == "beacon_minus_random" and r["fixed"] == "fault_free" and r["metric"] == "final_8"
    )
    assert versus_random["n"] == "1" and versus_random["missing_seeds"] == "101"
    bounds = next(r for r in table("bounds") if r["scenario"] == "fault_free" and r["method"] == "random" and r["bins"] == "8")
    assert bounds["not_evaluable"] == "1"
    assert float(bounds["final_lower"]) == pytest.approx(0.5) and float(bounds["final_upper"]) == pytest.approx(1.0)
    trajectory = [r for r in table("trajectories") if r["method"] == "maxvar" and r["bins"] == "8"]
    assert len(trajectory) == 2 * 2 * 20
    assert json.loads((tmp_path / "out" / "overview.json").read_text(encoding="utf-8"))["campaigns"] == 12


def test_wrong_fault_rates_are_a_configuration_mismatch(tmp_path, pool, evaluator):
    directory = write_campaign(tmp_path, pool)
    other = PROTOCOL | {"scenarios": {"fault_injected": {"response_failure": 0.5, "invalid_observation": 0.0}}}
    result = analysis.analyze_campaign(directory, other, "fault_injected", "maxvar", 100, evaluator, pool.recipes)
    assert result["row"]["issue"] == "fault rates differ from the protocol"
