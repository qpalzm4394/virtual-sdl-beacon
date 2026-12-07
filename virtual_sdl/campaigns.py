"""Assembly of one LiFSI campaign, shared by the command line and the benchmark runner."""

import json
from dataclasses import asdict
from pathlib import Path

import lifsi_smoke
from virtual_sdl.environment import describe_environment
from virtual_sdl.faults import FaultInjectingLaboratory, FaultRates, scheduled_fault
from virtual_sdl.history import CampaignHistory
from virtual_sdl.laboratory import load_lifsi_laboratory
from virtual_sdl.orchestrator import Campaign, CampaignConfig, CampaignResult
from virtual_sdl.planners import make_planner
from virtual_sdl.pool import load_lifsi_pool

FAULT_LOG_NAME = "fault_log.json"


def input_hashes() -> dict:
    return {
        "raw_sha256": lifsi_smoke.file_sha256(lifsi_smoke.RAW_PATH),
        "candidates_sha256": lifsi_smoke.file_sha256(lifsi_smoke.CANDIDATES_PATH),
        "reference_sha256": lifsi_smoke.file_sha256(lifsi_smoke.REFERENCE_PATH),
    }


def execute_campaign(
    config: CampaignConfig,
    rates: FaultRates,
    output: Path,
    campaign_id: str,
    extra_environment: dict | None = None,
    report=print,
) -> CampaignResult:
    """Run one campaign with a new planner, pool, laboratory and history."""
    history = CampaignHistory(output, campaign_id, config.method, config.seed)
    environment = describe_environment() | input_hashes()
    environment["fault_injection"] = asdict(rates) if rates.enabled else "disabled"
    environment |= extra_environment or {}
    laboratory = load_lifsi_laboratory()
    if rates.enabled:
        laboratory = FaultInjectingLaboratory(laboratory, lambda number: scheduled_fault(config.seed, number, rates))
    campaign = Campaign(config, load_lifsi_pool(), make_planner(config.method), laboratory, history, report=report)
    try:
        return campaign.run(environment)
    finally:
        if rates.enabled:
            (Path(output) / FAULT_LOG_NAME).write_text(json.dumps(laboratory.injected, indent=1), encoding="utf-8")
