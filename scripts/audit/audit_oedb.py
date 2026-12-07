"""Read-only audit of the raw OEDB computational dataset.

Every quantity here uses the full reference outcomes. Nothing produced by this
script may be passed to an experiment planner.
"""

import hashlib
import json
import math
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_PATH = PROJECT_ROOT / "data" / "raw" / "OEDB Computational Dataset.csv"
OUTPUT_DIR = PROJECT_ROOT / "results" / "audit"

ID = "ID"
CATION = "Cation"
ANION = "Anion"
SOLVENT = "Solvent"
MOLALITY = "Concentration (mol/kg)"
CONDUCTIVITY = "Ionic Conductivity (mS/cm)"
VISCOSITY = "Viscosity (mPa·s)"
COMPOSITION = [CATION, ANION, SOLVENT, MOLALITY]
PROPERTIES = [CONDUCTIVITY, VISCOSITY]

ATTEMPT_BUDGET = 40
INITIAL_SELECTIONS = 10
GRID_RESOLUTIONS = [4, 5, 6, 8, 10]
SCALING_DRAWS = 5000
SCALING_SEED = 20261204
SAMPLING_SIZES = [208, 416, 624]
MINIMUM_ROWS_FOR_STATISTICS = 2

SUBSETS = {
    "LiFSI": lambda frame: (frame[CATION] == "Li") & (frame[ANION] == "FSI"),
    "LiTFSI": lambda frame: (frame[CATION] == "Li") & (frame[ANION] == "TFSI"),
    "LiFSI+LiTFSI": lambda frame: (frame[CATION] == "Li") & frame[ANION].isin(["FSI", "TFSI"]),
    "LiFSI+LiTFSI+LiPF6": lambda frame: (frame[CATION] == "Li") & frame[ANION].isin(["FSI", "TFSI", "PF6"]),
    "Li (all anions)": lambda frame: frame[CATION] == "Li",
    "All": lambda frame: frame[CATION].notna(),
}

BLUE = "#2a78d6"
ORANGE = "#eb6834"
CONTEXT_GRAY = "#c9c8c2"
INK = "#0b0b0b"
MUTED_INK = "#52514e"
SURFACE = "#fcfcfb"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def valid_mask(frame: pd.DataFrame) -> pd.Series:
    values = frame[PROPERTIES]
    return (np.isfinite(values) & (values > 0)).all(axis=1)


def describe_columns(frame: pd.DataFrame) -> list[dict]:
    return [
        {
            "column": name,
            "dtype": str(frame[name].dtype),
            "missing": int(frame[name].isna().sum()),
            "unique": int(frame[name].nunique()),
        }
        for name in frame.columns
    ]


def describe_composition_space(frame: pd.DataFrame) -> dict:
    solvent_smiles = frame.groupby(SOLVENT)["Solvent SMILES"].unique()
    anion_smiles = frame.groupby(ANION)["Anion SMILES"].unique()
    levels = {name: int(frame[name].nunique()) for name in COMPOSITION}
    return {
        "cations": frame[CATION].value_counts().sort_index().to_dict(),
        "anions": frame[ANION].value_counts().sort_index().to_dict(),
        "solvents": frame[SOLVENT].value_counts().sort_index().to_dict(),
        "molality_levels": frame[MOLALITY].value_counts().sort_index().to_dict(),
        "levels": levels,
        "full_factorial_size": math.prod(levels.values()),
        "duplicate_compositions": int(frame.duplicated(COMPOSITION).sum()),
        "duplicate_ids": int(frame[ID].duplicated().sum()),
        "duplicate_rows_ignoring_id": int(frame.drop(columns=ID).duplicated().sum()),
        "solvents_with_multiple_smiles": [name for name, values in solvent_smiles.items() if len(values) != 1],
        "anions_with_multiple_smiles": [name for name, values in anion_smiles.items() if len(values) != 1],
        "solvent_smiles": {name: str(values[0]) for name, values in solvent_smiles.items()},
        "solvent_smiles_with_disconnected_fragments": sorted(
            frame.loc[frame["Solvent SMILES"].str.contains(".", regex=False, na=False), SOLVENT].unique()
        ),
        "distinct_solvent_smiles": int(frame["Solvent SMILES"].nunique()),
    }


