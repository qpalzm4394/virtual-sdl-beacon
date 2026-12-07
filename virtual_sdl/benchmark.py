"""Sequential benchmark runner for a frozen protocol."""

import json
import time
import traceback
from datetime import datetime
from pathlib import Path

import electrolyte_gp
import lifsi_smoke
import official_beacon
from virtual_sdl import PROJECT_ROOT, planners
from virtual_sdl.campaigns import execute_campaign, input_hashes
from virtual_sdl.environment import describe_environment, git_output
from virtual_sdl.evaluation import BIN_COUNTS
from virtual_sdl.faults import FaultRates
from virtual_sdl.orchestrator import CampaignConfig
from virtual_sdl.pool import load_lifsi_pool
from virtual_sdl.records import ValidationError

REQUIRED_KEYS = {
    "name",
    "methods",
    "scenarios",
    "benchmark_seeds",
    "development_seeds",
    "initial_selections",
    "attempt_budget",
    "max_attempts_per_candidate",
    "primary_bins",
    "sensitivity_bins",
    "accepted_checkpoint",
    "bootstrap",
    "representative_seed",
    "frozen",
}


def load_protocol(path: Path) -> dict:
    protocol = json.loads(Path(path).read_text(encoding="utf-8"))
    difference = sorted(set(protocol) ^ REQUIRED_KEYS)
    if difference:
        raise ValidationError(f"Protocol keys missing or unknown: {difference}")
    if set(protocol["benchmark_seeds"]) & set(protocol["development_seeds"]):
        raise ValidationError("Benchmark and development seeds overlap")
    if set(protocol["methods"]) - set(planners.PLANNERS):
        raise ValidationError("Unknown method in the protocol")
    if {protocol["primary_bins"], *protocol["sensitivity_bins"]} != set(BIN_COUNTS):
        raise ValidationError("Protocol grids differ from the evaluator grids")
    return protocol


def check_frozen_settings(protocol: dict) -> None:
    """The settings written in the protocol must be the ones the code will use."""
    actual = {
        "pool_size": len(load_lifsi_pool()),
        "fit_policy": planners.OPERATING_FIT_POLICY.name,
        "neighbours": electrolyte_gp.NEIGHBOURS,
        "tie_relative_tolerance": planners.TIE_RELATIVE_TOLERANCE,
        "minimum_model_observations": planners.MINIMUM_MODEL_OBSERVATIONS,
    }
    if actual != protocol["frozen"]:
        raise ValidationError(f"Frozen settings differ from the code: {actual} != {protocol['frozen']}")


def working_tree_state() -> dict:
    return {
        "project_commit": git_output("rev-parse", "HEAD"),
        "project_changes": git_output("--no-optional-locks", "status", "--porcelain"),
        "official_commit": official_beacon.commit_hash(),
        "official_changes": git_output("-C", str(official_beacon.OFFICIAL_ROOT), "--no-optional-locks", "status", "--porcelain"),
    }


def require_clean_tree() -> None:
    state = working_tree_state()
    if state["project_changes"] or state["official_changes"]:
        raise ValidationError(f"Benchmark seeds need a clean working tree: {state}")


def campaign_directory(output: Path, scenario: str, method: str, seed: int) -> Path:
    return Path(output) / scenario / method / f"seed-{seed:03d}"


def run_benchmark(protocol_path: Path, seeds: list[int], output: Path, report=print) -> dict:
    protocol = load_protocol(protocol_path)
    lifsi_smoke.prepare_lifsi_files()
    check_frozen_settings(protocol)
    known = set(protocol["benchmark_seeds"]) | set(protocol["development_seeds"])
    if not seeds or set(seeds) - known:
        raise ValidationError(f"Seeds must be listed in the protocol: {seeds}")
    is_benchmark = bool(set(seeds) & set(protocol["benchmark_seeds"]))
    if is_benchmark:
        require_clean_tree()
    plan = [
        (seed, scenario, method)
        for seed in seeds
        for scenario in protocol["scenarios"]
        for method in protocol["methods"]
    ]
    existing = [str(d) for d in (campaign_directory(output, s, m, seed) for seed, s, m in plan) if d.exists()]
    if existing:
        raise ValidationError(f"Campaign directories already exist and are not overwritten: {existing[:3]}")

    protocol_sha256 = lifsi_smoke.file_sha256(Path(protocol_path))
    manifest = {
        "protocol": protocol,
        "protocol_sha256": protocol_sha256,
        "seeds": seeds,
        "benchmark_seeds_included": is_benchmark,
        "tree": working_tree_state(),
        "environment": describe_environment() | input_hashes(),
        "started": datetime.now().isoformat(),
        "campaigns": [],
    }
    started = time.perf_counter()
    for number, (seed, scenario, method) in enumerate(plan, start=1):
        directory = campaign_directory(output, scenario, method, seed)
        directory.mkdir(parents=True)
        config = CampaignConfig(
            method,
            seed,
            protocol["initial_selections"],
            protocol["attempt_budget"],
            protocol["max_attempts_per_candidate"],
        )
        rates = FaultRates(**protocol["scenarios"][scenario])
        entry = {"seed": seed, "scenario": scenario, "method": method}
        campaign_started = time.perf_counter()
        with (directory / "console.log").open("w", encoding="utf-8") as console:
            try:
                result = execute_campaign(
                    config,
                    rates,
                    directory,
                    f"{scenario}-{method}-s{seed}",
                    {"scenario": scenario, "protocol_sha256": protocol_sha256},
                    report=lambda line: print(line, file=console, flush=True),
                )
                entry |= {"status": result.status, "attempts": result.attempts, "accepted": result.accepted}
                entry["termination_reason"] = result.termination_reason
            except Exception as error:
                trace = traceback.format_exc()
                print(trace, file=console)
                report(trace)
                entry |= {"status": "failed_software", "error": f"{type(error).__name__}: {error}"}
        entry["wall_seconds"] = time.perf_counter() - campaign_started
        manifest["campaigns"].append(entry)
        report(
            f"[{number}/{len(plan)}] seed {seed:3d} {scenario:14s} {method:6s} {entry['status']}"
            f" attempts {entry.get('attempts')} accepted {entry.get('accepted')} {entry['wall_seconds']:.2f} s"
        )
    manifest["wall_seconds"] = time.perf_counter() - started
    manifest["tree_after"] = working_tree_state()
    name = f"manifest-s{min(seeds):03d}-s{max(seeds):03d}.json"
    (Path(output) / name).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    statuses = [entry["status"] for entry in manifest["campaigns"]]
    report(f"campaigns {len(statuses)}: " + str({s: statuses.count(s) for s in sorted(set(statuses))}))
    report(f"wall seconds {manifest['wall_seconds']:.1f}; manifest {name}")
    return manifest


def parse_seeds(text: str) -> list[int]:
    seeds = []
    for part in text.split(","):
        first, _, last = part.partition("-")
        seeds.extend(range(int(first), int(last or first) + 1))
    if len(seeds) != len(set(seeds)):
        raise ValidationError(f"Repeated seeds: {text}")
    return seeds
