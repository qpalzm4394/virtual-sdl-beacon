"""Independent checks of benchmark campaigns and their analysis.

Metrics, binning, operating rules, fault schedule and paired statistics are recomputed here from
the raw CSV and the histories without using the evaluator or the analysis modules.
"""

import argparse
import csv
import filecmp
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from virtual_sdl import cli  # noqa: E402
from virtual_sdl.analysis import analyze  # noqa: E402
from virtual_sdl.benchmark import load_protocol, parse_seeds, working_tree_state  # noqa: E402

import lifsi_smoke  # noqa: E402

CONDUCTIVITY = "Ionic Conductivity (mS/cm)"
VISCOSITY = "Viscosity (mPa·s)"
INVALID_VARIANTS = ["nan", "inf", "missing", "zero", "negative"]
OUTCOME_NAMES = ["conductivity", "viscosity"]
KNOWN_STATUSES = {
    "completed_budget",
    "completed_pool_exhausted",
    "failed_numerical",
    "failed_software",
    "stopped_insufficient_observations",
}
IDENTICAL_FIELDS = [
    "project_commit",
    "uncommitted_changes",
    "source_sha256",
    "official_beacon_commit",
    "raw_sha256",
    "candidates_sha256",
    "reference_sha256",
    "protocol_sha256",
    "python",
    "platform",
    "torch_threads",
    "packages",
]


class Checks:
    def __init__(self):
        self.results: dict[str, dict] = {}

    def add(self, name: str, passed: bool, detail: str = "") -> None:
        entry = self.results.setdefault(name, {"checked": 0, "failed": 0, "failures": []})
        entry["checked"] += 1
        if not passed:
            entry["failed"] += 1
            if len(entry["failures"]) < 20:
                entry["failures"].append(detail)

    @property
    def passed(self) -> bool:
        return all(entry["failed"] == 0 for entry in self.results.values())


def raw_lifsi() -> dict[int, tuple[float, float]]:
    with lifsi_smoke.RAW_PATH.open(encoding="utf-8-sig", newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if r["Cation"] == "Li" and r["Anion"] == "FSI"]
    return {int(r["ID"]): (float(r[CONDUCTIVITY]), float(r[VISCOSITY])) for r in rows}


class Grid:
    def __init__(self, reference: dict, bins: int):
        self.values = {i: np.log10(np.array(v)) for i, v in reference.items()}
        everything = np.array(list(self.values.values()))
        self.lower, self.upper = everything.min(axis=0), everything.max(axis=0)
        self.bins = bins
        self.total = len({self.cell(i) for i in reference})

    def cell(self, identifier: int) -> tuple:
        position = (self.values[identifier] - self.lower) / (self.upper - self.lower) * self.bins
        return tuple(np.clip(np.floor(position).astype(int), 0, self.bins - 1).tolist())

    def series(self, accepted: list) -> list[float]:
        cells, values = set(), []
        for identifier in accepted:
            if identifier is not None:
                cells.add(self.cell(identifier))
            values.append(len(cells) / self.total)
        return values


def load_events(directory: Path) -> list[dict]:
    with (directory / "history.jsonl").open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def last_states(events: list[dict]) -> list[dict]:
    states = {}
    for event in events:
        if event["event"] == "state":
            states[event["attempt_id"]] = event
    return [states[key] for key in sorted(states)]


def decision_trace(events: list[dict]) -> list:
    trace = []
    for event in events:
        if event["event"] == "decision":
            fits = event.get("diagnostics", {}).get("fits", [])
            trace.append(
                [
                    event["attempt_id"],
                    event["candidate_index"],
                    event.get("acquisition_score"),
                    [{k: v for k, v in fit.items() if k != "seconds"} for fit in fits],
                ]
            )
    trace.append([[s["candidate_id"], s["state"], s.get("observation")] for s in last_states(events)])
    return json.loads(json.dumps(trace))


