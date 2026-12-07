"""Synthetic multi-output verification of official BEACON (protocol: docs/beacon_deviations.md Sec. 9)."""

import json

import gp_reference
import numpy as np
import pytest
import torch
from conftest import PROJECT_ROOT
from electrolyte_gp import RecordingBEACON, build_isotropic_gp, describe_gp, fit_and_record

from beacon.acquisition import draw_discrete_samples, knn_novelty
from beacon.algorithms import get_algorithm
from beacon.models import build_independent_gps

pytestmark = pytest.mark.filterwarnings("error:GP fitting failed:RuntimeWarning")

MEAN_TOLERANCE = {"rtol": 1e-6, "atol": 1e-8}
COVARIANCE_TOLERANCE = {"rtol": 1e-6, "atol": 1e-9}
SAMPLE_COUNT = 5000
SAMPLING_SEED = 1234
OBSERVED = [1, 6, 10, 14, 19]
MEASUREMENTS: dict = {}


def record_closeness(label: str, actual: np.ndarray, reference: np.ndarray, rtol: float, atol: float) -> None:
    error = np.abs(actual - reference)
    ratio = error / (atol + rtol * np.abs(reference))
    entry = MEASUREMENTS.setdefault(label, {"max_absolute_error": 0.0, "max_error_over_tolerance": 0.0})
    entry["max_absolute_error"] = max(entry["max_absolute_error"], float(error.max()))
    entry["max_error_over_tolerance"] = max(entry["max_error_over_tolerance"], float(ratio.max()))
    assert ratio.max() <= 1.0, f"{label}: max error {error.max():.3e}, {ratio.max():.2f} x tolerance"


@pytest.fixture(scope="module", autouse=True)
def write_measurements():
    yield
    path = PROJECT_ROOT / "results" / "phase1" / "synthetic_measurements.json"
    path.write_text(json.dumps(MEASUREMENTS, indent=2), encoding="utf-8")


def true_outcomes(x: np.ndarray) -> np.ndarray:
    return np.column_stack([np.sin(2 * np.pi * x), x**2])


@pytest.fixture(scope="module")
def problem() -> dict:
    grid = np.linspace(0.0, 1.0, 21)
    noise = np.random.default_rng(0).normal(0.0, 0.1, size=(len(OBSERVED), 2))
    observed_y = true_outcomes(grid[OBSERVED]) + noise
    return {
        "x": grid[:, None],
        "train_x": grid[OBSERVED][:, None],
        "train_y": observed_y,
        "candidates": torch.tensor(grid[:, None], dtype=torch.float64),
        "torch_train_x": torch.tensor(grid[OBSERVED][:, None], dtype=torch.float64),
        "torch_train_y": torch.tensor(observed_y, dtype=torch.float64),
    }


@pytest.fixture(scope="module")
def fitted(problem):
    torch.manual_seed(0)
    algorithm = get_algorithm("beacon", discrete_sampler="exact")
    assert (algorithm.config.kernel, algorithm.config.likelihood, algorithm.config.k) == ("rbf", "gamma", 10)
    assert algorithm.config.archive == "posterior_mean"
    return algorithm, algorithm.fit(problem["torch_train_x"], problem["torch_train_y"])


@pytest.fixture(scope="module")
def reference(problem, fitted) -> list:
    _, model = fitted
    return [
        gp_reference.posterior(
            "rbf", problem["train_x"], problem["train_y"][:, output], problem["x"], describe_gp(model.models[output])
        )
        for output in range(2)
    ]


@pytest.fixture(scope="module")
def joint_samples(problem, fitted) -> np.ndarray:
    _, model = fitted
    torch.manual_seed(SAMPLING_SEED)
    draws = [draw_discrete_samples(model, problem["candidates"], method="exact") for _ in range(SAMPLE_COUNT)]
    return torch.stack(draws).numpy()


def test_independent_double_precision_cpu_model(fitted):
    _, model = fitted
    assert len(model.models) == 2
    assert all(p.device.type == "cpu" and p.dtype == torch.float64 for p in model.parameters())


@pytest.mark.parametrize("output", [0, 1])
def test_output_standardization(problem, fitted, output):
    _, model = fitted
    transform = model.models[output].outcome_transform
    targets = problem["train_y"][:, output]
    record_closeness("standardization mean", np.array(float(transform.means)), targets.mean(), **MEAN_TOLERANCE)
    record_closeness("standardization sd", np.array(float(transform.stdvs)), targets.std(ddof=1), **MEAN_TOLERANCE)


def test_posterior_mean(problem, fitted, reference):
    _, model = fitted
    with torch.no_grad():
        actual = model.posterior(problem["candidates"]).mean.numpy()
    expected = np.column_stack([mean for mean, _ in reference])
    record_closeness("posterior mean", actual, expected, **MEAN_TOLERANCE)


