"""Append-only JSONL experiment history and a CSV summary with one row per attempt."""

import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path

HISTORY_NAME = "history.jsonl"
SUMMARY_NAME = "summary.csv"
SUMMARY_COLUMNS = [
    "campaign_id",
    "method",
    "seed",
    "attempt_id",
    "candidate_id",
    "sample_id",
    "phase",
    "candidate_attempt",
    "state",
    "accepted",
    "retry_decision",
    "remaining_budget",
    "conductivity_mS_per_cm",
    "viscosity_mPa_s",
    "log10_conductivity",
    "log10_viscosity",
    "acquisition_score",
    "planner_seconds",
    "reasons",
]


def json_safe(value):
    """Keep the file strict JSON: non-finite numbers are written as text."""
    if isinstance(value, dict):
        return {str(key): json_safe(entry) for key, entry in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(entry) for entry in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


class CampaignHistory:
    def __init__(self, directory: Path, campaign_id: str, method: str, seed: int):
        self.directory = Path(directory)
        self.path = self.directory / HISTORY_NAME
        if self.path.exists():
            raise FileExistsError(f"A campaign history already exists in {self.directory}")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.identity = {"campaign_id": campaign_id, "method": method, "seed": seed}

    def record(self, event: str, **fields) -> None:
        entry = {**self.identity, "event": event, "time": datetime.now(timezone.utc).isoformat(), **fields}
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(json_safe(entry), allow_nan=False, ensure_ascii=False) + "\n")

    def write_summary(self, rows: list[dict]) -> None:
        with (self.directory / SUMMARY_NAME).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=SUMMARY_COLUMNS)
            writer.writeheader()
            writer.writerows({**self.identity, **row} for row in rows)


def read_history(directory: Path) -> list[dict]:
    with (Path(directory) / HISTORY_NAME).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]
