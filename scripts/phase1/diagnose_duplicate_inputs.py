"""Diagnose why identical candidate inputs receive slightly different official exact samples.

Post hoc diagnostic only; it does not change the pre-fixed acceptance criterion.
"""

import json
import math

import official_beacon

official_beacon.add_to_path()

import gpytorch  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

from beacon.acquisition import draw_discrete_samples  # noqa: E402
from beacon.algorithms import get_algorithm  # noqa: E402

OBSERVED = [1, 6, 10, 14, 19]
DRAWS = 200
SAMPLING_SEED = 1234
JITTERS = [None, 1e-10, 1e-12]


def synthetic_model():
    grid = np.linspace(0.0, 1.0, 21)
    truth = np.column_stack([np.sin(2 * np.pi * grid), grid**2])
    observed = truth[OBSERVED] + np.random.default_rng(0).normal(0.0, 0.1, size=(len(OBSERVED), 2))
    candidates = torch.tensor(grid[:, None], dtype=torch.float64)
    torch.manual_seed(0)
    model = get_algorithm("beacon", discrete_sampler="exact").fit(candidates[OBSERVED], torch.tensor(observed))
    return model, candidates


def measure(model, candidates, duplicated: int, jitter: float | None) -> list[dict]:
    extended = torch.cat([candidates, candidates[duplicated : duplicated + 1]])
    setting = gpytorch.settings.cholesky_jitter(double_value=jitter) if jitter else gpytorch.settings.debug(True)
    with setting:
        torch.manual_seed(SAMPLING_SEED)
        draws = torch.stack([draw_discrete_samples(model, extended, method="exact") for _ in range(DRAWS)]).numpy()
    results = []
    for output in range(2):
        with torch.no_grad():
            posterior_sd = float(model.models[output].posterior(extended).variance[duplicated].sqrt())
        outcome_sd = model.models[output].outcome_transform.stdvs.item()
        difference = draws[:, duplicated, output] - draws[:, -1, output]
        bound = 0.01 * posterior_sd + 1e-6
        results.append(
            {
                "duplicated": duplicated,
                "output": output,
                "jitter_setting": jitter or "default",
                "posterior_sd": posterior_sd,
                "difference_sd": float(difference.std(ddof=1)),
                "outcome_sd": outcome_sd,
                "difference_sd_if_jitter_is_in_outcome_units": math.sqrt(2 * (jitter or 1e-8)),
                "max_difference_over_bound": float(np.abs(difference).max() / bound),
                "fraction_of_draws_over_bound": float((np.abs(difference) > bound).mean()),
            }
        )
    return results


def main() -> None:
    model, candidates = synthetic_model()
    rows = [row for jitter in JITTERS for duplicated in (3, 10) for row in measure(model, candidates, duplicated, jitter)]
    path = official_beacon.PROJECT_ROOT / "results" / "phase1" / "duplicate_input_diagnostic.json"
    path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for row in rows:
        print({key: (f"{value:.3g}" if isinstance(value, float) else value) for key, value in row.items()})


if __name__ == "__main__":
    main()
