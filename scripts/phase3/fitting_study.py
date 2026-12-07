"""Compare GP fitting settings on the Phase 2 observation histories, as fixed in docs/fitting_study.md."""

import json
import math
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "phase1")]

import electrolyte_gp  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from botorch.optim.fit import fit_gpytorch_mll_scipy  # noqa: E402
from botorch.optim.utils import sample_all_priors  # noqa: E402
from gpytorch.mlls import ExactMarginalLogLikelihood  # noqa: E402

from virtual_sdl.history import json_safe, read_history  # noqa: E402
from virtual_sdl.orchestrator import decision_seed  # noqa: E402
from virtual_sdl.planners import PlanningContext, make_planner  # noqa: E402
from virtual_sdl.pool import load_lifsi_pool  # noqa: E402

REFERENCE_OPTIONS = {"ftol": 1e-15, "gtol": 1e-10, "maxiter": 15000}
OBJECTIVE_TOLERANCE = 1e-6
PRIOR_STARTS = 10
FALLBACK_FIT = electrolyte_gp.FitPolicy("reference_tolerances_lbfgsb", tuple(REFERENCE_OPTIONS.items()))
POLICIES = (electrolyte_gp.BOTORCH_DEFAULT_FIT, electrolyte_gp.STRICT_FIT, FALLBACK_FIT)
OUTPUT = ROOT / "results" / "phase3" / "fitting_study"


def phase2_datasets(pool_size: int) -> list[dict]:
    datasets = []
    for method in ("maxvar", "beacon"):
        events = read_history(ROOT / "results" / "phase2" / f"campaign-{method}-s100")
        accepted = [e for e in events if e["event"] == "state" and e["state"] == "ACCEPTED"]
        for decision in (e for e in events if e["event"] == "decision" and e["phase"] == "planner"):
            previous = [e for e in accepted if e["attempt_id"] < decision["attempt_id"]]
            datasets.append(
                {
                    "name": f"{method}-{decision['attempt_id']}",
                    "methods": [method],
                    "indices": [e["candidate_index"] for e in previous],
                    "outcomes": [e["log10_outcomes"] for e in previous],
                    "seed": decision["decision_seed"],
                    "history": decision,
                }
            )
        if method == "maxvar":
            for count in range(2, 10):
                datasets.append(
                    {
                        "name": f"initial-n{count}",
                        "methods": ["maxvar", "beacon"],
                        "indices": [e["candidate_index"] for e in accepted[:count]],
                        "outcomes": [e["log10_outcomes"] for e in accepted[:count]],
                        "seed": decision_seed(100, count + 1),
                        "history": None,
                    }
                )
    return datasets


def objective_of(gp) -> float:
    mll = ExactMarginalLogLikelihood(gp.likelihood, gp)
    with torch.no_grad():
        return float(electrolyte_gp.map_objective(mll))


def reference_run(train_x, train_y, start_state=None, prior_seed=None) -> dict:
    """One L-BFGS-B run with the reference tolerances and no retry."""
    gp = electrolyte_gp.build_isotropic_gp(train_x, train_y)
    if start_state is not None:
        gp.load_state_dict(start_state)
    if prior_seed is not None:
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(prior_seed)
            sample_all_priors(gp)
    mll = ExactMarginalLogLikelihood(gp.likelihood, gp)
    mll.train()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = fit_gpytorch_mll_scipy(mll, options=dict(REFERENCE_OPTIONS))
        except Exception as error:
            return {"objective": -math.inf, "error": f"{type(error).__name__}: {error}"}
    return {
        "objective": objective_of(gp),
        "status": result.status.name,
        "message": result.message,
        "warnings": [f"{w.category.__name__}: {w.message}" for w in caught],
    }


def evaluate_policy(policy, dataset, method, pool) -> dict:
    eligible = np.ones(len(pool), dtype=bool)
    eligible[dataset["indices"]] = False
    context = PlanningContext(
        pool.inputs, tuple(dataset["indices"]), np.array(dataset["outcomes"]), eligible, dataset["seed"]
    )
    planner = make_planner(method, policy)
    started = time.perf_counter()
    try:
        proposal = planner.propose(context)
    except Exception as error:
        return {"failed": f"{type(error).__name__}: {error}", "diagnostics": getattr(error, "diagnostics", {})}
    seconds = time.perf_counter() - started
    model = planner.last_model if method == "maxvar" else planner.algorithm.last_model
    with torch.no_grad():
        posterior = model.posterior(pool.inputs)
    return {
        "index": proposal.index,
        "tied": proposal.diagnostics["tied_candidates"],
        "seconds": seconds,
        "fits": proposal.diagnostics["fits"],
        "warnings": proposal.diagnostics["warnings"],
        "states": [gp.state_dict() for gp in model.models],
        "mean": posterior.mean.numpy(),
        "variance": posterior.variance.numpy(),
    }


