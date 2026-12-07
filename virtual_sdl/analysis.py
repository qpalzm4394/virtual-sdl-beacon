"""Post hoc analysis of benchmark campaigns against the frozen protocol."""

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from virtual_sdl import stats
from virtual_sdl.benchmark import campaign_directory, load_protocol
from virtual_sdl.evaluation import ReachabilityEvaluator, evaluate_campaign, load_lifsi_evaluator
from virtual_sdl.history import HISTORY_NAME
from virtual_sdl.orchestrator import FAILED_SOFTWARE
from virtual_sdl.pool import load_lifsi_pool

TERMINAL_STATES = ("ACCEPTED", "REJECTED", "FAILED")
PHASES = ("initial", "planner")
NOT_APPLICABLE = "not applicable"
MISSING = "missing"
RATIO_COLUMNS = (
    "retry_success_rate",
    "accepted_per_attempted",
    "tie_frequency",
    "initial_unobserved_solvent_frequency",
    "planner_unobserved_solvent_frequency",
)
OPERATIONAL_COUNTS = (
    "attempts",
    "accepted",
    "response_failures",
    "invalid_observations",
    "retries",
    "successful_retries",
    "exhausted_candidates",
    "computational_failures",
    "software_failures",
    "budget_violations",
    "accepted_candidate_reselections",
    "exhausted_candidate_selections",
    "unknown_candidate_selections",
    "immediate_retry_violations",
)


def read_events(directory: Path) -> tuple[list[dict], str | None]:
    """Events up to the first unreadable line, and the problem if there is one."""
    path = Path(directory) / HISTORY_NAME
    if not path.exists():
        return [], "no history file"
    events = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), start=1):
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            return events, f"unreadable history line {number}"
    return events, None


def final_attempt_states(events: list[dict]) -> list[dict]:
    last = {e["attempt_id"]: e for e in events if e["event"] == "state"}
    return [last[key] for key in sorted(last)]


def configuration_problem(events: list[dict], protocol: dict, scenario: str, method: str, seed: int) -> str | None:
    started = [e for e in events if e["event"] == "campaign_started"]
    if len(started) != 1:
        return f"{len(started)} campaign_started records"
    expected = {
        "method": method,
        "seed": seed,
        "initial_selections": protocol["initial_selections"],
        "attempt_budget": protocol["attempt_budget"],
        "max_attempts_per_candidate": protocol["max_attempts_per_candidate"],
    }
    if started[0]["configuration"] != expected:
        return "configuration differs from the protocol"
    rates = protocol["scenarios"][scenario]
    injection = started[0]["environment"].get("fault_injection")
    if injection != (rates if any(rates.values()) else "disabled"):
        return "fault rates differ from the protocol"
    return None


def history_problem(events: list[dict], read_problem: str | None) -> str | None:
    if read_problem:
        return read_problem
    finished = [e for e in events if e["event"] == "campaign_finished"]
    if len(finished) != 1:
        return f"{len(finished)} campaign_finished records"
    attempts = final_attempt_states(events)
    if [a["attempt_id"] for a in attempts] != [f"A{n:03d}" for n in range(1, len(attempts) + 1)]:
        return "attempt numbers are not consecutive"
    if finished[0]["attempts"] != len(attempts):
        return "attempt count differs from the finish record"
    if finished[0]["accepted"] != sum(a["state"] == "ACCEPTED" for a in attempts):
        return "accepted count differs from the finish record"
    if finished[0]["status"] != FAILED_SOFTWARE and any(a["state"] not in TERMINAL_STATES for a in attempts):
        return "an attempt has no terminal state"
    return None


