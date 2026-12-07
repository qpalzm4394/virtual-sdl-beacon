"""LiFSI smoke test of BEACON on isolated OEDB reference values. Not a self-driving-lab implementation."""

import hashlib
import io
import json
import math
import os
import platform
import time
import warnings
from contextlib import redirect_stdout
from importlib import metadata
from pathlib import Path

import official_beacon

official_beacon.add_to_path()

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402

from electrolyte_gp import BEACON_SETTINGS, describe_gp, make_electrolyte_beacon, make_official_beacon  # noqa: E402

PROJECT_ROOT = official_beacon.PROJECT_ROOT
RAW_PATH = PROJECT_ROOT / "data" / "raw" / "OEDB Computational Dataset.csv"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
CANDIDATES_PATH = PROCESSED_DIR / "lifsi_candidates.csv"
REFERENCE_PATH = PROCESSED_DIR / "lifsi_reference.csv"
OUTPUT_PATH = PROJECT_ROOT / "results" / "phase1" / "lifsi_smoke.json"

ID = "ID"
SOLVENT = "Solvent"
MOLALITY = "Concentration (mol/kg)"
OUTCOMES = ["Ionic Conductivity (mS/cm)", "Viscosity (mPa·s)"]
OUTCOME_UNITS = np.array([1.0, 1.0])
MOLALITY_MINIMUM, MOLALITY_RANGE = 0.5, 3.5
CANDIDATE_COUNT = 208
SOLVENT_COUNT = 26
DEVELOPMENT_SEED = 100
INITIAL_COUNT = 10
SEQUENTIAL_COUNT = 5


def prepare_lifsi_files() -> None:
    """Split the LiFSI rows of the raw file into candidate inputs and reference outcomes."""
    raw = pd.read_csv(RAW_PATH, encoding="utf-8-sig")
    rows = raw[(raw["Cation"] == "Li") & (raw["Anion"] == "FSI")].sort_values(ID)
    values = rows[OUTCOMES].to_numpy()
    if len(rows) != CANDIDATE_COUNT or not (np.isfinite(values) & (values > 0)).all():
        raise ValueError("Unexpected LiFSI subset")
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    rows[[ID, SOLVENT, MOLALITY]].to_csv(CANDIDATES_PATH, index=False, encoding="utf-8")
    rows[[ID, *OUTCOMES]].to_csv(REFERENCE_PATH, index=False, encoding="utf-8", float_format="%.17g")


def load_candidates() -> pd.DataFrame:
    return pd.read_csv(CANDIDATES_PATH, encoding="utf-8")


def load_reference() -> pd.DataFrame:
    return pd.read_csv(REFERENCE_PATH, encoding="utf-8")


def encode_inputs(candidates: pd.DataFrame) -> torch.Tensor:
    """One-hot solvent and molality scaled by the known pool range."""
    solvents = sorted(candidates[SOLVENT].unique())
    if len(solvents) != SOLVENT_COUNT:
        raise ValueError("Unexpected number of solvents")
    one_hot = (candidates[SOLVENT].to_numpy()[:, None] == np.array(solvents)[None, :]).astype(float)
    molality = (candidates[MOLALITY].to_numpy() - MOLALITY_MINIMUM) / MOLALITY_RANGE
    return torch.tensor(np.column_stack([one_hot, molality]), dtype=torch.float64)


class ReferenceLookup:
    """Return the raw reference outcomes of one requested candidate at a time."""

    def __init__(self, reference: pd.DataFrame):
        self._table = reference.set_index(ID)[OUTCOMES]
        self.requested: list[int] = []

    def measure(self, candidate_id: int) -> np.ndarray:
        if candidate_id in self.requested:
            raise ValueError(f"Candidate {candidate_id} was already measured")
        self.requested.append(candidate_id)
        return self._table.loc[candidate_id].to_numpy(dtype=float)


def to_log_outcomes(raw: np.ndarray) -> np.ndarray:
    return np.log10(raw / OUTCOME_UNITS)