@pytest.mark.parametrize("output", [0, 1])
def test_latent_variance_and_covariance(problem, fitted, reference, output):
    _, model = fitted
    sub = model.models[output]
    with torch.no_grad():
        latent = sub.posterior(problem["candidates"])
        noisy = sub.posterior(problem["candidates"], observation_noise=True)
        variance = latent.variance.numpy().ravel()
        covariance = latent.distribution.covariance_matrix.numpy()
        noisy_variance = noisy.variance.numpy().ravel()
    expected = reference[output][1]
    record_closeness("latent variance", variance, np.diag(expected), **COVARIANCE_TOLERANCE)
    record_closeness("latent covariance", covariance, expected, **COVARIANCE_TOLERANCE)
    description = describe_gp(sub)
    added = description["noise_variance_standardized"] * description["outcome_sd"] ** 2
    record_closeness("observation variance", noisy_variance, np.diag(expected) + added, **COVARIANCE_TOLERANCE)
    assert added > 100 * COVARIANCE_TOLERANCE["atol"]


@pytest.mark.parametrize("output", [0, 1])
def test_official_sampler_matches_joint_latent_posterior(joint_samples, reference, output):
    mean, covariance = reference[output]
    draws = joint_samples[:, :, output]
    variance = np.clip(np.diag(covariance), 0.0, None)
    mean_bound = 5 * np.sqrt(variance / SAMPLE_COUNT) + 1e-8
    covariance_bound = 5 * np.sqrt((np.outer(variance, variance) + covariance**2) / SAMPLE_COUNT) + 1e-8
    mean_ratio = np.abs(draws.mean(axis=0) - mean) / mean_bound
    empirical = np.cov(draws, rowvar=False)
    covariance_ratio = np.abs(empirical - covariance) / covariance_bound
    off_diagonal = ~np.eye(len(mean), dtype=bool)
    independent_marginal_ratio = np.abs(empirical)[off_diagonal] / covariance_bound[off_diagonal]
    MEASUREMENTS[f"joint sampling output {output}"] = {
        "max_mean_error_over_bound": float(mean_ratio.max()),
        "max_covariance_error_over_bound": float(covariance_ratio.max()),
        "max_offdiagonal_over_bound_if_independent": float(independent_marginal_ratio.max()),
    }
    assert mean_ratio.max() <= 1.0
    assert covariance_ratio.max() <= 1.0
    assert independent_marginal_ratio.max() > 1.0


@pytest.mark.parametrize("duplicated", [3, 10])
def test_identical_inputs_receive_the_same_sample(problem, fitted, reference, duplicated):
    _, model = fitted
    candidates = torch.cat([problem["candidates"], problem["candidates"][duplicated : duplicated + 1]])
    torch.manual_seed(SAMPLING_SEED)
    draws = torch.stack([draw_discrete_samples(model, candidates, method="exact") for _ in range(200)]).numpy()
    for output in range(2):
        difference = np.abs(draws[:, duplicated, output] - draws[:, -1, output]).max()
        bound = 0.01 * np.sqrt(reference[output][1][duplicated, duplicated]) + 1e-6
        MEASUREMENTS[f"duplicate input {duplicated} output {output}"] = {"difference_over_bound": float(difference / bound)}
        assert difference <= bound


def test_denoised_archive_is_the_posterior_mean_at_observed_inputs(problem, fitted, reference):
    algorithm, model = fitted
    archive = algorithm.archive(model, problem["torch_train_x"], problem["torch_train_y"]).numpy()
    expected = np.column_stack([mean[OBSERVED] for mean, _ in reference])
    record_closeness("denoised archive", archive, expected, **MEAN_TOLERANCE)
    effect = np.abs(archive - problem["train_y"]).max()
    MEASUREMENTS["denoising effect"] = {"max_difference_from_observations": float(effect)}
    assert effect > 1e-3


@pytest.mark.parametrize(("neighbours", "expected"), [(2, 1.618034), (10, 3.118034)])
def test_knn_novelty_by_hand(neighbours, expected):
    archive = torch.tensor([[0.0, 0.0], [1.0, 0.0], [0.0, 2.0]], dtype=torch.float64)
    sample = torch.tensor([[0.0, 0.5]], dtype=torch.float64)
    assert float(knn_novelty(sample, archive, neighbours)[0]) == pytest.approx(expected, abs=1e-6)


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("neighbours", [3, 10])
def test_selection_matches_independent_argmax(problem, reference, seed, neighbours):
    algorithm = RecordingBEACON(discrete_sampler="exact", k=neighbours)
    available = torch.ones(21, dtype=torch.bool)
    available[OBSERVED] = False
    torch.manual_seed(seed)
    chosen = algorithm.suggest(
        problem["torch_train_x"], problem["torch_train_y"], candidates=problem["candidates"], available=available
    )
    torch.manual_seed(seed)
    model = algorithm.fit(problem["torch_train_x"], problem["torch_train_y"])
    sample = draw_discrete_samples(model, problem["candidates"], method="exact").numpy()
    archive = np.column_stack([mean[OBSERVED] for mean, _ in reference])
    scores = gp_reference.knn_sum(sample, archive, neighbours)
    record_closeness("acquisition scores", algorithm.last_scores.numpy(), scores, rtol=1e-6, atol=1e-6)
    scores[OBSERVED] = -np.inf
    assert chosen == int(np.argmax(scores))


