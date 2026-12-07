"""Command line interface: ``python -m virtual_sdl run|evaluate|benchmark|analyze``."""

import argparse
import json
from dataclasses import fields
from datetime import datetime
from pathlib import Path

import lifsi_smoke
from virtual_sdl.analysis import analyze
from virtual_sdl.benchmark import parse_seeds, run_benchmark
from virtual_sdl.campaigns import execute_campaign
from virtual_sdl.evaluation import evaluate_campaign, load_lifsi_evaluator
from virtual_sdl.faults import FaultRates
from virtual_sdl.orchestrator import (
    COMPLETED_BUDGET,
    COMPLETED_EXHAUSTED,
    FAILED_NUMERICAL,
    STOPPED_INSUFFICIENT,
    CampaignConfig,
)
from virtual_sdl.planners import PLANNERS
from virtual_sdl.records import ValidationError

DEVELOPMENT_SEED = 100
EXIT_CODES = {COMPLETED_BUDGET: 0, COMPLETED_EXHAUSTED: 0, FAILED_NUMERICAL: 2, STOPPED_INSUFFICIENT: 3}
FAULT_FIELDS = {"response_failure_rate": "response_failure", "invalid_observation_rate": "invalid_observation"}
CONFIG_FIELDS = [entry.name for entry in fields(CampaignConfig)]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="virtual_sdl")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run one campaign on the LiFSI pool")
    run.add_argument("--config", type=Path, help="JSON file; command line values take precedence")
    run.add_argument("--method", choices=sorted(PLANNERS))
    run.add_argument("--seed", type=int)
    run.add_argument("--initial", type=int, dest="initial_selections")
    run.add_argument("--budget", type=int, dest="attempt_budget")
    run.add_argument("--max-attempts", type=int, dest="max_attempts_per_candidate")
    run.add_argument("--output", type=Path)
    run.add_argument("--response-failure-rate", type=float, help="injected fault rate, default 0")
    run.add_argument("--invalid-observation-rate", type=float, help="injected fault rate, default 0")
    evaluate = commands.add_parser("evaluate", help="post hoc reachability of a finished campaign")
    evaluate.add_argument("--campaign", type=Path, required=True)
    benchmark = commands.add_parser("benchmark", help="run the campaigns of a frozen protocol for some seeds")
    benchmark.add_argument("--protocol", type=Path, required=True)
    benchmark.add_argument("--seeds", required=True, help="for example 0-4 or 0,3,5-7")
    benchmark.add_argument("--output", type=Path, required=True)
    analysis = commands.add_parser("analyze", help="post hoc analysis of finished benchmark campaigns")
    analysis.add_argument("--protocol", type=Path, required=True)
    analysis.add_argument("--campaigns", type=Path, required=True)
    analysis.add_argument("--seeds", required=True)
    analysis.add_argument("--output", type=Path, required=True)
    return parser


def resolve_run_settings(arguments: argparse.Namespace) -> tuple[CampaignConfig, Path, FaultRates]:
    settings = {}
    if arguments.config:
        settings = json.loads(arguments.config.read_text(encoding="utf-8"))
        unknown = sorted(set(settings) - set(CONFIG_FIELDS) - {"output"} - set(FAULT_FIELDS))
        if unknown:
            raise ValidationError(f"Unknown configuration keys: {unknown}")
    for name in [*CONFIG_FIELDS, "output", *FAULT_FIELDS]:
        value = getattr(arguments, name)
        if value is not None:
            settings[name] = value
    settings.setdefault("seed", DEVELOPMENT_SEED)
    if "method" not in settings or "output" not in settings:
        raise ValidationError("Both a method and an output directory are required")
    output = Path(settings.pop("output"))
    rates = FaultRates(**{field: settings.pop(name) for name, field in FAULT_FIELDS.items() if name in settings})
    return CampaignConfig(**settings), output, rates


def run(arguments: argparse.Namespace) -> int:
    config, output, rates = resolve_run_settings(arguments)
    lifsi_smoke.prepare_lifsi_files()
    campaign_id = f"{config.method}-s{config.seed}-{datetime.now():%Y%m%dT%H%M%S}"
    print(f"campaign {campaign_id}")
    result = execute_campaign(config, rates, output, campaign_id)
    print(
        f"status {result.status}: {result.attempts} attempts, {result.accepted} accepted, {result.seconds:.2f} s; "
        f"history in {output}"
    )
    return EXIT_CODES.get(result.status, 1)


def evaluate(arguments: argparse.Namespace) -> int:
    report = evaluate_campaign(arguments.campaign, load_lifsi_evaluator())
    (arguments.campaign / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    summary = {key: value for key, value in report.items() if key != "reachability"}
    summary["final_reachability"] = {
        grid: f"{entry['final']:.3f} of {entry['reachable_cells']} reachable cells"
        for grid, entry in report["reachability"].items()
    }
    print(json.dumps(summary, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.command == "run":
        return run(arguments)
    if arguments.command == "evaluate":
        return evaluate(arguments)
    if arguments.command == "benchmark":
        manifest = run_benchmark(arguments.protocol, parse_seeds(arguments.seeds), arguments.output)
        return int(any(entry["status"] == "failed_software" for entry in manifest["campaigns"]))
    analyze(arguments.protocol, parse_seeds(arguments.seeds), arguments.campaigns, arguments.output)
    return 0
