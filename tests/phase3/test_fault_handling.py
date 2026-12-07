import ast
import csv
import json
import math
from collections import Counter

import electrolyte_gp
import numpy as np
import pytest
import torch
from botorch.exceptions.errors import ModelFittingError
from sdl_fixtures import (
    METHODS,
    decisions,
    final_states,
    requires_raw_data,
    run_synthetic,
    synthetic_laboratory,
    synthetic_pool,
    synthetic_reference,
)

from virtual_sdl import PROJECT_ROOT
from virtual_sdl.cli import main
from virtual_sdl.evaluation import ReachabilityEvaluator, evaluate_campaign
from virtual_sdl.faults import (
    INVALID_VALUES,
    FaultInjectingLaboratory,
    FaultKind,
    FaultRates,
    InjectedFault,
    scheduled_fault,
)
from virtual_sdl.history import read_history
from virtual_sdl.orchestrator import decision_seed, initial_design
from virtual_sdl.planners import make_planner
from virtual_sdl.records import ValidationError

STANDARD = FaultRates(0.1, 0.1)
HEAVY = FaultRates(0.25, 0.25)
SILENT = InjectedFault(FaultKind.RESPONSE_FAILURE)
NORMAL = InjectedFault(FaultKind.NORMAL)


def invalid(variant: str, outcome: str = "viscosity") -> InjectedFault:
    return InjectedFault(FaultKind.INVALID_OBSERVATION, variant, outcome)


def scripted(faults: dict, reference=None) -> FaultInjectingLaboratory:
    pool = synthetic_pool()
    return FaultInjectingLaboratory(synthetic_laboratory(pool, reference), lambda number: faults.get(number, NORMAL))


def seeded(rates: FaultRates, seed: int = 100, reference=None) -> FaultInjectingLaboratory:
    pool = synthetic_pool()
    laboratory = synthetic_laboratory(pool, reference)
    return FaultInjectingLaboratory(laboratory, lambda number: scheduled_fault(seed, number, rates))


def always(fault: InjectedFault) -> FaultInjectingLaboratory:
    pool = synthetic_pool()
    return FaultInjectingLaboratory(synthetic_laboratory(pool), lambda number: fault)


def retry_events(events: list[dict]) -> list[dict]:
    return [event for event in events if event["event"] == "retry_decision"]


def strict_json_lines(directory):
    def refuse(token):
        raise ValueError(f"non-standard JSON token {token}")

    text = (directory / "history.jsonl").read_text(encoding="utf-8")
    return [json.loads(line, parse_constant=refuse) for line in text.splitlines()]


def test_schedule_depends_only_on_seed_and_attempt_number():
    first = [scheduled_fault(100, n, HEAVY) for n in range(1, 41)]
    np.random.random(1000)
    torch.rand(1000)
    assert [scheduled_fault(100, n, HEAVY) for n in range(1, 41)] == first
    assert [scheduled_fault(101, n, HEAVY) for n in range(1, 41)] != first
    assert all(scheduled_fault(100, n, FaultRates()) == NORMAL for n in range(1, 200))


def test_schedule_uses_its_own_random_stream():
    fault_state = np.random.SeedSequence([100, 5, 0xFA17]).generate_state(1)[0]
    assert fault_state != decision_seed(100, 5)


def test_schedule_frequencies_and_variants():
    faults = [scheduled_fault(7, n, STANDARD) for n in range(1, 20001)]
    counts = Counter(fault.kind for fault in faults)
    for kind, rate in ((FaultKind.NORMAL, 0.8), (FaultKind.RESPONSE_FAILURE, 0.1), (FaultKind.INVALID_OBSERVATION, 0.1)):
        assert abs(counts[kind] / 20000 - rate) <= 5 * math.sqrt(rate * (1 - rate) / 20000)
    assert {f.variant for f in faults if f.variant} == set(INVALID_VALUES)
    assert {f.outcome for f in faults if f.outcome} == {"conductivity", "viscosity"}


@pytest.mark.parametrize("rates", [(-0.1, 0.0), (0.6, 0.6), (float("nan"), 0.0)])
def test_invalid_rates_are_rejected(rates):
    with pytest.raises(ValidationError):
        FaultRates(*rates)