def run_sequence(problem, steps: int, seed: int) -> list[int]:
    algorithm = get_algorithm("beacon", discrete_sampler="exact")
    torch.manual_seed(seed)
    available = torch.ones(21, dtype=torch.bool)
    available[OBSERVED] = False
    train_x, train_y = problem["torch_train_x"], problem["torch_train_y"]
    chosen = []
    for _ in range(steps):
        index = algorithm.suggest(train_x, train_y, candidates=problem["candidates"], available=available)
        chosen.append(index)
        available[index] = False
        train_x = torch.cat([train_x, problem["candidates"][index : index + 1]])
        outcome = true_outcomes(problem["x"][index])
        train_y = torch.cat([train_y, torch.tensor(outcome, dtype=torch.float64)])
    return chosen


def test_no_repeat_until_exhaustion_then_explicit_error(problem):
    chosen = run_sequence(problem, 16, seed=7)
    assert sorted(chosen + OBSERVED) == list(range(21))
    algorithm = get_algorithm("beacon", discrete_sampler="exact")
    with pytest.raises(RuntimeError, match="already been evaluated"):
        algorithm.suggest(
            problem["torch_train_x"],
            problem["torch_train_y"],
            candidates=problem["candidates"],
            available=torch.zeros(21, dtype=torch.bool),
        )


def test_same_seed_reproduces_the_sequence(problem):
    first = run_sequence(problem, 5, seed=11)
    assert first == run_sequence(problem, 5, seed=11)


@pytest.fixture(scope="module")
def planar_problem() -> dict:
    generator = np.random.default_rng(1)
    x = generator.uniform(size=(30, 2))
    outcomes = np.column_stack([np.sin(2 * np.pi * x[:, 0]) + x[:, 1], x[:, 0] * x[:, 1]])
    train_y = outcomes[:8] + generator.normal(0.0, 0.1, size=(8, 2))
    return {"x": x, "train_x": x[:8], "train_y": train_y}


@pytest.mark.parametrize(("variant", "lengthscales"), [("official ard matern", 2), ("official rbf", 2), ("isotropic", 1)])
def test_matern_and_rbf_variants_match_reference(planar_problem, variant, lengthscales):
    torch.manual_seed(0)
    train_x = torch.tensor(planar_problem["train_x"], dtype=torch.float64)
    train_y = torch.tensor(planar_problem["train_y"], dtype=torch.float64)
    candidates = torch.tensor(planar_problem["x"], dtype=torch.float64)
    if variant == "isotropic":
        models = [build_isotropic_gp(train_x, train_y[:, j : j + 1]) for j in range(2)]
        assert all(fit_and_record(gp)["healthy"] for gp in models)
    else:
        kernel = "matern" if "matern" in variant else "rbf"
        models = list(build_independent_gps(train_x, train_y, kernel=kernel).models)
    kind = "rbf" if "rbf" in variant else "matern52"
    for output, gp in enumerate(models):
        description = describe_gp(gp)
        assert len(description["lengthscale"]) == lengthscales
        base = gp.covar_module.base_kernel
        if kind == "matern52":
            assert base.nu == 2.5
            assert float(base.lengthscale_prior.concentration) == 3.0
            assert float(base.lengthscale_prior.rate) == 6.0
            assert float(gp.covar_module.outputscale_prior.concentration) == 2.0
            assert float(gp.covar_module.outputscale_prior.rate) == pytest.approx(0.15)
        assert float(gp.likelihood.noise_covar.noise_prior.concentration) == pytest.approx(1.1)
        assert float(gp.likelihood.noise_covar.noise_prior.rate) == pytest.approx(0.05)
        mean, covariance = gp_reference.posterior(
            kind, planar_problem["train_x"], planar_problem["train_y"][:, output], planar_problem["x"], description
        )
        with torch.no_grad():
            posterior = gp.posterior(candidates)
            actual_mean = posterior.mean.numpy().ravel()
            actual_covariance = posterior.distribution.covariance_matrix.numpy()
        record_closeness(f"{variant} mean", actual_mean, mean, **MEAN_TOLERANCE)
        record_closeness(f"{variant} covariance", actual_covariance, covariance, **COVARIANCE_TOLERANCE)