def propose(algorithm, inputs: torch.Tensor, observed: list[int], outcomes: np.ndarray) -> int:
    """Select the next candidate from inputs and observed outcomes only."""
    available = torch.ones(len(inputs), dtype=torch.bool)
    available[observed] = False
    train_y = torch.tensor(outcomes, dtype=torch.float64)
    return algorithm.suggest(inputs[observed], train_y, candidates=inputs, available=available)


def initial_selection(count: int) -> list[int]:
    return np.random.RandomState(DEVELOPMENT_SEED).choice(count, INITIAL_COUNT, replace=False).tolist()


def run_sequence(algorithm, reference: pd.DataFrame) -> dict:
    candidates = load_candidates()
    inputs = encode_inputs(candidates)
    identifiers = candidates[ID].tolist()
    lookup = ReferenceLookup(reference)
    observed = initial_selection(len(candidates))
    outcomes = np.array([to_log_outcomes(lookup.measure(identifiers[i])) for i in observed])
    initial = list(observed)
    torch.manual_seed(DEVELOPMENT_SEED)
    steps = []
    for iteration in range(SEQUENTIAL_COUNT):
        printed = io.StringIO()
        started = time.perf_counter()
        with warnings.catch_warnings(record=True) as caught, redirect_stdout(printed):
            warnings.simplefilter("always")
            index = propose(algorithm, inputs, observed, outcomes)
        seconds = time.perf_counter() - started
        if index in observed:
            raise RuntimeError("An evaluated candidate was proposed again")
        raw = lookup.measure(identifiers[index])
        row = candidates.iloc[index]
        fit_records = getattr(algorithm, "last_fit_records", None)
        ordered = torch.sort(algorithm.last_scores[~torch.isin(torch.arange(len(inputs)), torch.tensor(observed))])
        steps.append(
            {
                "iteration": iteration + 1,
                "candidate_index": index,
                "candidate_id": identifiers[index],
                "solvent": row[SOLVENT],
                "molality": float(row[MOLALITY]),
                "solvent_observed_before": int((candidates.iloc[observed][SOLVENT] == row[SOLVENT]).sum()),
                "score": float(algorithm.last_scores[index]),
                "runner_up_score": float(ordered.values[-2]),
                "sample_log10": algorithm.last_samples[index].tolist(),
                "observed_raw": raw.tolist(),
                "observed_log10": to_log_outcomes(raw).tolist(),
                "suggest_seconds": seconds,
                "fit_records": fit_records,
                "hyperparameters": [describe_gp(gp) for gp in algorithm.last_model.models],
                "warnings": [f"{w.category.__name__}: {w.message} ({w.filename}:{w.lineno})" for w in caught],
                "official_debug_output": printed.getvalue().splitlines(),
                "scores": algorithm.last_scores.tolist(),
            }
        )
        observed.append(index)
        outcomes = np.vstack([outcomes, to_log_outcomes(raw)])
    return {
        "initial_indices": initial,
        "initial_solvents": candidates.iloc[initial][SOLVENT].tolist(),
        "selected_indices": observed[INITIAL_COUNT:],
        "requested_ids": lookup.requested,
        "selected_ids": [identifiers[i] for i in observed],
        "steps": steps,
    }


def run_official_kernel(kernel: str) -> dict:
    """Run the unmodified official GP path; its fit messages are printed because of BEACON_DEBUG_OPT."""
    return run_sequence(make_official_beacon(kernel), load_reference())


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_record() -> dict:
    return {
        "development_seed": DEVELOPMENT_SEED,
        "initial_count": INITIAL_COUNT,
        "sequential_count": SEQUENTIAL_COUNT,
        "beacon_settings": BEACON_SETTINGS,
        "outcome_transform": "log10(value / 1 unit)",
        "official_commit": official_beacon.commit_hash(),
        "python": platform.python_version(),
        "packages": {name: metadata.version(name) for name in ["torch", "botorch", "gpytorch", "linear_operator", "numpy"]},
        "torch_threads": torch.get_num_threads(),
        "raw_sha256": file_sha256(RAW_PATH),
        "candidates_sha256": file_sha256(CANDIDATES_PATH),
        "reference_sha256": file_sha256(REFERENCE_PATH),
    }