def replay_policy(attempts: list[dict], recipes, budget: int, max_attempts: int) -> dict:
    """Check the operating rules from the recorded attempts alone."""
    used: Counter = Counter()
    accepted: set = set()
    result = Counter(
        budget_violations=max(len(attempts) - budget, 0),
        accepted_candidate_reselections=0,
        exhausted_candidate_selections=0,
        unknown_candidate_selections=0,
        immediate_retry_violations=0,
    )
    retries = successful = 0
    expected_retry = None
    for number, attempt in enumerate(attempts, start=1):
        candidate, index = attempt["candidate_id"], attempt["candidate_index"]
        if not (0 <= index < len(recipes)) or recipes[index].candidate_id != candidate:
            result["unknown_candidate_selections"] += 1
        if candidate in accepted:
            result["accepted_candidate_reselections"] += 1
        elif used[candidate] >= max_attempts:
            result["exhausted_candidate_selections"] += 1
        if expected_retry is not None and candidate != expected_retry:
            result["immediate_retry_violations"] += 1
        if used[candidate]:
            retries += 1
            successful += attempt["state"] == "ACCEPTED"
        used[candidate] += 1
        if attempt["state"] == "ACCEPTED":
            accepted.add(candidate)
        unsuccessful = attempt["state"] in ("REJECTED", "FAILED")
        expected_retry = candidate if unsuccessful and used[candidate] < max_attempts and number < budget else None
    exhausted = sum(count >= max_attempts and candidate not in accepted for candidate, count in used.items())
    return dict(result) | {"retries": retries, "successful_retries": successful, "exhausted_candidates": exhausted}


def solvent_statistics(attempts: list[dict], recipes) -> dict:
    observed: set = set()
    tried: set = set()
    first_attempts = Counter()
    unobserved = Counter()
    new_accepted = Counter()
    phase_counts = {phase: Counter() for phase in PHASES}
    for attempt in attempts:
        solvent = recipes[attempt["candidate_index"]].solvent
        phase = attempt["phase"]
        phase_counts[phase][attempt["state"]] += 1
        if attempt["candidate_id"] not in tried:
            tried.add(attempt["candidate_id"])
            first_attempts[phase] += 1
            unobserved[phase] += solvent not in observed
        if attempt["state"] == "ACCEPTED" and solvent not in observed:
            observed.add(solvent)
            new_accepted[phase] += 1
    result = {"distinct_solvents": len(observed)}
    for phase in PHASES:
        result |= {
            f"{phase}_attempts": sum(phase_counts[phase].values()),
            f"{phase}_accepted": phase_counts[phase]["ACCEPTED"],
            f"{phase}_response_failures": phase_counts[phase]["FAILED"],
            f"{phase}_invalid_observations": phase_counts[phase]["REJECTED"],
            f"{phase}_new_solvents": new_accepted[phase],
            f"{phase}_first_attempts": first_attempts[phase],
            f"{phase}_unobserved_solvent_selections": unobserved[phase],
            f"{phase}_unobserved_solvent_frequency": (
                unobserved[phase] / first_attempts[phase] if first_attempts[phase] else None
            ),
        }
    return result


def warning_category(message: str) -> str:
    return message.split(":", 1)[0]