def expected_fault(seed: int, number: int, rates: dict) -> tuple:
    generator = np.random.default_rng(np.random.SeedSequence([seed, number, 0xFA17]))
    draw = generator.random()
    variant = INVALID_VARIANTS[generator.integers(len(INVALID_VARIANTS))]
    outcome = OUTCOME_NAMES[generator.integers(len(OUTCOME_NAMES))]
    if draw < rates["response_failure"]:
        return "response_failure", None, None
    if draw < rates["response_failure"] + rates["invalid_observation"]:
        return "invalid_observation", variant, outcome
    return "normal", None, None


def read_table(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def close(first: float, second: float) -> bool:
    return math.isclose(float(first), float(second), rel_tol=0, abs_tol=1e-9)


def check_campaign(checks, directory, protocol, scenario, method, seed, reference, grids, row, trajectories):
    name = f"{scenario}/{method}/seed {seed}"
    events = load_events(directory)
    started = next(e for e in events if e["event"] == "campaign_started")
    finished = [e for e in events if e["event"] == "campaign_finished"]
    attempts = last_states(events)
    budget, limit = protocol["attempt_budget"], protocol["max_attempts_per_candidate"]
    rates = protocol["scenarios"][scenario]

    checks.add("one finish record with a known status", len(finished) == 1 and finished[0]["status"] in KNOWN_STATUSES, name)
    status = finished[-1]["status"]
    kinds = [e["event"] for e in events]
    if status.startswith("failed"):
        checks.add("early termination is recorded with its cause", "campaign_failed" in kinds, name)
    if status.startswith("stopped"):
        checks.add("early termination is recorded with its cause", "campaign_stopped" in kinds, name)
    if status == "completed_budget":
        checks.add("completed budget means 40 attempts", len(attempts) == budget, name)
    checks.add("attempt budget respected", len(attempts) <= budget, name)

    used, accepted, previous = defaultdict(int), set(), None
    sequence = []
    for number, attempt in enumerate(attempts, start=1):
        candidate = attempt["candidate_id"]
        checks.add("no reselection of an accepted candidate", candidate not in accepted, f"{name} attempt {number}")
        checks.add("no selection of an exhausted candidate", used[candidate] < limit, f"{name} attempt {number}")
        if previous is not None:
            checks.add("unsuccessful candidate retried at once", candidate == previous, f"{name} attempt {number}")
        used[candidate] += 1
        success = attempt["state"] == "ACCEPTED"
        if success:
            accepted.add(candidate)
        previous = candidate if not success and used[candidate] < limit and number < budget else None
        sequence.append(candidate if success else None)

    design = np.random.RandomState(seed).choice(
        len(reference), protocol["initial_selections"], replace=False
    ).tolist()
    initial = [e["candidate_index"] for e in events if e["event"] == "decision" and e["phase"] == "initial"]
    checks.add("initial candidates follow the shared seeded list", initial == design[: len(initial)], name)
    if status.startswith("completed"):
        checks.add("initial candidates follow the shared seeded list", initial == design, name)

    if any(rates.values()):
        log = json.loads((directory / "fault_log.json").read_text(encoding="utf-8"))
        checks.add("one scheduled fault per attempt", [f["attempt_number"] for f in log] == list(range(1, len(attempts) + 1)), name)
        for entry, attempt in zip(log, attempts):
            expected = expected_fault(seed, entry["attempt_number"], rates)
            actual = entry["kind"], entry["variant"], entry["outcome"]
            checks.add("fault schedule matches the seeded rule", actual == expected, f"{name} {entry['attempt_number']}")
            outcome = {"normal": "ACCEPTED", "response_failure": "FAILED", "invalid_observation": "REJECTED"}[expected[0]]
            checks.add("injected fault leads to the defined state", attempt["state"] == outcome, f"{name} {entry['attempt_number']}")
    else:
        checks.add("no failures without fault injection", all(a["state"] == "ACCEPTED" for a in attempts), name)

    for event in events:
        if event["event"] == "state" and event["state"] == "ACCEPTED":
            transformed = np.log10(np.array(reference[event["candidate_id"]]))
            checks.add("accepted observation equals the raw MD value", np.allclose(event["log10_outcomes"], transformed, atol=1e-12, rtol=0), name)

    checks.add("analysis counts agree", int(row["attempts"]) == len(attempts) and int(row["accepted"]) == len(accepted), name)
    checks.add("analysis counts agree", int(row["response_failures"]) == sum(a["state"] == "FAILED" for a in attempts), name)
    checks.add("analysis counts agree", int(row["invalid_observations"]) == sum(a["state"] == "REJECTED" for a in attempts), name)
    checks.add("analysis counts agree", int(row["retries"]) == len(attempts) - len(used), name)
    checkpoint = protocol["accepted_checkpoint"]
    for bins, grid in grids.items():
        series = grid.series(sequence)
        padded = series + [series[-1] if series else 0.0] * (budget - len(series))
        recorded = [float(r["reachability"]) for r in trajectories[(scenario, method, str(seed), str(bins))]]
        checks.add("independent trajectory", len(recorded) == budget and np.allclose(recorded, padded, atol=1e-12, rtol=0), f"{name} {bins}")
        checks.add("independent final reachability", close(row[f"final_{bins}"], padded[-1]), f"{name} {bins}")
        checks.add("independent AURC", close(row[f"aurc_{bins}"], sum(padded) / budget), f"{name} {bins}")
        ordered = [identifier for identifier in sequence if identifier is not None]
        value = row[f"accepted{checkpoint}_{bins}"]
        if len(ordered) >= checkpoint:
            checks.add("independent accepted checkpoint", close(value, grid.series(ordered)[checkpoint - 1]), f"{name} {bins}")
        else:
            checks.add("independent accepted checkpoint", value == "missing", f"{name} {bins}")
    return events, started["environment"]


def linear_quantile(ordered: list[float], level: float) -> float:
    position = level * (len(ordered) - 1)
    low = int(math.floor(position))
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (position - low) * (ordered[high] - ordered[low])


def check_paired(checks, protocol, rows, paired):
    table = {(r["scenario"], r["method"], int(r["seed"])): r for r in rows}
    settings = protocol["bootstrap"]
    for entry in paired:
        name, fixed, metric = entry["comparison"], entry["fixed"], entry["metric"]
        if name.startswith("beacon_minus_"):
            first, second = (fixed, "beacon"), (fixed, name.removeprefix("beacon_minus_"))
        else:
            first, second = ("fault_free", fixed), ("fault_injected", fixed)
        differences = []
        for seed in sorted({key[2] for key in table}):
            values = [table[(*side, seed)].get(metric, "") for side in (first, second)]
            if all(v not in ("", "missing") for v in values):
                differences.append(float(values[0]) - float(values[1]))
        label = f"{name} {fixed} {metric}"
        checks.add("independent paired count", int(entry["n"]) == len(differences), label)
        if not differences:
            continue
        checks.add("independent paired mean", close(entry["mean"], sum(differences) / len(differences)), label)
        if len(differences) > 1:
            generator = np.random.default_rng(settings["seed"])
            draws = generator.integers(len(differences), size=(settings["resamples"], len(differences)))
            means = sorted(sum(differences[i] for i in draw) / len(differences) for draw in draws.tolist())
            tail = (1 - settings["confidence"]) / 2
            checks.add("independent bootstrap interval", close(entry["ci_low"], linear_quantile(means, tail)), label)
            checks.add("independent bootstrap interval", close(entry["ci_high"], linear_quantile(means, 1 - tail)), label)


def rerun_through_command_line(checks, protocol, campaigns, output, seed):
    for scenario, rates in protocol["scenarios"].items():
        for method in protocol["methods"]:
            target = output / "rerun" / scenario / method
            arguments = ["run", "--method", method, "--seed", str(seed), "--output", str(target)]
            arguments += ["--initial", str(protocol["initial_selections"]), "--budget", str(protocol["attempt_budget"])]
            arguments += ["--max-attempts", str(protocol["max_attempts_per_candidate"])]
            arguments += ["--response-failure-rate", str(rates["response_failure"])]
            arguments += ["--invalid-observation-rate", str(rates["invalid_observation"])]
            code = cli.main(arguments)
            original = load_events(campaigns / scenario / method / f"seed-{seed:03d}")
            same = decision_trace(load_events(target)) == decision_trace(original)
            checks.add("single-campaign rerun gives identical decisions", same, f"{scenario}/{method} exit {code}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--campaigns", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--seeds", required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    protocol = load_protocol(arguments.protocol)
    seeds = parse_seeds(arguments.seeds)
    arguments.output.mkdir(parents=True, exist_ok=False)
    checks = Checks()
    reference = raw_lifsi()
    checks.add("reference pool size", len(reference) == protocol["frozen"]["pool_size"], str(len(reference)))
    grids = {bins: Grid(reference, bins) for bins in [protocol["primary_bins"], *protocol["sensitivity_bins"]]}
    rows = read_table(arguments.analysis / "campaigns.csv")
    expected = len(seeds) * len(protocol["methods"]) * len(protocol["scenarios"])
    checks.add("number of campaigns", len(rows) == expected, f"{len(rows)} != {expected}")
    trajectories = defaultdict(list)
    for entry in read_table(arguments.analysis / "trajectories.csv"):
        trajectories[(entry["scenario"], entry["method"], entry["seed"], entry["bins"])].append(entry)

    environments, initial_lists, fault_lists = [], defaultdict(list), defaultdict(list)
    for row in rows:
        scenario, method, seed = row["scenario"], row["method"], int(row["seed"])
        label = f"{scenario}/{method}/seed {seed}"
        evaluable = row["evaluable"] == "True"
        checks.add("campaign history is evaluable", evaluable, f"{label}: {row['issue']}")
        if not evaluable:
            continue
        directory = arguments.campaigns / scenario / method / f"seed-{seed:03d}"
        events, environment = check_campaign(
            checks, directory, protocol, scenario, method, seed, reference, grids, row, trajectories
        )
        environments.append((label, environment))
        initial_lists[seed].append([e["candidate_index"] for e in events if e["event"] == "decision" and e["phase"] == "initial"])
        if any(protocol["scenarios"][scenario].values()):
            log = json.loads((directory / "fault_log.json").read_text(encoding="utf-8"))
            fault_lists[seed].append([(f["kind"], f["variant"], f["outcome"]) for f in log])

    for field in IDENTICAL_FIELDS:
        values = {json.dumps(environment.get(field), sort_keys=True) for _, environment in environments}
        checks.add("identical code, inputs and software across campaigns", len(values) == 1, f"{field}: {sorted(values)[:3]}")
    if set(seeds) & set(protocol["benchmark_seeds"]):
        for label, environment in environments:
            checks.add("benchmark ran from a clean tree", environment.get("uncommitted_changes") is False, label)
    raw_hash = lifsi_smoke.file_sha256(lifsi_smoke.RAW_PATH)
    checks.add("raw data unchanged", all(e.get("raw_sha256") == raw_hash for _, e in environments), raw_hash)
    checks.add("official BEACON clone unchanged", working_tree_state()["official_changes"] == "", "")
    for seed in seeds:
        for group, name in ((initial_lists[seed], "common initial candidates"), (fault_lists[seed], "common fault schedule")):
            if group:
                longest = max(group, key=len)
                checks.add(name, all(entry == longest[: len(entry)] for entry in group), f"seed {seed}")

    check_paired(checks, protocol, rows, read_table(arguments.analysis / "paired.csv"))
    repeated = arguments.output / "analysis_repeated"
    analyze(arguments.protocol, seeds, arguments.campaigns, repeated)
    for path in sorted(repeated.iterdir()):
        checks.add("repeated analysis is identical", filecmp.cmp(path, arguments.analysis / path.name, shallow=False), path.name)
    representative = protocol["representative_seed"] if protocol["representative_seed"] in seeds else seeds[0]
    rerun_through_command_line(checks, protocol, arguments.campaigns, arguments.output, representative)

    report = {"passed": checks.passed, "seeds": seeds, "rerun_seed": representative, "checks": checks.results}
    (arguments.output / "verification.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    for name, entry in checks.results.items():
        print(f"{'PASS' if entry['failed'] == 0 else 'FAIL'} {name}: {entry['checked']} checked, {entry['failed']} failed")
        for failure in entry["failures"]:
            print(f"     {failure}")
    print("VERIFICATION " + ("PASSED" if checks.passed else "FAILED"))
    return 0 if checks.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