def implied_correlations(lengthscale: float) -> dict:
    """Matern 5/2 correlation at representative distances of this input encoding."""

    def correlation(distance: float) -> float:
        scaled = math.sqrt(5.0) * distance / lengthscale
        return (1.0 + scaled + scaled**2 / 3.0) * math.exp(-scaled)

    step = 0.5 / MOLALITY_RANGE
    return {
        "same_solvent_adjacent_molality": correlation(step),
        "same_solvent_full_molality_range": correlation(1.0),
        "other_solvent_same_molality": correlation(math.sqrt(2.0)),
    }


def main() -> None:
    prepare_lifsi_files()
    isotropic = run_sequence(make_electrolyte_beacon(), load_reference())
    for step in isotropic["steps"]:
        for record in step["fit_records"]:
            record["implied_correlations"] = implied_correlations(record["lengthscale"][0])
    report = {"run": run_record(), "isotropic_matern": isotropic}
    os.environ["BEACON_DEBUG_OPT"] = "1"
    report["official"] = {kernel: run_official_kernel(kernel) for kernel in ["rbf", "matern"]}
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print_summary(report)


def print_summary(report: dict) -> None:
    print(json.dumps(report["run"], indent=1))
    isotropic = report["isotropic_matern"]
    print("initial", isotropic["initial_indices"], isotropic["initial_solvents"])
    for step in isotropic["steps"]:
        print(
            f"step {step['iteration']}: id={step['candidate_id']} {step['solvent']} {step['molality']} m "
            f"(solvent seen {step['solvent_observed_before']}x) score={step['score']:.3f} "
            f"runner-up={step['runner_up_score']:.3f} raw={[round(v, 4) for v in step['observed_raw']]} "
            f"time={step['suggest_seconds']:.3f}s"
        )
        for name, record in zip(["conductivity", "viscosity"], step["fit_records"]):
            print(
                f"   {name}: healthy={record['healthy']} l={record['lengthscale'][0]:.3f} "
                f"s2={record['outputscale']:.3f} noise={record['noise_variance_standardized']:.2e} "
                f"c={record['constant_mean_standardized']:.3f} mean/sd={record['outcome_mean']:.3f}/{record['outcome_sd']:.3f} "
                f"map {record['objective_before']:.4f}->{record['objective_after']:.4f} "
                f"fit={record['seconds']:.3f}s fit_warnings={len(record['warnings'])}"
            )
            for message in record["warnings"]:
                print(f"      fit warning: {message}")
            print(f"      gradient={ {k: f'{v:.1e}' for k, v in record['largest_gradient'].items()} }")
            print(f"      correlations={ {k: round(v, 3) for k, v in record['implied_correlations'].items()} }")
        print_messages(step)
    for kernel, result in report["official"].items():
        print(f"official {kernel}: selected {[(s['solvent'], s['molality']) for s in result['steps']]}")
        print(f"   times={[round(s['suggest_seconds'], 3) for s in result['steps']]}")
        for step in result["steps"]:
            for name, description in zip(["conductivity", "viscosity"], step["hyperparameters"]):
                lengths = description["lengthscale"]
                print(
                    f"   step {step['iteration']} {name}: n={len(lengths)} l=[{min(lengths):.3f}, {max(lengths):.3f}] "
                    f"molality={lengths[-1]:.3f} noise={description['noise_variance_standardized']:.2e}"
                )
            print_messages(step)


def print_messages(step: dict) -> None:
    """Print every captured warning and official debug line without filtering."""
    print(f"   step {step['iteration']} captured warnings: {len(step['warnings'])}")
    for message in step["warnings"]:
        print(f"      {message}")
    for line in step["official_debug_output"]:
        print(f"      official output: {line}")


if __name__ == "__main__":
    main()