def find_conflicts(frame: pd.DataFrame, keys: list[str]) -> dict:
    """Compositions listed more than once and, among them, those with differing property values."""
    repeated = frame[frame.duplicated(keys, keep=False)]
    conflicting = {}
    for name in PROPERTIES:
        distinct = repeated.groupby(keys, dropna=False)[name].nunique(dropna=False)
        conflicting[name] = int((distinct > 1).sum())
    return {
        "keys": keys,
        "repeated_compositions": int(repeated.drop_duplicates(keys).shape[0]),
        "compositions_with_conflicting_values": conflicting,
    }


def describe_quality(frame: pd.DataFrame) -> dict:
    numeric = frame.select_dtypes("number")
    quality = {
        "total_missing_cells": int(frame.isna().sum().sum()),
        "rows_with_both_properties_valid": int(valid_mask(frame).sum()),
        "properties": {},
        "missing_by_category": {},
        "conflicts_by_name": find_conflicts(frame, COMPOSITION),
        "conflicts_by_structure": find_conflicts(frame, [CATION, "Anion SMILES", "Solvent SMILES", MOLALITY]),
    }
    for name in numeric.columns:
        values = numeric[name]
        quality["properties"][name] = {
            "missing": int(values.isna().sum()),
            "infinite": int(np.isinf(values).sum()),
            "zero": int((values == 0).sum()),
            "negative": int((values < 0).sum()),
            "quantiles": {
                str(level): float(values.quantile(level))
                for level in [0, 0.01, 0.25, 0.5, 0.75, 0.99, 1]
            }
            if values.notna().any()
            else {},
        }
    missing_columns = [name for name in frame.columns if 0 < frame[name].isna().sum() < len(frame)]
    for name in missing_columns:
        quality["missing_by_category"][name] = {
            group: frame[frame[name].isna()][group].value_counts().to_dict() for group in COMPOSITION
        }
    return quality


