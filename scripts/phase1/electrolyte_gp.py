"""BEACON with independent isotropic Matern 5/2 GPs and recorded fit diagnostics."""

import copy
import math
import time
import warnings
from dataclasses import dataclass

import official_beacon

official_beacon.add_to_path()

import torch  # noqa: E402
from botorch.exceptions.warnings import OptimizationWarning  # noqa: E402
from botorch.fit import fit_gpytorch_mll  # noqa: E402
from botorch.models import ModelListGP, SingleTaskGP  # noqa: E402
from botorch.models.transforms.outcome import Standardize  # noqa: E402
from botorch.models.utils.gpytorch_modules import get_matern_kernel_with_gamma_prior  # noqa: E402
from botorch.optim.fit import fit_gpytorch_mll_scipy  # noqa: E402
from botorch.optim.utils import get_parameters_and_bounds  # noqa: E402
from gpytorch.means import ConstantMean  # noqa: E402
from gpytorch.mlls import ExactMarginalLogLikelihood  # noqa: E402

from beacon.algorithms import BEACON  # noqa: E402
from beacon.models import make_likelihood  # noqa: E402

NEIGHBOURS = 10
BEACON_SETTINGS = {"k": NEIGHBOURS, "archive": "posterior_mean", "discrete_sampler": "exact", "likelihood": "gamma"}


@dataclass(frozen=True)
class FitPolicy:
    """L-BFGS-B options and bounded restarts; no options means the installed defaults."""

    name: str
    optimizer_options: tuple[tuple[str, float], ...] = ()
    maximum_restarts: int = 0
    restart_gain_tolerance: float = 1e-6
    deterioration_allowance: float = 1e-10


BOTORCH_DEFAULT_FIT = FitPolicy("botorch_default")
STRICT_FIT = FitPolicy("strict_lbfgsb", (("ftol", 1e-12), ("gtol", 1e-8), ("maxiter", 15000)))
BOUNDED_RESTART_FIT = FitPolicy("bounded_restart", maximum_restarts=5)


class RestartFailure(ArithmeticError):
    """Restarting the optimizer did not end in a settled, healthy fit."""

    def __init__(self, message: str, restarts: list[dict]):
        super().__init__(message)
        self.restarts = restarts


def build_isotropic_gp(train_x: torch.Tensor, train_y: torch.Tensor) -> SingleTaskGP:
    """One-output GP that differs from the official ``matern`` option only in sharing one length scale."""
    return SingleTaskGP(
        train_x,
        train_y,
        covar_module=get_matern_kernel_with_gamma_prior(ard_num_dims=None),
        likelihood=make_likelihood("gamma"),
        mean_module=ConstantMean(),
        outcome_transform=Standardize(m=1),
    ).to(train_x)


def describe_gp(gp: SingleTaskGP) -> dict:
    return {
        "lengthscale": gp.covar_module.base_kernel.lengthscale.detach().reshape(-1).tolist(),
        "outputscale": gp.covar_module.outputscale.item(),
        "noise_variance_standardized": gp.likelihood.noise.item(),
        "constant_mean_standardized": gp.mean_module.constant.item(),
        "outcome_mean": gp.outcome_transform.means.item(),
        "outcome_sd": gp.outcome_transform.stdvs.item(),
    }


def map_objective(mll: ExactMarginalLogLikelihood) -> torch.Tensor:
    gp = mll.model
    gp.train()
    return mll(gp(*gp.train_inputs), gp.train_targets)


def largest_gradient(mll: ExactMarginalLogLikelihood) -> dict:
    mll.zero_grad()
    map_objective(mll).backward()
    gradients = {
        name: float(parameter.grad.abs().max()) for name, parameter in mll.named_parameters() if parameter.grad is not None
    }
    mll.zero_grad()
    return gradients


def largest_projected_gradient(mll: ExactMarginalLogLikelihood) -> float:
    """Largest component of the loss gradient projected on the parameter bounds, as in L-BFGS-B."""
    parameters, bounds = get_parameters_and_bounds(mll)
    mll.zero_grad()
    (-map_objective(mll)).backward()
    largest = 0.0
    for name, parameter in parameters.items():
        if parameter.grad is None:
            continue
        lower, upper = (None, None) if bounds.get(name) is None else bounds[name]
        value = parameter.detach()
        step = value - parameter.grad
        if lower is not None:
            step = torch.maximum(step, torch.as_tensor(lower, dtype=value.dtype))
        if upper is not None:
            step = torch.minimum(step, torch.as_tensor(upper, dtype=value.dtype))
        largest = max(largest, float((value - step).abs().max()))
    mll.zero_grad()
    return largest


def hyperparameters_are_finite(gp: SingleTaskGP) -> bool:
    return all(bool(torch.isfinite(parameter).all()) for parameter in gp.parameters())