def planner_diagnostics(events: list[dict]) -> tuple[dict, list[dict]]:
    """Campaign totals and one row per GP fit, including the fits of a failed decision."""
    decisions = [e for e in events if e["event"] == "decision" and e["phase"] == "planner"]
    failures = [e for e in events if e["event"] == "campaign_failed" and e["stage"] == "planner"]
    sources = [(d["attempt_id"], d["accepted_observations"], d["diagnostics"]) for d in decisions]
    sources += [(None, None, f["diagnostics"]) for f in failures]
    fits, messages, ties = [], [], []
    for attempt_id, observations, diagnostics in sources:
        messages += diagnostics.get("warnings", []) + diagnostics.get("fit_warnings_of_failed_fit", [])
        if "tied_candidates" in diagnostics:
            ties.append(diagnostics["tied_candidates"])
        for output, fit in enumerate(diagnostics.get("fits", [])):
            messages += fit["warnings"]
            fits.append(
                {
                    "attempt_id": attempt_id,
                    "accepted_observations": observations,
                    "output": output,
                    "fit_seconds": fit["seconds"],
                    "restart_count": fit["restart_count"],
                    "restart_gain": fit["objective_after"] - fit["objective_initial_fit"],
                    "largest_single_restart_gain": max((r["gain"] for r in fit["restarts"]), default=0.0),
                    "restart_statuses": " ".join(r["status"] for r in fit["restarts"]),
                    "optimization_warnings": fit["optimization_warnings"],
                    "warnings": len(fit["warnings"]),
                    "healthy": fit["healthy"],
                }
            )
    finished = [e for e in events if e["event"] == "campaign_finished"]
    totals = {
        "campaign_seconds": finished[-1]["seconds"] if finished else None,
        "planner_seconds": sum(d["planner_seconds"] for d in decisions),
        "planner_decisions": len(decisions),
        "fit_seconds": sum(f["fit_seconds"] for f in fits),
        "fits": len(fits),
        "restarts": sum(f["restart_count"] for f in fits),
        "most_restarts_in_one_fit": max((f["restart_count"] for f in fits), default=0),
        "total_restart_gain": sum(f["restart_gain"] for f in fits),
        "largest_restart_gain": max((f["restart_gain"] for f in fits), default=0.0),
        "unhealthy_fits": sum(not f["healthy"] for f in fits),
        "optimization_warnings": sum(f["optimization_warnings"] for f in fits),
        "warnings": len(messages),
        "warning_categories": json.dumps(dict(sorted(Counter(map(warning_category, messages)).items()))),
        "tie_measured_decisions": len(ties),
        "tied_decisions": sum(t > 1 for t in ties),
        "tie_frequency": sum(t > 1 for t in ties) / len(ties) if ties else None,
        "mean_tied_candidates": sum(ties) / len(ties) if ties else None,
        "most_tied_candidates": max(ties, default=None),
    }
    return totals, fits


def analyze_campaign(
    directory: Path, protocol: dict, scenario: str, method: str, seed: int, evaluator: ReachabilityEvaluator, recipes
) -> dict:
    """Metrics of one campaign, or its known part and bounds when the history cannot be trusted."""
    budget = protocol["attempt_budget"]
    grids = [protocol["primary_bins"], *protocol["sensitivity_bins"]]
    checkpoint = protocol["accepted_checkpoint"]
    events, read_problem = read_events(directory)
    mismatch = configuration_problem(events, protocol, scenario, method, seed) if events else None
    problem = mismatch or history_problem(events, read_problem)
    row = {"scenario": scenario, "method": method, "seed": seed, "evaluable": problem is None, "issue": problem or ""}
    attempts = [] if mismatch else final_attempt_states(events)
    if problem:
        known = []
        for number, attempt in enumerate(attempts, start=1):
            if attempt["attempt_id"] != f"A{number:03d}" or attempt["state"] not in TERMINAL_STATES:
                break
            known.append(attempt["candidate_id"] if attempt["state"] == "ACCEPTED" else None)
        known = known[:budget]
        row |= {"status": "not_evaluable", "known_attempts": len(known)}
        bounds = {}
        for bins in grids:
            series = evaluator.series(known, bins)
            bounds[bins] = (stats.pad_to_budget(series, budget), stats.pad_to_budget(series, budget, fill=1.0))
        return {"row": row, "bounds": bounds, "trajectories": {}, "by_accepted": {}, "attempts": [], "fits": []}

    basic = evaluate_campaign(directory, evaluator)
    environment = next(e for e in events if e["event"] == "campaign_started")["environment"]
    row |= {
        "status": basic["status"],
        "termination_reason": basic["termination_reason"],
        "known_attempts": basic["attempts"],
        "attempts": basic["attempts"],
        "accepted": basic["accepted"],
        "response_failures": basic["response_failures"],
        "invalid_observations": basic["invalid_observations"],
        "computational_failures": basic["computational_failures"],
        "software_failures": basic["software_failures"],
        "accepted_per_attempted": basic["accepted_per_attempt"],
    }
    row |= replay_policy(attempts, recipes, budget, protocol["max_attempts_per_candidate"])
    row["retry_success_rate"] = row["successful_retries"] / row["retries"] if row["retries"] else None
    trajectories, by_accepted, bounds = {}, {}, {}
    for bins in grids:
        values = basic["reachability"][f"{bins}x{bins}"]
        padded = stats.pad_to_budget(values["series"], budget)
        trajectories[bins] = padded
        by_accepted[bins] = values["series_by_accepted_count"]
        bounds[bins] = (padded, padded)
        initial = [a["candidate_id"] for a in attempts if a["phase"] == "initial" and a["state"] == "ACCEPTED"]
        row |= {
            f"final_{bins}": padded[-1],
            f"aurc_{bins}": stats.area_under_curve(padded),
            f"accepted{checkpoint}_{bins}": by_accepted[bins][checkpoint - 1]
            if len(by_accepted[bins]) >= checkpoint
            else None,
            f"initial_{bins}": evaluator.reachability(initial, bins),
        }
    row |= solvent_statistics(attempts, recipes)
    totals, fits = planner_diagnostics(events)
    row |= totals
    row |= {
        "project_commit": environment.get("project_commit"),
        "uncommitted_changes": environment.get("uncommitted_changes"),
        "source_sha256": environment.get("source_sha256"),
        "official_beacon_commit": environment.get("official_beacon_commit"),
        "raw_sha256": environment.get("raw_sha256"),
    }
    listed = [
        {
            "attempt": number,
            "candidate_id": a["candidate_id"],
            "solvent": recipes[a["candidate_index"]].solvent,
            "molality": recipes[a["candidate_index"]].molality,
            "phase": a["phase"],
            "candidate_attempt": a["candidate_attempt"],
            "state": a["state"],
            "reasons": "; ".join(a["reasons"]),
        }
        for number, a in enumerate(attempts, start=1)
    ]
    return {
        "row": row,
        "bounds": bounds,
        "trajectories": trajectories,
        "by_accepted": by_accepted,
        "attempts": listed,
        "fits": fits,
    }