def exclusion_table(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, row in frame[~valid_mask(frame)].iterrows():
        reasons = []
        for name in PROPERTIES:
            if pd.isna(row[name]):
                reasons.append(f"{name}: missing")
            elif not np.isfinite(row[name]):
                reasons.append(f"{name}: non-finite")
            elif row[name] <= 0:
                reasons.append(f"{name}: non-positive")
        rows.append({**{key: row[key] for key in [ID, *COMPOSITION]}, "reason": "; ".join(reasons)})
    return pd.DataFrame(rows, columns=[ID, *COMPOSITION, "reason"])


def grid_cells(values: np.ndarray, bins: int) -> np.ndarray:
    if len(values) == 0:
        return np.empty(0, dtype=int)
    lower = values.min(axis=0)
    span = values.max(axis=0) - lower
    span = np.where(span > 0, span, 1.0)
    cells = np.floor((values - lower) / (span / bins)).astype(int)
    cells = np.minimum(cells, bins - 1)
    return cells[:, 0] * bins + cells[:, 1]


def expected_uniform_coverage(cell_counts: np.ndarray, draws: int) -> float:
    """Analytic expected fraction of occupied cells hit by sampling without replacement."""
    total = int(cell_counts.sum())
    if total == 0:
        raise ValueError("coverage is undefined for an empty candidate set")
    draws = min(draws, total)
    missed = [math.comb(total - int(count), draws) / math.comb(total, draws) for count in cell_counts]
    return float(1 - np.mean(missed))


def grid_summary(values: np.ndarray) -> dict:
    summary = {}
    for bins in GRID_RESOLUTIONS:
        counts = np.unique(grid_cells(values, bins), return_counts=True)[1]
        summary[str(bins)] = {
            "reachable_cells": int(counts.size),
            "total_cells": bins * bins,
            "singleton_cells": int((counts == 1).sum()),
            "largest_cell_share": float(counts.max() / counts.sum()),
            "reachability_ceiling_at_budget": float(min(ATTEMPT_BUDGET, counts.size) / counts.size),
            "analytic_uniform_coverage_at_budget": expected_uniform_coverage(counts, ATTEMPT_BUDGET),
        }
    return summary


def variance_decomposition(frame: pd.DataFrame, target: str) -> dict:
    """Share of log10 property variance explained by additive categorical effects."""
    response = np.log10(frame[target].to_numpy())
    if len(response) < MINIMUM_ROWS_FOR_STATISTICS or np.ptp(response) == 0:
        return {"status": "undefined: fewer than two rows or constant property"}
    total = float(((response - response.mean()) ** 2).sum())
    shares = {}
    factor_sets = {
        "molality": [MOLALITY],
        "solvent": [SOLVENT],
        "anion": [ANION],
        "solvent+molality": [SOLVENT, MOLALITY],
        "solvent+anion+molality": [SOLVENT, ANION, MOLALITY],
    }
    for label, factors in factor_sets.items():
        design = pd.get_dummies(frame[factors].astype(str), drop_first=True).to_numpy(dtype=float)
        design = np.column_stack([np.ones(len(frame)), design])
        fitted = design @ np.linalg.lstsq(design, response, rcond=None)[0]
        shares[label] = float(1 - ((response - fitted) ** 2).sum() / total)
    return shares


def series_roughness(frame: pd.DataFrame, target: str) -> dict:
    """Scatter around a per-series quadratic in molality.

    The residual mixes quadratic approximation error with MD statistical uncertainty,
    so it is descriptive only and must not be used as a GP observation noise.
    """
    residual_sum = 0.0
    degrees_of_freedom = 0
    for _, series in frame.groupby([CATION, ANION, SOLVENT]):
        if len(series) < 5:
            continue
        molality = series[MOLALITY].to_numpy()
        response = np.log10(series[target].to_numpy())
        residual = response - np.polyval(np.polyfit(molality, response, 2), molality)
        residual_sum += float((residual**2).sum())
        degrees_of_freedom += len(series) - 3
    if degrees_of_freedom == 0:
        return {"status": "undefined: no series with at least five molality levels"}
    return {
        "pooled_log10_residual_sd": math.sqrt(residual_sum / degrees_of_freedom),
        "valid_as_observation_noise": False,
    }


def monotonic_share(frame: pd.DataFrame, target: str) -> float | None:
    increases = []
    for _, series in frame.groupby([CATION, ANION, SOLVENT]):
        increases.extend(np.diff(series.sort_values(MOLALITY)[target].to_numpy()) > 0)
    return float(np.mean(increases)) if increases else None


def scaling_stability(values: np.ndarray) -> dict:
    """How strongly a scale fixed from 10 random candidates varies between draws."""
    if len(values) < INITIAL_SELECTIONS:
        return {"status": "undefined: fewer candidates than initial selections"}
    pool_deviation = values.std(axis=0, ddof=1)
    if np.any(pool_deviation == 0):
        return {"status": "undefined: constant property in the candidate pool"}
    generator = np.random.default_rng(SCALING_SEED)
    deviations = np.array(
        [
            values[generator.choice(len(values), INITIAL_SELECTIONS, replace=False)].std(axis=0, ddof=1)
            for _ in range(SCALING_DRAWS)
        ]
    )
    nondegenerate = np.all(deviations > 0, axis=1)
    if not nondegenerate.any():
        return {"status": "undefined: every initial draw has a constant property"}
    usable = deviations[nondegenerate]
    relative_weight = (usable[:, 0] / usable[:, 1]) / (pool_deviation[0] / pool_deviation[1])
    levels = [0.025, 0.5, 0.975]
    return {
        "pool_sd_log10": pool_deviation.tolist(),
        "degenerate_initial_draws": int((~nondegenerate).sum()),
        "initial_sd_over_pool_sd_conductivity": np.quantile(deviations[:, 0] / pool_deviation[0], levels).tolist(),
        "initial_sd_over_pool_sd_viscosity": np.quantile(deviations[:, 1] / pool_deviation[1], levels).tolist(),
        "relative_axis_weight_ratio": np.quantile(relative_weight, levels).tolist(),
        "smallest_initial_sd": deviations.min(axis=0).tolist(),
        "quantile_levels": levels,
    }


def summarize_subset(frame: pd.DataFrame) -> dict:
    valid = frame[valid_mask(frame)]
    if len(valid) < MINIMUM_ROWS_FOR_STATISTICS or (valid[PROPERTIES].nunique() < 2).any():
        return {
            "candidates": len(frame),
            "valid_candidates": len(valid),
            "status": "undefined: fewer than two valid candidates or a constant property",
        }
    linear = valid[PROPERTIES]
    logged = np.log10(linear)
    summary = {
        "candidates": len(frame),
        "valid_candidates": len(valid),
        "budget_share_of_pool": ATTEMPT_BUDGET / len(valid),
        "cations": int(valid[CATION].nunique()),
        "anions": int(valid[ANION].nunique()),
        "solvents": int(valid[SOLVENT].nunique()),
        "molality_levels": int(valid[MOLALITY].nunique()),
        "pearson_linear": float(linear.corr("pearson").iloc[0, 1]),
        "pearson_log10": float(logged.corr("pearson").iloc[0, 1]),
        "spearman": float(linear.rank().corr().iloc[0, 1]),
        "principal_axis_variance_share_log10": float(
            np.linalg.eigvalsh(np.corrcoef(logged.to_numpy().T)).max() / 2
        ),
        "log10_all_defined": bool(np.isfinite(logged.to_numpy()).all()),
        "statistics": {
            name: {
                "min": float(linear[name].min()),
                "median": float(linear[name].median()),
                "max": float(linear[name].max()),
                "skew_linear": float(linear[name].skew()),
                "skew_log10": float(logged[name].skew()),
                "decades": float(logged[name].max() - logged[name].min()),
            }
            for name in PROPERTIES
        },
        "grid_log10": grid_summary(logged.to_numpy()),
        "grid_linear": grid_summary(linear.to_numpy()),
        "variance_explained_log10": {name: variance_decomposition(valid, name) for name in PROPERTIES},
        "roughness": {name: series_roughness(valid, name) for name in PROPERTIES},
        "increasing_with_molality_share": {name: monotonic_share(valid, name) for name in PROPERTIES},
        "scaling_stability": scaling_stability(logged.to_numpy()),
    }
    return summary


def time_joint_sampling(size: int, repeats: int = 3) -> dict:
    """Time dense factorization of a size x size covariance, the core cost of exact joint sampling."""
    generator = np.random.default_rng(size)
    points = generator.random((size, 3))
    squared = ((points[:, None, :] - points[None, :, :]) ** 2).sum(axis=2)
    covariance = np.exp(-0.5 * squared / 0.09) + 1e-6 * np.eye(size)
    durations = []
    for _ in range(repeats):
        start = time.perf_counter()
        np.linalg.cholesky(covariance) @ generator.standard_normal(size)
        durations.append(time.perf_counter() - start)
    return {"size": size, "median_seconds": float(np.median(durations)), "matrix_megabytes": covariance.nbytes / 1e6}


def style_axis(axis, title: str, x_label: str, y_label: str) -> None:
    axis.set_title(title, color=INK, fontsize=10, loc="left")
    axis.set_xlabel(x_label, color=MUTED_INK)
    axis.set_ylabel(y_label, color=MUTED_INK)
    axis.set_facecolor(SURFACE)
    axis.grid(alpha=0.2, linewidth=0.6)
    axis.spines[["top", "right"]].set_visible(False)
    axis.tick_params(colors=MUTED_INK, labelsize=8)


def save_figure(figure, name: str) -> None:
    figure.patch.set_facecolor(SURFACE)
    figure.tight_layout()
    figure.savefig(OUTPUT_DIR / name, dpi=150)
    plt.close(figure)


def plot_distributions(frame: pd.DataFrame) -> None:
    figure, axes = plt.subplots(2, 2, figsize=(9, 6))
    for row, name in enumerate(PROPERTIES):
        for column, (label, values) in enumerate([("linear", frame[name]), ("log10", np.log10(frame[name]))]):
            axes[row, column].hist(values, bins=50, color=BLUE)
            x_label = name if label == "linear" else f"log10 {name}"
            style_axis(axes[row, column], f"{name.split(' (')[0]}, {label} (n={len(values)})", x_label, "count")
    save_figure(figure, "eda_distributions.png")


def plot_property_space(frame: pd.DataFrame) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(10, 4.4))
    for axis, logged in zip(axes, [False, True]):
        transform = np.log10 if logged else (lambda values: values)
        axis.scatter(transform(frame[VISCOSITY]), transform(frame[CONDUCTIVITY]), s=5, color=CONTEXT_GRAY, label="all other")
        for anion, color, marker in [("FSI", BLUE, "o"), ("TFSI", ORANGE, "^")]:
            part = frame[SUBSETS[f"Li{anion}"](frame)]
            axis.scatter(
                transform(part[VISCOSITY]), transform(part[CONDUCTIVITY]), s=16, color=color, marker=marker, label=f"Li{anion}"
            )
        prefix = "log10 " if logged else ""
        style_axis(axis, f"Property space ({'log10' if logged else 'linear'})", prefix + VISCOSITY, prefix + CONDUCTIVITY)
    axes[1].legend(frameon=False, fontsize=8)
    save_figure(figure, "eda_property_space.png")


