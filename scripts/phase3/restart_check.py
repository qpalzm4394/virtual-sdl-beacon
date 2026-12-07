"""Exploratory check outside the pre-registered protocol: restart L-BFGS-B from the returned solution.

Nothing here changes the operating policy.
"""

import time
import warnings

import numpy as np
import torch
from fitting_study import OBJECTIVE_TOLERANCE, objective_of, phase2_datasets, reference_run

import electrolyte_gp
from botorch.optim.fit import fit_gpytorch_mll_scipy
from gpytorch.mlls import ExactMarginalLogLikelihood
from virtual_sdl.planners import near_maximum
from virtual_sdl.pool import load_lifsi_pool

MAXIMUM_RESTARTS = 5


def fit_with_restarts(train_x, train_y, policy):
    gp = electrolyte_gp.build_isotropic_gp(train_x, train_y)
    record = electrolyte_gp.fit_and_record(gp, policy)
    objective, statuses, messages = record["objective_after"], [], []
    started = time.perf_counter()
    for _ in range(MAXIMUM_RESTARTS):
        mll = ExactMarginalLogLikelihood(gp.likelihood, gp)
        mll.train()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = fit_gpytorch_mll_scipy(mll, options=dict(policy.optimizer_options) or None)
        messages += [f"{w.category.__name__}: {w.message}" for w in caught]
        statuses.append(result.status.name)
        updated = objective_of(gp)
        gain, objective = updated - objective, updated
        if gain <= OBJECTIVE_TOLERANCE:
            break
    gp.eval()
    return gp, {
        "objective": objective,
        "restarts": len(statuses),
        "statuses": statuses,
        "warnings": record["warnings"] + messages,
        "settled": gain <= OBJECTIVE_TOLERANCE,
        "projected_gradient": electrolyte_gp.largest_projected_gradient(
            ExactMarginalLogLikelihood(gp.likelihood, gp)
        ),
        "seconds": record["seconds"] + time.perf_counter() - started,
    }


def main() -> None:
    pool = load_lifsi_pool()
    datasets = phase2_datasets(len(pool))
    for policy in (electrolyte_gp.BOTORCH_DEFAULT_FIT, electrolyte_gp.STRICT_FIT):
        rows, premature, changed = [], [], []
        for dataset in datasets:
            train_x = pool.inputs[dataset["indices"]]
            outcomes = torch.tensor(dataset["outcomes"], dtype=torch.float64)
            models, plain = [], []
            with torch.random.fork_rng(devices=[]):
                torch.manual_seed(dataset["seed"])
                for output in (0, 1):
                    gp, row = fit_with_restarts(train_x, outcomes[:, output : output + 1], policy)
                    reference = reference_run(train_x, outcomes[:, output : output + 1], start_state=gp.state_dict())
                    row["continuation_gain"] = reference["objective"] - row["objective"]
                    rows.append(row)
                    models.append(gp)
                    if row["continuation_gain"] > OBJECTIVE_TOLERANCE:
                        premature.append((dataset["name"], output, row["continuation_gain"]))
                torch.manual_seed(dataset["seed"])
                for output in (0, 1):
                    gp = electrolyte_gp.build_isotropic_gp(train_x, outcomes[:, output : output + 1])
                    electrolyte_gp.fit_and_record(gp, policy)
                    plain.append(gp)
            if "maxvar" in dataset["methods"]:
                eligible = np.ones(len(pool), dtype=bool)
                eligible[dataset["indices"]] = False
                chosen = []
                for group in (plain, models):
                    with torch.no_grad():
                        scores = sum(gp.posterior(pool.inputs).variance.reshape(-1) for gp in group).numpy()
                    ties = near_maximum(scores, eligible)
                    chosen.append(int(np.random.default_rng(dataset["seed"]).choice(ties)))
                if chosen[0] != chosen[1]:
                    changed.append(dataset["name"])
        print(f"== {policy.name} with restarts: {len(rows)} fits")
        print("every restart status SUCCESS", all(s == "SUCCESS" for r in rows for s in r["statuses"]))
        print("settled within the restart limit", sum(r["settled"] for r in rows))
        counts = [r["restarts"] for r in rows]
        print("restart counts", {c: counts.count(c) for c in sorted(set(counts))})
        print("warnings", [w for r in rows for w in r["warnings"]] or "none")
        print(f"largest projected gradient {max(r['projected_gradient'] for r in rows):.3e}")
        print(f"fit seconds total {sum(r['seconds'] for r in rows):.2f}")
        print(f"premature stops by the continuation test {len(premature)}: {premature}")
        print(f"MaxVar selections changed by restarting: {changed or 'none'}")


if __name__ == "__main__":
    main()
