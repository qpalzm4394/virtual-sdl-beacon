"""Compare LiFSI correlations in the raw CSV with those printed in Fig. 4 of the OEDB paper."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

import audit_oedb as audit

OUTPUT_PATH = Path(audit.OUTPUT_DIR) / "oedb_figure4_check.json"

VARIABLES = {
    "sigma": audit.CONDUCTIVITY,
    "eta": audit.VISCOSITY,
    "d_cation": "Cation's Diffusivity (m²/s)",
    "cn_solvent": "Coordination (Cation ← Solvent)",
    "cn_anion": "Coordination (Cation←Anion)",
    "density": "Density (g/cm³)",
}

PAPER_FIGURE4_PEARSON = {
    ("sigma", "eta"): -0.42,
    ("sigma", "d_cation"): 0.72,
    ("sigma", "cn_solvent"): 0.39,
    ("sigma", "cn_anion"): -0.38,
    ("sigma", "density"): -0.52,
    ("eta", "d_cation"): -0.48,
    ("eta", "cn_solvent"): -0.55,
    ("eta", "cn_anion"): 0.54,
    ("eta", "density"): 0.74,
    ("d_cation", "cn_solvent"): 0.43,
    ("d_cation", "cn_anion"): -0.39,
    ("d_cation", "density"): -0.65,
    ("cn_solvent", "cn_anion"): -0.90,
    ("cn_solvent", "density"): -0.35,
    ("cn_anion", "density"): 0.38,
}

COMPARISON_STATUS = "unresolved: database version and figure filtering conditions are unconfirmed"

AXIS_LIMITS = {"sigma": 80.0, "eta": 80.0, "d_cation": 1.5e-9}


def correlations(frame: pd.DataFrame) -> dict:
    return {
        f"{first}-{second}": {
            "paper": value,
            "csv": round(float(frame[VARIABLES[first]].corr(frame[VARIABLES[second]])), 3),
        }
        for (first, second), value in PAPER_FIGURE4_PEARSON.items()
    }


def mean_absolute_gap(table: dict) -> float:
    return float(np.mean([abs(entry["csv"] - entry["paper"]) for entry in table.values()]))


def main() -> None:
    frame = pd.read_csv(audit.RAW_PATH, encoding="utf-8-sig")
    lithium_fsi = frame[audit.SUBSETS["LiFSI"](frame)]
    inside_axes = lithium_fsi
    for name, limit in AXIS_LIMITS.items():
        inside_axes = inside_axes[inside_axes[VARIABLES[name]] <= limit]
    variants = {
        "all LiFSI rows": (lithium_fsi, "literature comparison"),
        "LiFSI rows inside Fig. 4 axis limits": (inside_axes, "post hoc diagnostic"),
        "LiFSI rows with exp-ID": (lithium_fsi[lithium_fsi["exp-ID"].notna()], "post hoc diagnostic"),
        "LiFSI rows without exp-ID": (lithium_fsi[lithium_fsi["exp-ID"].isna()], "post hoc diagnostic"),
    }
    comparisons = {}
    for label, (subset, role) in variants.items():
        table = correlations(subset)
        comparisons[label] = {
            "role": role,
            "rows": len(subset),
            "solvents_with_removed_rows": sorted(set(lithium_fsi.drop(subset.index)[audit.SOLVENT])),
            "mean_absolute_gap": mean_absolute_gap(table),
            "maximum": {name: float(subset[column].max()) for name, column in VARIABLES.items()},
            "pearson": table,
        }
    report = {
        "status": COMPARISON_STATUS,
        "raw_sha256": audit.file_sha256(audit.RAW_PATH),
        "comparisons": comparisons,
    }
    OUTPUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(COMPARISON_STATUS)
    for label, result in comparisons.items():
        print(f"\n{label} [{result['role']}]: n={result['rows']} mean|gap|={result['mean_absolute_gap']:.3f}")
        removed = result["solvents_with_removed_rows"]
        print(f"solvents with removed rows: {len(removed)} {removed[:5]}")
        print({name: round(value, 12) for name, value in result["maximum"].items()})
        print("  " + "; ".join(f"{pair} {v['csv']} ({v['paper']})" for pair, v in result["pearson"].items()))


if __name__ == "__main__":
    main()