def plot_subset_comparison(frame: pd.DataFrame) -> None:
    names = ["LiFSI", "LiTFSI", "LiFSI+LiTFSI", "LiFSI+LiTFSI+LiPF6", "Li (all anions)"]
    figure, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for axis, name in zip(axes, PROPERTIES):
        values = [np.log10(frame[SUBSETS[subset](frame)][name]) for subset in names]
        axis.boxplot(values, orientation="horizontal", tick_labels=names, flierprops={"markersize": 2})
        axis.invert_yaxis()
        style_axis(axis, f"log10 {name}", f"log10 {name}", "")
    save_figure(figure, "eda_subsets.png")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    hash_before = file_sha256(RAW_PATH)
    frame = pd.read_csv(RAW_PATH, encoding="utf-8-sig")

    exclusions = exclusion_table(frame)
    exclusions.to_csv(OUTPUT_DIR / "excluded_candidates.csv", index=False, encoding="utf-8")
    valid = frame[valid_mask(frame)]

    report = {
        "file": {
            "name": RAW_PATH.name,
            "bytes": RAW_PATH.stat().st_size,
            "sha256": hash_before,
            "rows": len(frame),
            "columns": frame.shape[1],
        },
        "columns": describe_columns(frame),
        "composition": describe_composition_space(frame),
        "quality": describe_quality(frame),
        "excluded_rows": len(exclusions),
        "subsets": {name: summarize_subset(frame[select(frame)]) for name, select in SUBSETS.items()},
    }
    deterministic_path = OUTPUT_DIR / "oedb_audit.json"
    deterministic_path.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=float), encoding="utf-8")

    timings = [time_joint_sampling(size) for size in SAMPLING_SIZES]
    (OUTPUT_DIR / "sampling_cost.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")

    plot_distributions(valid)
    plot_property_space(valid)
    plot_subset_comparison(valid)

    assert file_sha256(RAW_PATH) == hash_before, "raw file changed during the audit"
    print(f"sha256 {hash_before}")
    print(f"rows {len(frame)} valid {len(valid)} excluded {len(exclusions)}")
    print(f"audit sha256 {file_sha256(deterministic_path)}")
    print(json.dumps(timings))


if __name__ == "__main__":
    main()