def history_difference(result: dict, history: dict) -> float:
    keys = ("lengthscale", "outputscale", "noise_variance_standardized", "constant_mean_standardized")
    differences = []
    for fit, recorded in zip(result["fits"], history["diagnostics"]["fits"]):
        for key in keys:
            differences.append(float(np.max(np.abs(np.array(fit[key]) - np.array(recorded[key])))))
    return max(differences)


def study_dataset(dataset: dict, pool) -> list[dict]:
    train_x = pool.inputs[dataset["indices"]]
    outcomes = torch.tensor(dataset["outcomes"], dtype=torch.float64)
    rows = []
    for method in dataset["methods"]:
        results = {policy.name: evaluate_policy(policy, dataset, method, pool) for policy in POLICIES}
        default = results[POLICIES[0].name]
        row = {"dataset": dataset["name"], "method": method, "observations": len(dataset["indices"])}
        if dataset["history"] is not None and "failed" not in default:
            row["default_vs_history_hyperparameters"] = history_difference(default, dataset["history"])
            row["default_vs_history_same_candidate"] = default["index"] == dataset["history"]["candidate_index"]
        for name, result in results.items():
            row[name] = {k: v for k, v in result.items() if k not in ("states", "mean", "variance")}
        row["comparison"] = {
            policy.name: {
                "same_candidate": default["index"] == results[policy.name]["index"],
                "posterior_mean_difference": np.abs(default["mean"] - results[policy.name]["mean"]).max(axis=0).tolist(),
                "posterior_variance_difference": np.abs(default["variance"] - results[policy.name]["variance"])
                .max(axis=0)
                .tolist(),
            }
            for policy in POLICIES[1:]
            if "failed" not in default and "failed" not in results[policy.name]
        }
        if method == dataset["methods"][0]:
            row["outputs"] = [reference_checks(train_x, outcomes[:, o : o + 1], results, o) for o in (0, 1)]
        rows.append(row)
    return rows


def reference_checks(train_x, train_y, results: dict, output: int) -> dict:
    runs = {"from_default_values": reference_run(train_x, train_y)}
    objectives = {}
    for name, result in results.items():
        if "failed" in result:
            continue
        objectives[name] = result["fits"][output]["objective_after"]
        runs[f"continued_{name}"] = reference_run(train_x, train_y, start_state=result["states"][output])
    for start in range(PRIOR_STARTS):
        runs[f"prior_start_{start}"] = reference_run(train_x, train_y, prior_seed=1000 + start)
    best = max([run["objective"] for run in runs.values()] + list(objectives.values()))
    checks = {"best_objective": best, "runs": runs}
    for name, objective in objectives.items():
        gain = runs[f"continued_{name}"]["objective"] - objective
        premature = gain > OBJECTIVE_TOLERANCE
        checks[name] = {
            "objective": objective,
            "continuation_gain": gain,
            "premature": premature,
            "gap_to_best": best - objective,
            "other_mode": not premature and best - objective > OBJECTIVE_TOLERANCE,
            "message": results[name]["fits"][output]["optimizer_results"][-1]["message"],
        }
    return checks


