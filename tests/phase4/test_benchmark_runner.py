"""Protocol guards, isolation between campaigns and agreement with the single-campaign command line."""

import json

import pytest
from sdl_fixtures import decisions, final_states, requires_raw_data

from virtual_sdl import PROJECT_ROOT, benchmark, cli
from virtual_sdl.benchmark import campaign_directory, load_protocol, parse_seeds, run_benchmark
from virtual_sdl.history import read_history
from virtual_sdl.records import ValidationError

PROTOCOL_PATH = PROJECT_ROOT / "configs" / "benchmark.json"
SHORT = {"initial_selections": 6, "attempt_budget": 10}


def short_protocol(tmp_path, **changes):
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8")) | SHORT | changes
    path = tmp_path / "protocol.json"
    path.write_text(json.dumps(protocol), encoding="utf-8")
    return path


def test_frozen_protocol_matches_the_researcher_specification():
    protocol = load_protocol(PROTOCOL_PATH)
    assert protocol["methods"] == ["random", "maxvar", "beacon"]
    assert protocol["benchmark_seeds"] == list(range(20))
    assert protocol["development_seeds"] == [100, 101, 102, 103]
    assert protocol["scenarios"] == {
        "fault_free": {"response_failure": 0.0, "invalid_observation": 0.0},
        "fault_injected": {"response_failure": 0.1, "invalid_observation": 0.1},
    }
    assert (protocol["initial_selections"], protocol["attempt_budget"], protocol["max_attempts_per_candidate"]) == (10, 40, 2)
    assert (protocol["primary_bins"], protocol["sensitivity_bins"], protocol["accepted_checkpoint"]) == (8, [5, 10], 30)
    assert protocol["representative_seed"] == 0 and protocol["bootstrap"]["resamples"] == 10000
    assert protocol["frozen"]["fit_policy"] == "bounded_restart" and protocol["frozen"]["neighbours"] == 10


@pytest.mark.parametrize(
    "changes", [{"extra": 1}, {"development_seeds": [0]}, {"methods": ["greedy"]}, {"sensitivity_bins": [4]}]
)
def test_inconsistent_protocols_are_rejected(tmp_path, changes):
    with pytest.raises(ValidationError):
        load_protocol(short_protocol(tmp_path, **changes))


def test_seed_lists():
    assert parse_seeds("0-4") == [0, 1, 2, 3, 4]
    assert parse_seeds("0,3,5-6") == [0, 3, 5, 6]
    with pytest.raises(ValidationError):
        parse_seeds("1,0-2")


@requires_raw_data
def test_settings_that_differ_from_the_code_stop_the_run(tmp_path):
    frozen = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))["frozen"]
    with pytest.raises(ValidationError):
        run_benchmark(short_protocol(tmp_path, frozen=frozen | {"neighbours": 5}), [100], tmp_path / "out")
    with pytest.raises(ValidationError):
        run_benchmark(short_protocol(tmp_path), [57], tmp_path / "out")
    assert not (tmp_path / "out").exists()


@requires_raw_data
def test_benchmark_seeds_need_a_clean_tree(tmp_path, monkeypatch):
    dirty = {"project_commit": "x", "project_changes": " M file", "official_commit": "y", "official_changes": ""}
    monkeypatch.setattr(benchmark, "working_tree_state", lambda: dirty)
    with pytest.raises(ValidationError, match="clean working tree"):
        run_benchmark(short_protocol(tmp_path), [0], tmp_path / "out")
    assert not (tmp_path / "out").exists()


@requires_raw_data
def test_existing_campaigns_are_not_overwritten(tmp_path):
    campaign_directory(tmp_path / "out", "fault_free", "random", 100).mkdir(parents=True)
    with pytest.raises(ValidationError, match="not overwritten"):
        run_benchmark(short_protocol(tmp_path), [100], tmp_path / "out")


@requires_raw_data
def test_runner_matches_the_command_line_and_shares_designs_and_faults(tmp_path):
    rates = {"response_failure": 0.2, "invalid_observation": 0.2}
    scenarios = {"fault_free": {"response_failure": 0.0, "invalid_observation": 0.0}, "fault_injected": rates}
    path = short_protocol(tmp_path, scenarios=scenarios)
    manifest = run_benchmark(path, [100, 101], tmp_path / "out", report=lambda _: None)
    assert [e["status"] for e in manifest["campaigns"]] == ["completed_budget"] * 12

    initial, faults = {}, {}
    for seed in (100, 101):
        for scenario in scenarios:
            for method in ("random", "maxvar", "beacon"):
                directory = campaign_directory(tmp_path / "out", scenario, method, seed)
                events = read_history(directory)
                chosen = [e["candidate_index"] for e in events if e["event"] == "decision" and e["phase"] == "initial"]
                initial.setdefault(seed, []).append(chosen)
                if scenario == "fault_injected":
                    log = json.loads((directory / "fault_log.json").read_text(encoding="utf-8"))
                    faults.setdefault(seed, []).append([(f["attempt_number"], f["kind"], f["variant"]) for f in log])
                    single = tmp_path / "single" / f"{method}-{seed}"
                    arguments = ["run", "--method", method, "--seed", str(seed), "--initial", "6", "--budget", "10"]
                    arguments += ["--max-attempts", "2", "--output", str(single)]
                    arguments += ["--response-failure-rate", "0.2", "--invalid-observation-rate", "0.2"]
                    assert cli.main(arguments) == 0
                    other = read_history(single)
                    assert decisions(other) == decisions(events)
                    assert [(s["candidate_id"], s["state"]) for s in final_states(other)] == [
                        (s["candidate_id"], s["state"]) for s in final_states(events)
                    ]
    for seed in (100, 101):
        length = min(len(chosen) for chosen in initial[seed])
        assert length >= 1
        assert all(chosen[:length] == initial[seed][0][:length] for chosen in initial[seed])
        assert faults[seed][0] == faults[seed][1] == faults[seed][2]
    assert initial[100][0] != initial[101][0]