def test_methods_receive_the_same_faults_and_initial_candidates(tmp_path):
    logs, initial = {}, {}
    for method in METHODS:
        laboratory = seeded(HEAVY)
        _, _, events = run_synthetic(tmp_path / method, method, laboratory=laboratory, attempt_budget=14)
        logs[method] = {entry["attempt_number"]: (entry["kind"], entry["variant"], entry["outcome"]) for entry in laboratory.injected}
        initial[method] = [(s["candidate_index"], s["state"]) for s in final_states(events) if s["phase"] == "initial"]
    for method in METHODS:
        assert all(logs[method][n] == logs["random"][n] for n in set(logs[method]) & set(logs["random"]))
        expected = {n: scheduled_fault(100, n, HEAVY) for n in logs[method]}
        assert all(logs[method][n] == (f.kind, f.variant, f.outcome) for n, f in expected.items())
    assert initial["random"] == initial["maxvar"] == initial["beacon"]
    assert list(dict.fromkeys(i for i, _ in initial["random"])) == initial_design(100, 12, 4)


def test_retry_after_missing_response_succeeds(tmp_path):
    result, campaign, events = run_synthetic(tmp_path, "random", laboratory=scripted({1: SILENT}))
    first, second = final_states(events)[:2]
    assert (first["state"], second["state"]) == ("FAILED", "ACCEPTED")
    assert first["candidate_id"] == second["candidate_id"] and first["sample_id"] != second["sample_id"]
    assert (first["candidate_attempt"], second["candidate_attempt"]) == (1, 2)
    assert (first["accepted"], second["accepted"]) == (False, True)
    assert [s["remaining_budget"] for s in final_states(events)] == [7, 6, 5, 4, 3, 2, 1, 0]
    assert [(e["decision"], e["candidate_status"]) for e in retry_events(events)] == [("retry", "retrying")]
    assert "observation" not in " ".join(k for e in events if e.get("attempt_id") == "A001" for k in e)
    assert (result.attempts, result.accepted) == (8, 7)


@pytest.mark.parametrize("variant", sorted(INVALID_VALUES))
@pytest.mark.parametrize("outcome", ["conductivity", "viscosity"])
def test_retry_after_invalid_observation_succeeds_and_is_recorded_safely(tmp_path, variant, outcome):
    result, campaign, events = run_synthetic(tmp_path, "random", laboratory=scripted({1: invalid(variant, outcome)}))
    first, second = final_states(events)[:2]
    assert (first["state"], second["state"]) == ("REJECTED", "ACCEPTED")
    assert first["reasons"] and outcome in first["reasons"][0]
    assert strict_json_lines(tmp_path)
    measured = next(e for e in events if e.get("state") == "MEASURED" and e["attempt_id"] == "A001")
    expected = {"nan": "nan", "inf": "inf", "missing": None, "zero": 0.0, "negative": -1.0}[variant]
    assert measured["observation"][outcome] == expected
    assert len(campaign.accepted_outcomes) == result.accepted == 7
    assert np.isfinite(np.array(campaign.accepted_outcomes)).all()


def test_second_failure_exhausts_the_candidate(tmp_path):
    result, _, events = run_synthetic(tmp_path, "random", laboratory=scripted({1: SILENT, 2: invalid("nan")}), attempt_budget=40)
    states = final_states(events)
    exhausted = states[0]["candidate_id"]
    assert [s["candidate_id"] for s in states].count(exhausted) == 2
    assert [(e["decision"], e["candidate_status"]) for e in retry_events(events)] == [
        ("retry", "retrying"),
        ("no_retry", "EXHAUSTED"),
    ]
    assert (result.status, result.attempts, result.accepted) == ("completed_pool_exhausted", 13, 11)


def test_no_retry_without_remaining_budget(tmp_path):
    result, _, events = run_synthetic(tmp_path, "random", laboratory=scripted({4: SILENT}), attempt_budget=4)
    assert (result.status, result.attempts, result.accepted) == ("completed_budget", 4, 3)
    last = retry_events(events)[-1]
    assert (last["decision"], last["candidate_status"], last["remaining_budget"]) == ("no_retry", "not exhausted", 0)
    assert "budget" in last["reason"] and "budget" in events[-1]["termination_reason"]