def restart_until_settled(mll: ExactMarginalLogLikelihood, policy: FitPolicy, objective: float) -> list[dict]:
    """Restart L-BFGS-B with empty memory from the best state; the model ends in the best finite state."""
    gp, restarts = mll.model, []
    best_objective, best_state = objective, copy.deepcopy(gp.state_dict())
    previous, problem = objective, None
    for number in range(1, policy.maximum_restarts + 1):
        mll.train()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = fit_gpytorch_mll_scipy(mll, options=dict(policy.optimizer_options) or None)
        with torch.no_grad():
            current = float(map_objective(mll))
        gain = current - previous
        restarts.append(
            {
                "restart": number,
                "objective": current,
                "gain": gain,
                "status": result.status.name,
                "message": result.message,
                "iterations": result.step,
                "largest_projected_gradient": largest_projected_gradient(mll),
                "warnings": [f"{record.category.__name__}: {record.message}" for record in caught],
            }
        )
        gp.eval()
        restarts[-1] |= describe_gp(gp)
        finite = math.isfinite(current) and hyperparameters_are_finite(gp)
        if finite and current > best_objective:
            best_objective, best_state = current, copy.deepcopy(gp.state_dict())
        if not finite:
            problem = f"Non-finite objective or hyperparameters in restart {number}"
        elif result.status.name != "SUCCESS":
            problem = f"Restart {number} ended with status {result.status.name}: {result.message}"
        elif gain < -policy.deterioration_allowance:
            problem = f"Objective deteriorated by {-gain:.3e} in restart {number}"
        elif gain <= policy.restart_gain_tolerance:
            break
        elif number == policy.maximum_restarts:
            problem = f"Objective still improved by {gain:.3e} after {number} restarts"
        if problem:
            break
        previous = current
    gp.load_state_dict(best_state)
    if problem:
        raise RestartFailure(problem, restarts)
    return restarts


def fit_and_record(gp: SingleTaskGP, policy: FitPolicy = BOTORCH_DEFAULT_FIT) -> dict:
    """Fit by MAP estimation. Fitting errors propagate; nothing falls back silently."""
    optimizer_results = []

    def recording_optimizer(mll, closure=None, **kwargs):
        result = fit_gpytorch_mll_scipy(mll, closure=closure, **kwargs)
        optimizer_results.append(
            {
                "status": result.status.name,
                "message": result.message,
                "iterations": result.step,
                "loss": float(result.fval),
            }
        )
        return result

    extra = {"optimizer_kwargs": {"options": dict(policy.optimizer_options)}} if policy.optimizer_options else {}
    mll = ExactMarginalLogLikelihood(gp.likelihood, gp)
    with torch.no_grad():
        objective_before = float(map_objective(mll))
    started = time.perf_counter()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            fit_gpytorch_mll(mll, optimizer=recording_optimizer, **extra)
        except Exception as error:
            error.fit_warnings = [f"{record.category.__name__}: {record.message}" for record in caught]
            error.optimizer_results = optimizer_results
            raise
    with torch.no_grad():
        objective_initial_fit = float(map_objective(mll))
    restarts = []
    if policy.maximum_restarts:
        try:
            restarts = restart_until_settled(mll, policy, objective_initial_fit)
        except Exception as error:
            error.fit_warnings = [f"{record.category.__name__}: {record.message}" for record in caught]
            error.fit_warnings += [m for entry in getattr(error, "restarts", []) for m in entry["warnings"]]
            error.optimizer_results = optimizer_results
            raise
    seconds = time.perf_counter() - started
    with torch.no_grad():
        objective_after = float(map_objective(mll))
    gradients = largest_gradient(mll)
    projected = largest_projected_gradient(mll)
    gp.eval()
    description = describe_gp(gp)
    numbers = [value for entry in description.values() for value in (entry if isinstance(entry, list) else [entry])]
    optimizer_warnings = sum(issubclass(record.category, OptimizationWarning) for record in caught)
    return {
        "seconds": seconds,
        "warnings": [f"{record.category.__name__}: {record.message}" for record in caught]
        + [message for entry in restarts for message in entry["warnings"]],
        "optimization_warnings": optimizer_warnings,
        "objective_before": objective_before,
        "objective_initial_fit": objective_initial_fit,
        "objective_after": objective_after,
        "restart_count": len(restarts),
        "restarts": restarts,
        "largest_gradient": gradients,
        "largest_projected_gradient": projected,
        "policy": policy.name,
        "optimizer_results": optimizer_results,
        "healthy": optimizer_warnings == 0
        and all(math.isfinite(value) for value in numbers)
        and objective_after >= objective_before,
        **description,
    }


class RecordingBEACON(BEACON):
    """Official BEACON that also keeps the last model, archive, sample and scores."""

    def archive(self, model, train_x, train_y):
        self.last_model = model
        self.last_archive = super().archive(model, train_x, train_y).detach().clone()
        return self.last_archive

    def select_candidate(self, scores, samples, available, train_y):
        self.last_scores = scores.detach().clone()
        self.last_samples = samples.detach().clone()
        return super().select_candidate(scores, samples, available, train_y)


class IsotropicMaternBEACON(RecordingBEACON):
    """Official acquisition, archive and sampler with project-built isotropic GPs."""

    def __init__(self, *args, fit_policy: FitPolicy = BOTORCH_DEFAULT_FIT, **kwargs):
        super().__init__(*args, **kwargs)
        self.fit_policy = fit_policy

    def fit(self, train_x, train_y, *, seed=None, iteration=None):
        models, records = [], []
        for column in range(train_y.shape[-1]):
            gp = build_isotropic_gp(train_x, train_y[:, column : column + 1])
            records.append(fit_and_record(gp, self.fit_policy))
            models.append(gp)
        self.last_fit_records = records
        return ModelListGP(*models).eval()


def make_electrolyte_beacon(fit_policy: FitPolicy = BOTORCH_DEFAULT_FIT) -> IsotropicMaternBEACON:
    """The default policy reproduces Phase 1 and 2; operating planners pass their own."""
    return IsotropicMaternBEACON(fit_policy=fit_policy, **BEACON_SETTINGS)


def make_official_beacon(kernel: str) -> RecordingBEACON:
    return RecordingBEACON(kernel=kernel, **BEACON_SETTINGS)