def metric_names(protocol: dict) -> list[str]:
    grids = [protocol["primary_bins"], *protocol["sensitivity_bins"]]
    kinds = ["final", "aurc", f"accepted{protocol['accepted_checkpoint']}", "initial"]
    return [f"{kind}_{bins}" for bins in grids for kind in kinds]


def values_by_seed(rows: list[dict], scenario: str, method: str, metric: str) -> dict[int, float | None]:
    return {r["seed"]: r.get(metric) for r in rows if r["scenario"] == scenario and r["method"] == method}


def comparisons(protocol: dict) -> list[tuple[str, str, tuple[str, str], tuple[str, str]]]:
    """(comparison, held-fixed label, first (scenario, method), second (scenario, method))."""
    listed = []
    for scenario in protocol["scenarios"]:
        for other in ("random", "maxvar"):
            if {"beacon", other} <= set(protocol["methods"]):
                listed.append((f"beacon_minus_{other}", scenario, (scenario, "beacon"), (scenario, other)))
    if {"fault_free", "fault_injected"} <= set(protocol["scenarios"]):
        for method in protocol["methods"]:
            listed.append(
                ("fault_free_minus_fault_injected", method, ("fault_free", method), ("fault_injected", method))
            )
    return listed


def summarize(rows: list[dict], protocol: dict) -> list[dict]:
    summary = []
    for scenario in protocol["scenarios"]:
        for method in protocol["methods"]:
            for metric in metric_names(protocol):
                values = [v for v in values_by_seed(rows, scenario, method, metric).values() if v is not None]
                seeds = len(values_by_seed(rows, scenario, method, metric))
                entry = {"scenario": scenario, "method": method, "metric": metric, "seeds": seeds}
                summary.append(entry | stats.describe(values))
    return summary


def paired_tables(rows: list[dict], protocol: dict) -> tuple[list[dict], list[dict]]:
    summaries, per_seed = [], []
    for name, fixed, first, second in comparisons(protocol):
        for metric in metric_names(protocol):
            summary, differences = stats.paired_summary(
                values_by_seed(rows, *first, metric), values_by_seed(rows, *second, metric), protocol["bootstrap"]
            )
            label = {"comparison": name, "fixed": fixed, "metric": metric}
            summaries.append(label | summary)
            per_seed += [label | {"seed": seed, "difference": value} for seed, value in differences.items()]
    return summaries, per_seed