@pytest.mark.parametrize("fault", [SILENT, invalid("inf")])
def test_total_failure_ends_random_search_without_looping(tmp_path, fault):
    result, campaign, events = run_synthetic(tmp_path, "random", laboratory=always(fault), attempt_budget=40)
    assert (result.status, result.attempts, result.accepted) == ("completed_pool_exhausted", 24, 0)
    assert sum(e["candidate_status"] == "EXHAUSTED" for e in retry_events(events)) == 12
    assert campaign.accepted_indices == []


@pytest.mark.parametrize("method", METHODS)
def test_total_failure_within_the_initial_phase_ends_on_budget(tmp_path, method):
    result, _, _ = run_synthetic(tmp_path, method, laboratory=always(SILENT), attempt_budget=7)
    assert (result.status, result.attempts, result.accepted) == ("completed_budget", 7, 0)


@pytest.mark.parametrize("method", ["maxvar", "beacon"])
@pytest.mark.parametrize("successes", [0, 1])
def test_model_planners_stop_when_observations_are_insufficient(tmp_path, method, successes):
    faults = {n: SILENT for n in range(1 + successes, 41)}
    result, _, events = run_synthetic(tmp_path, method, laboratory=scripted(faults), attempt_budget=40)
    assert result.status == "stopped_insufficient_observations"
    assert (result.attempts, result.accepted) == (8 - successes, successes)
    assert not [e for e in events if e["event"] == "campaign_failed"]
    assert "accepted observations" in events[-1]["termination_reason"]


def test_two_accepted_observations_are_enough(tmp_path):
    faults = {n: SILENT for n in range(3, 7)}
    result, _, events = run_synthetic(tmp_path, "beacon", laboratory=scripted(faults), attempt_budget=7)
    assert (result.status, result.attempts, result.accepted) == ("completed_budget", 7, 3)
    planned = next(e for e in events if e["event"] == "decision" and e["phase"] == "planner")
    assert planned["accepted_observations"] == 2 and planned["diagnostics"]["neighbours_used"] == 2


class RecordingPlanner:
    def __init__(self, method):
        self.planner, self.name, self.contexts = make_planner(method), method, []

    def propose(self, context):
        self.contexts.append(context)
        return self.planner.propose(context)


@pytest.mark.parametrize("method", METHODS)
def test_only_accepted_observations_reach_the_planner(tmp_path, method):
    planner = RecordingPlanner(method)
    pool = synthetic_pool()
    _, campaign, events = run_synthetic(tmp_path, method, laboratory=seeded(HEAVY), planner=planner, attempt_budget=40)
    states = final_states(events)
    accepted = [s["candidate_index"] for s in states if s["state"] == "ACCEPTED"]
    assert len(accepted) == len(set(accepted)) and accepted == campaign.accepted_indices
    assert {s["state"] for s in states} == {"ACCEPTED", "REJECTED", "FAILED"}
    assert planner.contexts
    for context in planner.contexts:
        known = list(context.accepted_indices)
        assert known == accepted[: len(known)] and not context.eligible[known].any()
        reference = synthetic_reference(pool)
        expected = np.log10([reference[pool.recipes[i].candidate_id] for i in known])
        assert np.allclose(context.accepted_outcomes, expected, rtol=0, atol=1e-12)
    assert max(Counter(s["candidate_index"] for s in states).values()) <= 2


@pytest.mark.parametrize("method", METHODS)
def test_faulty_campaigns_are_reproducible_and_leak_free(tmp_path, method):
    pool = synthetic_pool()
    first_laboratory = seeded(HEAVY)
    _, campaign, first = run_synthetic(tmp_path / "first", method, laboratory=first_laboratory, attempt_budget=12)
    second_laboratory = seeded(HEAVY)
    second = run_synthetic(tmp_path / "second", method, laboratory=second_laboratory, attempt_budget=12)[2]
    assert decisions(first) == decisions(second)
    assert first_laboratory.injected == second_laboratory.injected
    accepted = {pool.recipes[i].candidate_id for i in campaign.accepted_indices}
    changed = {
        key: value if key in accepted else (value[0] * 937.0, value[1] / 731.0)
        for key, value in synthetic_reference(pool).items()
    }
    assert len(changed) > len(accepted)
    third = run_synthetic(tmp_path / "third", method, laboratory=seeded(HEAVY, reference=changed), attempt_budget=12)[2]
    assert decisions(first) == decisions(third)
    assert [(s["candidate_id"], s["state"]) for s in final_states(first)] == [
        (s["candidate_id"], s["state"]) for s in final_states(third)
    ]