def summarize(rows: list[dict]) -> None:
    fits = [(row, o, row["outputs"][o]) for row in rows if "outputs" in row for o in (0, 1)]
    print(f"datasets {len({r['dataset'] for r in rows})}, planner rows {len(rows)}, model fits {len(fits)}")
    replayed = [r for r in rows if "default_vs_history_hyperparameters" in r]
    print(
        f"default policy vs Phase 2 history: {len(replayed)} decisions, largest hyperparameter difference "
        f"{max(r['default_vs_history_hyperparameters'] for r in replayed):.3e}, same candidate "
        f"{sum(r['default_vs_history_same_candidate'] for r in replayed)}"
    )
    for policy in POLICIES:
        name = policy.name
        failed = [r["dataset"] for r in rows if "failed" in r[name]]
        records = [(r, o, r[name]["fits"][o]) for r, o, _ in fits if "failed" not in r[name]]
        statuses = [record["optimizer_results"][-1]["status"] for _, _, record in records]
        checks = [(r["dataset"], o, c[name]) for r, o, c in fits if name in c]
        premature = [(d, o, c["continuation_gain"]) for d, o, c in checks if c["premature"]]
        modes = [(d, o, c["gap_to_best"]) for d, o, c in checks if c["other_mode"]]
        print(f"\n== {name}")
        print("failed decisions", failed or "none")
        print("final statuses", {s: statuses.count(s) for s in set(statuses)})
        messages = [record["optimizer_results"][-1]["message"] for _, _, record in records]
        print("final messages", {m: messages.count(m) for m in set(messages)})
        iterations = [record["optimizer_results"][-1]["iterations"] for _, _, record in records]
        print(f"iterations median {np.median(iterations):.0f}, max {max(iterations)}")
        print("retried fits", sum(len(record["optimizer_results"]) > 1 for _, _, record in records))
        print("fit warnings", sum(len(record["warnings"]) for _, _, record in records))
        raw = [max(record["largest_gradient"].values()) for _, _, record in records]
        projected = [record["largest_projected_gradient"] for _, _, record in records]
        print(f"largest raw gradient median {np.median(raw):.2e}, max {max(raw):.2e}")
        print(f"largest projected gradient median {np.median(projected):.2e}, max {max(projected):.2e}")
        seconds = [record["seconds"] for _, _, record in records]
        print(f"fit seconds total {sum(seconds):.2f}, median {np.median(seconds):.3f}, max {max(seconds):.3f}")
        noise = [record["noise_variance_standardized"] for _, _, record in records]
        scale = [record["lengthscale"][0] for _, _, record in records]
        print(f"noise {min(noise):.4g} .. {max(noise):.4g}; length scale {min(scale):.4g} .. {max(scale):.4g}")
        print(f"premature stops {len(premature)}:")
        for item in premature:
            message = next(c["message"] for d, o, c in checks if (d, o) == item[:2])
            print(f"   {item[0]} output {item[1]} gain {item[2]:.3e} ({message})")
        print(f"other modes {len(modes)}:")
        for item in modes:
            print(f"   {item[0]} output {item[1]} gap {item[2]:.3e}")
    reference_problems = [
        (r["dataset"], o, name, run.get("status"), run.get("error"))
        for r, o, c in fits
        for name, run in c["runs"].items()
        if run.get("status") != "SUCCESS"
    ]
    total_runs = sum(len(c["runs"]) for _, _, c in fits)
    print(f"\nreference runs {total_runs}, without SUCCESS status {len(reference_problems)}")
    own = {}
    for _, _, name, status, _ in reference_problems:
        own[name.split("_start_")[0], status] = own.get((name.split("_start_")[0], status), 0) + 1
    print("   by start and status", own)
    for policy in POLICIES[1:]:
        compared = [(r, r["comparison"][policy.name]) for r in rows if policy.name in r["comparison"]]
        same = sum(comparison["same_candidate"] for _, comparison in compared)
        print(f"\n== selections default vs {policy.name}: same {same} of {len(compared)}")
        for row, comparison in compared:
            mean = max(comparison["posterior_mean_difference"])
            variance = max(comparison["posterior_variance_difference"])
            if not comparison["same_candidate"] or mean > 1e-2:
                print(
                    f"   {row['dataset']} ({row['method']}): same candidate {comparison['same_candidate']}, "
                    f"max posterior mean difference {mean:.3e}, variance difference {variance:.3e}"
                )
        means = [max(c["posterior_mean_difference"]) for _, c in compared]
        print(f"posterior mean difference median {np.median(means):.2e}, max {max(means):.2e} (log10 units)")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pool = load_lifsi_pool()
    rows = []
    for dataset in phase2_datasets(len(pool)):
        rows.extend(study_dataset(dataset, pool))
    (OUTPUT / "rows.json").write_text(json.dumps(json_safe(rows), indent=1), encoding="utf-8")
    summarize(rows)


if __name__ == "__main__":
    main()
