"""Validation of the bounded restart fitting policy, as fixed in docs/fitting_study.md Sec. 7."""

import json
import math
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "phase1"), str(ROOT / "scripts" / "phase3"), str(ROOT / "tests" / "phase1")]

import electrolyte_gp  # noqa: E402
import gp_reference  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from botorch.optim.fit import fit_gpytorch_mll_scipy  # noqa: E402
from botorch.optim.utils import sample_all_priors  # noqa: E402
from fitting_study import objective_of, phase2_datasets  # noqa: E402
from gpytorch.mlls import ExactMarginalLogLikelihood  # noqa: E402
from scipy.optimize import minimize  # noqa: E402
from scipy.special import gammaln  # noqa: E402

from beacon.acquisition import draw_discrete_samples  # noqa: E402
from virtual_sdl.history import CampaignHistory, json_safe, read_history  # noqa: E402
from virtual_sdl.laboratory import load_lifsi_laboratory  # noqa: E402
from virtual_sdl.orchestrator import Campaign, CampaignConfig, decision_seed, initial_design  # noqa: E402
from virtual_sdl.planners import PlanningContext, make_planner  # noqa: E402
from virtual_sdl.pool import load_lifsi_pool  # noqa: E402
import lifsi_smoke  # noqa: E402

DEFAULT = electrolyte_gp.BOTORCH_DEFAULT_FIT
RESTART = electrolyte_gp.BOUNDED_RESTART_FIT
VALIDATION_SEEDS = (101, 102, 103)
NORMAL_DECISIONS = ("A011", "A016", "A021", "A026", "A036", "A040")
PROBLEM_DECISIONS = ("A028", "A029", "A030", "A031")
TOLERANCE = 1e-6
MULTISTART_COUNT = 20
SAMPLE_COUNT = 5000
OUTPUT = ROOT / "results" / "phase3" / "validation"


def run_campaign(pool, method: str, seed: int, policy) -> dict:
    name = f"{policy.name}-{method}-s{seed}"
    directory = OUTPUT / "histories" / name
    config = CampaignConfig(method, seed, initial_selections=10, attempt_budget=40)
    history = CampaignHistory(directory, name, method, seed)
    planner = make_planner(method) if method == "random" else make_planner(method, policy)
    result = Campaign(config, pool, planner, load_lifsi_laboratory(), history, report=lambda _: None).run(
        {"fit_policy": policy.name, "fault_injection": "disabled"}
    )
    print(f"campaign {name}: {result.status}, {result.attempts} attempts, {result.accepted} accepted, {result.seconds:.2f} s")
    return {"name": name, "directory": directory, "status": result.status, "accepted": result.accepted, "error": result.error}


def history_datasets(directory: Path, group: str, label: str, method: str) -> list[dict]:
    events = read_history(directory)
    accepted = [e for e in events if e["event"] == "state" and e["state"] == "ACCEPTED"]
    datasets = []
    for decision in (e for e in events if e["event"] == "decision" and e["phase"] == "planner"):
        previous = [e for e in accepted if e["attempt_id"] < decision["attempt_id"]]
        datasets.append(
            {
                "group": group,
                "name": f"{label}-{decision['attempt_id']}",
                "method": method,
                "attempt": decision["attempt_id"],
                "indices": [e["candidate_index"] for e in previous],
                "outcomes": [e["log10_outcomes"] for e in previous],
                "seed": decision["decision_seed"],
            }
        )
    return datasets


def development_datasets(pool) -> list[dict]:
    datasets = []
    for source in phase2_datasets(len(pool)):
        method, _, attempt = source["name"].partition("-")
        if source["history"] is None:
            continue
        if method == "maxvar" and attempt in PROBLEM_DECISIONS:
            group = "P"
        elif attempt in NORMAL_DECISIONS:
            group = "N"
        else:
            continue
        datasets.append(source | {"group": group, "method": method, "attempt": attempt})
    return datasets