def bound_tables(results: dict, protocol: dict) -> list[dict]:
    """Group means when every campaign without a reliable history is at its worst or best case."""
    table = []
    for scenario in protocol["scenarios"]:
        for method in protocol["methods"]:
            group = [r for key, r in results.items() if key[:2] == (scenario, method)]
            for bins in [protocol["primary_bins"], *protocol["sensitivity_bins"]]:
                lower = [r["bounds"][bins][0] for r in group]
                upper = [r["bounds"][bins][1] for r in group]
                table.append(
                    {
                        "scenario": scenario,
                        "method": method,
                        "bins": bins,
                        "campaigns": len(group),
                        "not_evaluable": sum(not r["row"]["evaluable"] for r in group),
                        "final_lower": stats.describe([s[-1] for s in lower])["mean"],
                        "final_upper": stats.describe([s[-1] for s in upper])["mean"],
                        "aurc_lower": stats.describe([stats.area_under_curve(s) for s in lower])["mean"],
                        "aurc_upper": stats.describe([stats.area_under_curve(s) for s in upper])["mean"],
                    }
                )
    return table


def operational_table(rows: list[dict], protocol: dict) -> list[dict]:
    table = []
    for scenario in protocol["scenarios"]:
        for method in protocol["methods"]:
            group = [r for r in rows if r["scenario"] == scenario and r["method"] == method]
            known = [r for r in group if r["evaluable"]]
            totals = {name: sum(r[name] for r in known) for name in OPERATIONAL_COUNTS}
            table.append(
                {"scenario": scenario, "method": method, "campaigns": len(group), "not_evaluable": len(group) - len(known)}
                | totals
                | {
                    "retry_success_rate": totals["successful_retries"] / totals["retries"] if totals["retries"] else None,
                    "accepted_per_attempted": totals["accepted"] / totals["attempts"] if totals["attempts"] else None,
                    "statuses": json.dumps(dict(sorted(Counter(r["status"] for r in group).items()))),
                    "termination_reasons": json.dumps(
                        dict(sorted(Counter(str(r.get("termination_reason") or r["issue"]) for r in group).items()))
                    ),
                }
            )
    return table


def diagnostic_table(rows: list[dict], fits: list[dict], protocol: dict) -> list[dict]:
    table = []
    for scenario in protocol["scenarios"]:
        for method in protocol["methods"]:
            group = [r for r in rows if r["scenario"] == scenario and r["method"] == method and r["evaluable"]]
            mine = [f for f in fits if f["scenario"] == scenario and f["method"] == method]
            entry = {"scenario": scenario, "method": method, "campaigns": len(group)}
            for name in ("campaign_seconds", "planner_seconds", "fit_seconds"):
                values = [r[name] for r in group if r[name] is not None]
                entry |= {f"mean_{name}": stats.describe(values)["mean"], f"total_{name}": sum(values)}
            counts = Counter(f["restart_count"] for f in mine)
            for name in ("planner_decisions", "tie_measured_decisions", "tied_decisions", "warnings", "unhealthy_fits"):
                entry[name] = sum(r[name] for r in group)
            tied = [r["mean_tied_candidates"] * r["tie_measured_decisions"] for r in group if r["tie_measured_decisions"]]
            measured = entry["tie_measured_decisions"]
            entry |= {
                "tie_frequency": entry["tied_decisions"] / measured if measured else None,
                "mean_tied_candidates": sum(tied) / measured if measured else None,
                "most_tied_candidates": max((r["most_tied_candidates"] or 0 for r in group), default=0) or None,
                "fits": len(mine),
                "restart_count_distribution": json.dumps(dict(sorted(counts.items()))),
                "total_restart_gain": sum(f["restart_gain"] for f in mine),
                "largest_restart_gain": max((f["restart_gain"] for f in mine), default=None),
                "non_success_restarts": sum(s != "SUCCESS" for f in mine for s in f["restart_statuses"].split()),
                "optimization_warnings": sum(f["optimization_warnings"] for f in mine),
            }
            for name in ("distinct_solvents", *(f"{p}_{k}" for p in PHASES for k in ("new_solvents", "accepted"))):
                entry[f"mean_{name}"] = stats.describe([r[name] for r in group])["mean"]
            for phase in PHASES:
                chosen = sum(r[f"{phase}_unobserved_solvent_selections"] for r in group)
                total = sum(r[f"{phase}_first_attempts"] for r in group)
                entry[f"{phase}_unobserved_solvent_frequency"] = chosen / total if total else None
            table.append(entry)
    return table


