import json
from dataclasses import replace

import lifsi_smoke
import pytest
from sdl_fixtures import (
    METHODS,
    decisions,
    final_states,
    requires_raw_data,
    run_synthetic,
    synthetic_pool,
    synthetic_reference,
)

from virtual_sdl.cli import main
from virtual_sdl.evaluation import ReachabilityEvaluator, evaluate_campaign, load_lifsi_evaluator
from virtual_sdl.history import CampaignHistory, read_history
from virtual_sdl.laboratory import VirtualLaboratory, load_lifsi_laboratory
from virtual_sdl.orchestrator import Campaign, CampaignConfig
from virtual_sdl.planners import make_planner
from virtual_sdl.pool import load_lifsi_pool
from virtual_sdl.records import ValidationError

HAND_REFERENCE = {1: (1.0, 1.0), 2: (100.0, 100.0), 3: (10.0, 10**0.9), 4: (10**0.9, 10**1.1)}


def test_reachability_by_hand():
    evaluator = ReachabilityEvaluator(HAND_REFERENCE)
    assert evaluator.reachable_cells(5) == 3
    assert evaluator.series([None, 3, 4, 1, 2], 5) == pytest.approx([0.0, 1 / 3, 1 / 3, 2 / 3, 1.0])


@requires_raw_data
def test_lifsi_reachable_cells_agree_with_the_independent_audit():
    lifsi_smoke.prepare_lifsi_files()
    evaluator = load_lifsi_evaluator()
    assert [evaluator.reachable_cells(bins) for bins in (8, 5, 10)] == [29, 14, 37]


class MiscalibratedLaboratory(VirtualLaboratory):
    def characterize(self, sample):
        measurement = super().characterize(sample)
        return replace(measurement, conductivity=measurement.conductivity * 1000.0)


def test_evaluation_uses_reference_values_of_accepted_candidates(tmp_path):
    pool = synthetic_pool()
    reference = synthetic_reference(pool)
    laboratory = MiscalibratedLaboratory(pool.recipes, reference)
    run_synthetic(tmp_path, "random", laboratory=laboratory)
    evaluator = ReachabilityEvaluator(reference)
    report = evaluate_campaign(tmp_path, evaluator)
    accepted = [s["candidate_id"] for s in final_states(read_history(tmp_path))]
    assert report["accepted"] == 8 and report["within_budget"] and report["repeated_accepted_candidates"] == 0
    assert report["reachability"]["8x8"]["final"] == evaluator.reachability(accepted, 8) > 0
    assert len(report["reachability"]["8x8"]["series"]) == 8


@requires_raw_data
@pytest.mark.parametrize("method", METHODS)
def test_command_line_campaign_on_lifsi(tmp_path, capsys, method):
    output = tmp_path / method
    code = main(["run", "--method", method, "--seed", "100", "--initial", "10", "--budget", "12", "--output", str(output)])
    assert code == 0
    events = read_history(output)
    assert events[-1]["status"] == "completed_budget" and events[-1]["accepted"] == 12
    environment = events[0]["environment"]
    assert environment["fault_injection"] == "disabled"
    assert environment["packages"]["botorch"] and len(environment["source_sha256"]) == 64
    assert main(["evaluate", "--campaign", str(output)]) == 0
    report = json.loads((output / "evaluation.json").read_text(encoding="utf-8"))
    assert report["attempts"] == 12 and report["repeated_accepted_candidates"] == 0


@requires_raw_data
def test_configuration_file_and_command_line_precedence(tmp_path):
    config = tmp_path / "campaign.json"
    config.write_text(json.dumps({"method": "random", "attempt_budget": 30, "output": str(tmp_path / "x")}), "utf-8")
    assert main(["run", "--config", str(config), "--budget", "11", "--output", str(tmp_path / "run")]) == 0
    assert read_history(tmp_path / "run")[0]["configuration"]["attempt_budget"] == 11
    config.write_text(json.dumps({"method": "random", "budget": 3}), "utf-8")
    with pytest.raises(ValidationError, match="Unknown configuration keys"):
        main(["run", "--config", str(config), "--output", str(tmp_path / "y")])


@requires_raw_data
@pytest.mark.parametrize("method", ["maxvar", "beacon"])
def test_lifsi_decisions_ignore_unmeasured_reference_outcomes(tmp_path, method):
    lifsi_smoke.prepare_lifsi_files()
    pool = load_lifsi_pool()

    def run(directory, laboratory):
        config = CampaignConfig(method, 100, initial_selections=10, attempt_budget=14)
        history = CampaignHistory(directory, "leakage", method, 100)
        Campaign(config, pool, make_planner(method), laboratory, history, report=lambda _: None).run()
        return decisions(read_history(directory))

    original = load_lifsi_laboratory()
    first = run(tmp_path / "first", original)
    reference = lifsi_smoke.load_reference()
    values = {int(r[0]): (float(r[1]), float(r[2])) for r in reference.itertuples(index=False, name=None)}
    measured = set(original.measured_candidate_ids)
    assert len(measured) == 14
    changed = {k: v if k in measured else (v[0] * 937.0, v[1] / 731.0) for k, v in values.items()}
    assert run(tmp_path / "second", VirtualLaboratory(pool.recipes, changed)) == first