def small_datasets(pool) -> list[dict]:
    datasets = []
    for seed in VALIDATION_SEEDS:
        laboratory = load_lifsi_laboratory()
        design = initial_design(seed, len(pool), 10)
        outcomes = []
        for number, index in enumerate(design[:9]):
            measurement = laboratory.characterize(laboratory.prepare(pool.recipes[index], f"small-{seed}-{number}"))
            values = np.array([measurement.conductivity, measurement.viscosity], dtype=float)
            outcomes.append(lifsi_smoke.to_log_outcomes(values).tolist())
        for count in range(2, 10):
            for method in ("maxvar", "beacon"):
                datasets.append(
                    {
                        "group": "S",
                        "name": f"s{seed}-n{count}",
                        "method": method,
                        "attempt": f"n{count}",
                        "indices": design[:count],
                        "outcomes": outcomes[:count],
                        "seed": decision_seed(seed, count + 1),
                    }
                )
    return datasets


def raw_parameters(gp) -> np.ndarray:
    return np.array(
        [
            gp.likelihood.noise_covar.raw_noise.item(),
            gp.mean_module.constant.item(),
            gp.covar_module.raw_outputscale.item(),
            gp.covar_module.base_kernel.raw_lengthscale.item(),
        ]
    )


def numpy_objective(raw: np.ndarray, x: np.ndarray, y: np.ndarray) -> float:
    """Per-datum MAP objective written independently of GPyTorch."""
    noise = max(raw[0], 1e-4)
    constant = raw[1]
    outputscale, lengthscale = np.logaddexp(0.0, raw[2]), np.logaddexp(0.0, raw[3])
    standardized = (y - y.mean()) / y.std(ddof=1)
    gram = gp_reference.kernel_matrix("matern52", x, x, lengthscale, outputscale) + noise * np.eye(len(x))
    try:
        factor = np.linalg.cholesky(gram)
    except np.linalg.LinAlgError:
        return -math.inf
    solved = np.linalg.solve(factor, standardized - constant)
    likelihood = -0.5 * solved @ solved - np.log(np.diag(factor)).sum() - 0.5 * len(x) * math.log(2 * math.pi)
    prior = 0.0
    for value, shape, rate in ((lengthscale, 3.0, 6.0), (outputscale, 2.0, 0.15), (noise, 1.1, 0.05)):
        prior += shape * math.log(rate) - gammaln(shape) + (shape - 1) * math.log(value) - rate * value
    return float((likelihood + prior) / len(x))


def local_probe(gp, x: np.ndarray, y: np.ndarray) -> float:
    """Improvement found by a derivative-free search around the solution."""
    start = raw_parameters(gp)
    point = start
    bounds = [(1e-4, None), (None, None), (None, None), (None, None)]
    for _ in range(2):
        simplex = np.vstack([point, point + 0.1 * np.eye(4)])
        point = minimize(
            lambda raw: -numpy_objective(raw, x, y),
            point,
            method="Nelder-Mead",
            bounds=bounds,
            options={"initial_simplex": simplex, "xatol": 1e-10, "fatol": 1e-12, "maxiter": 4000, "maxfev": 8000},
        ).x
    return numpy_objective(point, x, y) - numpy_objective(start, x, y)


def close(actual, expected, rtol: float, atol: float) -> tuple[bool, float]:
    ratio = np.abs(actual - expected) / (atol + rtol * np.abs(expected))
    return bool(np.all(ratio <= 1.0)), float(ratio.max())


def decide(pool, dataset: dict, policy):
    eligible = np.ones(len(pool), dtype=bool)
    eligible[dataset["indices"]] = False
    context = PlanningContext(
        pool.inputs, tuple(dataset["indices"]), np.array(dataset["outcomes"]), eligible, dataset["seed"]
    )
    planner = make_planner(dataset["method"], policy)
    proposal = planner.propose(context)
    model = planner.last_model if dataset["method"] == "maxvar" else planner.algorithm.last_model
    return planner, proposal, model, eligible