def write_table(path: Path, rows: list[dict]) -> None:
    frame = pd.DataFrame(rows, dtype=object)
    for column in frame.columns:
        if column in RATIO_COLUMNS:
            label = NOT_APPLICABLE
        elif column.startswith("accepted") and column[len("accepted") : len("accepted") + 1].isdigit():
            label = MISSING
        else:
            continue
        unknown = ~frame["evaluable"].astype(bool) if "evaluable" in frame else pd.Series(False, index=frame.index)
        frame[column] = frame[column].astype(object).where(frame[column].notna() | unknown, label)
    frame.to_csv(path, index=False, lineterminator="\n")


def analyze(protocol_path: Path, seeds: list[int], campaigns: Path, output: Path, evaluator=None, recipes=None) -> dict:
    protocol = load_protocol(protocol_path)
    evaluator = evaluator or load_lifsi_evaluator()
    recipes = recipes or load_lifsi_pool().recipes
    results = {
        (scenario, method, seed): analyze_campaign(
            campaign_directory(campaigns, scenario, method, seed), protocol, scenario, method, seed, evaluator, recipes
        )
        for scenario in protocol["scenarios"]
        for method in protocol["methods"]
        for seed in seeds
    }
    rows = [r["row"] for r in results.values()]
    keys = [{"scenario": k[0], "method": k[1], "seed": k[2]} for k in results]
    trajectories = [
        key | {"bins": bins, "attempt": number, "reachability": value, "after_stop": number > r["row"]["attempts"]}
        for key, r in zip(keys, results.values())
        for bins, series in r["trajectories"].items()
        for number, value in enumerate(series, start=1)
    ]
    by_accepted = [
        key | {"bins": bins, "accepted_count": number, "reachability": value}
        for key, r in zip(keys, results.values())
        for bins, series in r["by_accepted"].items()
        for number, value in enumerate(series, start=1)
    ]
    attempts = [key | entry for key, r in zip(keys, results.values()) for entry in r["attempts"]]
    fits = [key | entry for key, r in zip(keys, results.values()) for entry in r["fits"]]
    paired, per_seed = paired_tables(rows, protocol)

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    tables = {
        "campaigns": rows,
        "trajectories": trajectories,
        "by_accepted_count": by_accepted,
        "attempts": attempts,
        "fits": fits,
        "summary": summarize(rows, protocol),
        "paired": paired,
        "paired_per_seed": per_seed,
        "bounds": bound_tables(results, protocol),
        "operational": operational_table(rows, protocol),
        "diagnostics": diagnostic_table(rows, fits, protocol),
    }
    for name, table in tables.items():
        write_table(output / f"{name}.csv", table)
    overview = {
        "protocol": protocol["name"],
        "seeds": seeds,
        "campaigns": len(rows),
        "statuses": dict(sorted(Counter(r["status"] for r in rows).items())),
        "not_evaluable": [{k: r[k] for k in ("scenario", "method", "seed", "issue")} for r in rows if not r["evaluable"]],
        "reachable_cells": {str(b): evaluator.reachable_cells(b) for b in [protocol["primary_bins"], *protocol["sensitivity_bins"]]},
    }
    (output / "overview.json").write_text(json.dumps(overview, indent=1), encoding="utf-8")
    print(json.dumps(overview, indent=1))
    return overview | {"tables": tables}