@pytest.mark.parametrize("method", ["maxvar", "beacon"])
def test_computation_failure_under_faults_stops_explicitly(tmp_path, monkeypatch, method):
    def failing_fit(mll, **kwargs):
        raise ModelFittingError("all attempts failed")

    monkeypatch.setattr(electrolyte_gp, "fit_gpytorch_mll", failing_fit)
    result, _, events = run_synthetic(tmp_path, method, laboratory=seeded(HEAVY), attempt_budget=40)
    assert result.status == "failed_numerical"
    assert sum(e["event"] == "campaign_failed" for e in events) == 1


@pytest.mark.parametrize("module", ["planners", "quality", "orchestrator", "history", "pool"])
def test_decision_path_does_not_import_fault_labels(module):
    tree = ast.parse((PROJECT_ROOT / "virtual_sdl" / f"{module}.py").read_text(encoding="utf-8"))
    names = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    names += [alias.name for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names]
    assert not [name for name in names if "faults" in name]


def test_operating_metrics_and_reachability_match_an_independent_count(tmp_path):
    laboratory = seeded(HEAVY)
    run_synthetic(tmp_path, "random", laboratory=laboratory, attempt_budget=40)
    pool = synthetic_pool()
    reference = synthetic_reference(pool)
    report = evaluate_campaign(tmp_path, ReachabilityEvaluator(reference))
    with (tmp_path / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    kinds = Counter(entry["kind"] for entry in laboratory.injected)
    assert report["attempts"] == len(rows) == len(laboratory.injected)
    assert report["accepted"] == kinds["normal"]
    assert report["response_failures"] == kinds["response_failure"] > 0
    assert report["invalid_observations"] == kinds["invalid_observation"] > 0
    assert report["retries"] == sum(int(r["candidate_attempt"]) == 2 for r in rows)
    assert report["successful_retries"] == sum(r["candidate_attempt"] == "2" and r["accepted"] == "True" for r in rows)
    tries = Counter(r["candidate_id"] for r in rows)
    succeeded = {r["candidate_id"] for r in rows if r["accepted"] == "True"}
    assert report["exhausted_candidates"] == sum(n == 2 and c not in succeeded for c, n in tries.items())
    assert report["accepted_per_attempt"] == pytest.approx(kinds["normal"] / len(rows))
    assert report["computational_failures"] == 0

    values = np.log10(np.array([reference[r.candidate_id] for r in pool.recipes]))
    lower, upper = values.min(axis=0), values.max(axis=0)

    def cell(candidate_id):
        scaled = (np.log10(reference[candidate_id]) - lower) / (upper - lower)
        return tuple(np.minimum((scaled * 5).astype(int), 4))

    everything = {cell(r.candidate_id) for r in pool.recipes}
    occupied, by_attempt, by_accepted = set(), [], []
    for row in rows:
        if row["accepted"] == "True":
            occupied.add(cell(int(row["candidate_id"])))
            by_accepted.append(len(occupied) / len(everything))
        by_attempt.append(len(occupied) / len(everything))
    entry = report["reachability"]["5x5"]
    assert entry["series"] == pytest.approx(by_attempt)
    assert entry["series_by_accepted_count"] == pytest.approx(by_accepted)


@requires_raw_data
@pytest.mark.parametrize("method", METHODS)
def test_command_line_campaign_with_faults(tmp_path, capsys, method):
    output = tmp_path / method
    arguments = ["run", "--method", method, "--seed", "100", "--budget", "16", "--output", str(output)]
    assert main([*arguments, "--response-failure-rate", "0.1", "--invalid-observation-rate", "0.1"]) == 0
    events = strict_json_lines(output)
    assert events[0]["environment"]["fault_injection"] == {"response_failure": 0.1, "invalid_observation": 0.1}
    assert not [e for e in events[1:] if {"kind", "variant", "fault"} & set(e)]
    injected = json.loads((output / "fault_log.json").read_text(encoding="utf-8"))
    states = final_states(read_history(output))
    expected = {"normal": "ACCEPTED", "response_failure": "FAILED", "invalid_observation": "REJECTED"}
    assert [expected[entry["kind"]] for entry in injected] == [s["state"] for s in states]
    assert len(states) == 16