def validate_decision(pool, dataset: dict) -> dict:
    row = {key: dataset[key] for key in ("group", "name", "method")} | {"observations": len(dataset["indices"])}
    x = pool.inputs.numpy()
    train_x = x[dataset["indices"]]
    outcomes = np.array(dataset["outcomes"])
    _, default_proposal, default_model, _ = decide(pool, dataset, DEFAULT)
    row["default_index"] = default_proposal.index
    row["default_probe_gains"] = [
        local_probe(gp, train_x, outcomes[:, output]) for output, gp in enumerate(default_model.models)
    ]
    started = time.perf_counter()
    try:
        planner, proposal, model, eligible = decide(pool, dataset, RESTART)
    except Exception as error:
        row["failure"] = f"{type(error).__name__}: {error}"
        row["diagnostics"] = getattr(error, "diagnostics", {})
        return row
    row["decision_seconds"] = time.perf_counter() - started
    row["index"] = proposal.index
    row["default_fits"] = default_proposal.diagnostics["fits"]
    row["fits"] = proposal.diagnostics["fits"]
    row["warnings"] = proposal.diagnostics["warnings"]
    row["checks"], means, variances = [], [], []
    for output, gp in enumerate(model.models):
        fit = proposal.diagnostics["fits"][output]
        independent_objective = numpy_objective(raw_parameters(gp), train_x, outcomes[:, output])
        mean, covariance = gp_reference.posterior(
            "matern52", train_x, outcomes[:, output], x, electrolyte_gp.describe_gp(gp)
        )
        with torch.no_grad():
            posterior = gp.posterior(pool.inputs)
        mean_ok, mean_ratio = close(posterior.mean.reshape(-1).numpy(), mean, 1e-6, 1e-8)
        variance_ok, variance_ratio = close(posterior.variance.reshape(-1).numpy(), np.diag(covariance), 1e-6, 1e-9)
        means.append(mean)
        variances.append(np.diag(covariance))
        row["checks"].append(
            {
                "objective_difference": abs(independent_objective - fit["objective_after"]),
                "probe_gain": local_probe(gp, train_x, outcomes[:, output]),
                "posterior_mean_ok": mean_ok,
                "posterior_mean_ratio": mean_ratio,
                "posterior_variance_ok": variance_ok,
                "posterior_variance_ratio": variance_ratio,
            }
        )
    if dataset["method"] == "maxvar":
        total = sum(variances)
        row["selection_ok"] = bool(eligible[proposal.index] and total[proposal.index] >= total[eligible].max() * (1 - 1e-6))
    else:
        algorithm = planner.algorithm
        samples, archive = algorithm.last_samples.numpy(), algorithm.last_archive.numpy()
        scores = gp_reference.knn_sum(samples, archive, electrolyte_gp.NEIGHBOURS)
        scores_ok, _ = close(algorithm.last_scores.numpy(), scores, 1e-10, 1e-10)
        archive_ok, _ = close(archive, np.column_stack([m[dataset["indices"]] for m in means]), 1e-6, 1e-8)
        argmax = int(np.argmax(np.where(eligible, scores, -np.inf)))
        row["selection_ok"] = bool(scores_ok and archive_ok and argmax == proposal.index)
        row["scores_ok"], row["archive_ok"] = scores_ok, archive_ok
    return row


def joint_sampling_check(pool, dataset: dict) -> dict:
    _, _, model, _ = decide(pool, dataset, RESTART)
    x, train_x, outcomes = pool.inputs.numpy(), pool.inputs.numpy()[dataset["indices"]], np.array(dataset["outcomes"])
    with warnings.catch_warnings(record=True) as caught, torch.random.fork_rng(devices=[]):
        warnings.simplefilter("always")
        torch.manual_seed(1234)
        draws = torch.stack(
            [draw_discrete_samples(model, pool.inputs, method="exact") for _ in range(SAMPLE_COUNT)]
        ).numpy()
    result = {"name": dataset["name"], "warnings": sorted({f"{w.category.__name__}: {w.message}" for w in caught})}
    result["warning_count"] = len(caught)
    for output, gp in enumerate(model.models):
        mean, covariance = gp_reference.posterior(
            "matern52", train_x, outcomes[:, output], x, electrolyte_gp.describe_gp(gp)
        )
        variance = np.diag(covariance)
        mean_bound = 5 * np.sqrt(np.clip(variance, 0, None) / SAMPLE_COUNT) + 1e-8
        covariance_bound = 5 * np.sqrt((np.outer(variance, variance) + covariance**2) / SAMPLE_COUNT) + 1e-8
        sample_mean = draws[:, :, output].mean(axis=0)
        sample_covariance = np.cov(draws[:, :, output], rowvar=False)
        result[f"output{output}_mean_ratio"] = float((np.abs(sample_mean - mean) / mean_bound).max())
        result[f"output{output}_covariance_ratio"] = float((np.abs(sample_covariance - covariance) / covariance_bound).max())
    return result


def multistart(pool, dataset: dict, output: int, row: dict) -> dict:
    train_x = pool.inputs[dataset["indices"]]
    train_y = torch.tensor(dataset["outcomes"], dtype=torch.float64)[:, output : output + 1]
    objectives, statuses = [], []
    for start in range(MULTISTART_COUNT):
        gp = electrolyte_gp.build_isotropic_gp(train_x, train_y)
        mll = ExactMarginalLogLikelihood(gp.likelihood, gp)
        with torch.random.fork_rng(devices=[]), warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            torch.manual_seed(2000 + start)
            sample_all_priors(gp)
            mll.train()
            try:
                result = fit_gpytorch_mll_scipy(mll, options={"ftol": 1e-12, "gtol": 1e-8})
            except Exception as error:
                statuses.append(f"{type(error).__name__}")
                continue
        statuses.append(result.status.name if not caught else f"{result.status.name} with warnings")
        objectives.append(objective_of(gp))
    restart = row["fits"][output]["objective_after"]
    gap = max(objectives) - restart
    verdict = "no better start"
    if gap > TOLERANCE:
        verdict = "different local optimum" if row["checks"][output]["probe_gain"] <= TOLERANCE else "early stop"
    return {
        "name": dataset["name"],
        "method": dataset["method"],
        "output": output,
        "restart_objective": restart,
        "best_start": max(objectives),
        "gap": gap,
        "verdict": verdict,
        "statuses": {s: statuses.count(s) for s in set(statuses)},
    }


def report(campaigns, rows, sampling, starts) -> None:
    succeeded = [r for r in rows if "failure" not in r]
    failures = [r for r in rows if "failure" in r]
    fits = [(r, o, r["fits"][o], r["checks"][o]) for r in succeeded for o in (0, 1)]
    print(f"\ndatasets {len({(r['group'], r['name'], r['method']) for r in rows if r['group'] != 'S'}) + len({r['name'] for r in rows if r['group'] == 'S'})}")
    print(f"decisions {len(rows)} " + str({g: sum(r['group'] == g for r in rows) for g in 'PNSV'}))
    print(f"restart-policy model fits {len(fits)}")
    print(f"optimizer runs: initial {sum(len(f['optimizer_results']) for _, _, f, _ in fits)}, restarts {sum(f['restart_count'] for _, _, f, _ in fits)}")
    counts = [f["restart_count"] for _, _, f, _ in fits]
    print("restart counts", {c: counts.count(c) for c in sorted(set(counts))})
    statuses = [s["status"] for _, _, f, _ in fits for s in f["restarts"]]
    print("restart statuses", {s: statuses.count(s) for s in set(statuses)})
    print("initial-fit retries", sum(len(f["optimizer_results"]) > 1 for _, _, f, _ in fits))
    print("fit warnings", [w for _, _, f, _ in fits for w in f["warnings"]] or "none")
    print("decision warnings", sorted({w for r in succeeded for w in r["warnings"]}) or "none")
    gains = [f["objective_after"] - f["objective_initial_fit"] for _, _, f, _ in fits]
    improved = [(r["name"], r["method"], o, f["objective_after"] - f["objective_initial_fit"]) for r, o, f, _ in fits if f["objective_after"] - f["objective_initial_fit"] > TOLERANCE]
    print(f"fits improved by restarting (> 1e-6): {len(improved)}, largest {max(gains):.3e}")
    for item in improved:
        print("   ", item)
    projected = [f["largest_projected_gradient"] for _, _, f, _ in fits]
    print(f"projected gradient median {np.median(projected):.2e}, max {max(projected):.2e}; above 1e-2: {sum(p > 1e-2 for p in projected)}")
    seconds_default = sum(f["seconds"] for r in succeeded for f in r["default_fits"])
    print(f"fit seconds: default {seconds_default:.2f}, restart policy {sum(f['seconds'] for _, _, f, _ in fits):.2f}")

    print("\ncriterion 1: failures of the restart policy")
    for row in failures:
        print("   ", row["group"], row["name"], row["method"], row["failure"])
    bad_campaigns = [c["name"] for c in campaigns if c["name"].startswith(RESTART.name) and c["status"] != "completed_budget"]
    print(f"    failed decisions {len(failures)}, restart-policy campaigns not completed {bad_campaigns or 'none'}")
    probe = [(r["name"], r["method"], o, c["probe_gain"]) for r, o, _, c in fits if c["probe_gain"] > TOLERANCE]
    print(f"criterion 2 (I2): fits failing the local probe {len(probe)}, largest probe gain {max(c['probe_gain'] for *_, c in fits):.3e}")
    for item in probe:
        print("   ", item)
    control = {r["name"]: r["default_probe_gains"][0] for r in rows if r["group"] == "P"}
    print("criterion 2 (I3): positive control gains", {k: f"{v:.3e}" for k, v in control.items()})
    default_early = [(r["name"], r["method"], o, g) for r in rows for o, g in enumerate(r["default_probe_gains"]) if g > TOLERANCE]
    print(f"default fits failing the local probe, by group: " + str({g: sum(1 for r in rows if r['group'] == g for v in r['default_probe_gains'] if v > TOLERANCE) for g in 'PNSV'}))
    for item in default_early:
        print("   ", item)
    print(f"criterion 3 (I1): largest objective difference {max(c['objective_difference'] for *_, c in fits):.3e}")
    for key in ("mean", "variance"):
        bad = [(r["name"], r["method"], o) for r, o, _, c in fits if not c[f"posterior_{key}_ok"]]
        print(f"criterion 3 (I4): posterior {key} outside tolerance {len(bad)}, largest ratio to tolerance {max(c[f'posterior_{key}_ratio'] for *_, c in fits):.3e}")
        for item in bad[:20]:
            print("   ", item)
    wrong = [(r["name"], r["method"]) for r in succeeded if not r["selection_ok"]]
    print(f"criterion 3 (I5): decisions failing the selection check {len(wrong)} {wrong[:20]}")
    print("criterion 3 (I6): joint sampling ratios to bound")
    for entry in sampling:
        print("   ", entry)
    verdicts = [s["verdict"] for s in starts]
    print("criterion 4 (I7):", {v: verdicts.count(v) for v in set(verdicts)})
    for entry in starts:
        print("   ", entry)
    print("\ncampaigns")
    for campaign in campaigns:
        print("   ", campaign["name"], campaign["status"], campaign["accepted"], campaign["error"] or "")
    for group in "PNSV":
        members = [r for r in succeeded if r["group"] == group]
        changed = [(r["name"], r["method"]) for r in members if r["index"] != r["default_index"]]
        print(f"group {group}: selections differing from default {len(changed)} of {len(members)} {changed}")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pool = load_lifsi_pool()
    campaigns = [run_campaign(pool, method, 100, RESTART) for method in ("random", "maxvar", "beacon")]
    datasets = development_datasets(pool) + small_datasets(pool)
    for policy in (DEFAULT, RESTART):
        for seed in VALIDATION_SEEDS:
            for method in ("maxvar", "beacon"):
                campaign = run_campaign(pool, method, seed, policy)
                campaigns.append(campaign)
                label = f"{policy.name}-{method}-s{seed}"
                datasets += history_datasets(campaign["directory"], "V", label, method)
    rows = []
    for count, dataset in enumerate(datasets, start=1):
        rows.append(validate_decision(pool, dataset))
        if count % 50 == 0:
            print(f"validated {count} of {len(datasets)} decisions", flush=True)
    lookup = {(d["name"], d["method"]): (d, r) for d, r in zip(datasets, rows)}
    sampling = []
    for seed in VALIDATION_SEEDS:
        candidates = [d for d in datasets if d["name"].startswith(f"{RESTART.name}-beacon-s{seed}-")]
        if candidates:
            sampling.append(joint_sampling_check(pool, candidates[-1]))
    selected = [(d, (0,)) for d in datasets if d["group"] == "P"]
    for seed in VALIDATION_SEEDS:
        for method in ("maxvar", "beacon"):
            key = (f"{RESTART.name}-{method}-s{seed}-A025", method)
            if key in lookup:
                selected.append((lookup[key][0], (0, 1)))
    selected += [(lookup[(f"s101-n{n}", "maxvar")][0], (0, 1)) for n in (2, 5)]
    starts = [
        multistart(pool, dataset, output, lookup[(dataset["name"], dataset["method"])][1])
        for dataset, outputs in selected
        if "failure" not in lookup[(dataset["name"], dataset["method"])][1]
        for output in outputs
    ]
    for campaign in campaigns:
        campaign["directory"] = str(campaign["directory"].relative_to(ROOT))
    payload = {"campaigns": campaigns, "rows": rows, "sampling": sampling, "multistart": starts}
    (OUTPUT / "validation.json").write_text(json.dumps(json_safe(payload), indent=1), encoding="utf-8")
    report(campaigns, rows, sampling, starts)


if __name__ == "__main__":
    main()
