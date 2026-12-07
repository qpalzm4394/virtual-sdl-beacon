import csv
import statistics
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "audit"))

import audit_oedb as audit  # noqa: E402

AUDITED_RAW_SHA256 = "bd3377b5b1d68d03246414cca72564ebf10bb27d89261b0c47cfaf3559dce780"


def make_frame(rows: list[tuple[str, float, float, float]]) -> pd.DataFrame:
    records = [
        {
            audit.ID: index,
            audit.CATION: "Li",
            audit.ANION: "FSI",
            audit.SOLVENT: solvent,
            audit.MOLALITY: molality,
            audit.CONDUCTIVITY: conductivity,
            audit.VISCOSITY: viscosity,
            "Anion SMILES": "anion",
            "Solvent SMILES": solvent,
        }
        for index, (solvent, molality, conductivity, viscosity) in enumerate(rows)
    ]
    columns = [audit.ID, *audit.COMPOSITION, *audit.PROPERTIES, "Anion SMILES", "Solvent SMILES"]
    numeric = {name: float for name in [audit.MOLALITY, *audit.PROPERTIES]}
    return pd.DataFrame(records, columns=columns).astype(numeric)


@pytest.mark.parametrize("rows", [[], [("A", 0.5, 1.0, 2.0)], [("A", 0.5, 1.0, 2.0), ("A", 1.0, 1.0, 3.0)]])
def test_degenerate_subsets_report_a_status(rows):
    summary = audit.summarize_subset(make_frame(rows))
    assert summary["valid_candidates"] == len(rows)
    assert summary["status"].startswith("undefined")


def test_fewer_candidates_than_initial_selections():
    values = np.arange(10.0).reshape(5, 2)
    assert "fewer candidates" in audit.scaling_stability(values)["status"]


def test_constant_property_has_no_scale():
    values = np.column_stack([np.zeros(20), np.arange(20.0)])
    assert "constant property" in audit.scaling_stability(values)["status"]


def test_constant_initial_draws_are_counted_and_skipped():
    conductivity = np.r_[np.zeros(19), 1.0]
    summary = audit.scaling_stability(np.column_stack([conductivity, np.arange(20.0)]))
    assert 0 < summary["degenerate_initial_draws"] < audit.SCALING_DRAWS
    assert np.isfinite(summary["relative_axis_weight_ratio"]).all()


def test_series_statistics_without_long_series():
    frame = make_frame([("A", 0.5, 1.0, 2.0), ("B", 0.5, 2.0, 3.0)])
    assert "status" in audit.series_roughness(frame, audit.CONDUCTIVITY)
    assert audit.monotonic_share(frame, audit.CONDUCTIVITY) is None


def test_conflicting_values_for_one_composition_are_detected():
    frame = make_frame([("A", 0.5, 1.0, 2.0), ("A", 0.5, 1.5, 2.0), ("B", 0.5, 1.0, 2.0), ("B", 0.5, 1.0, 2.0)])
    conflicts = audit.find_conflicts(frame, audit.COMPOSITION)
    assert conflicts["repeated_compositions"] == 2
    assert conflicts["compositions_with_conflicting_values"] == {audit.CONDUCTIVITY: 1, audit.VISCOSITY: 0}


def test_grid_cells_by_hand():
    values = np.array([[0.0, 0.0], [1.0, 1.0], [0.49, 0.51]])
    assert audit.grid_cells(values, 2).tolist() == [0, 3, 1]


def test_uniform_coverage_by_hand():
    assert audit.expected_uniform_coverage(np.array([1, 1]), 1) == pytest.approx(0.5)
    assert audit.expected_uniform_coverage(np.array([3, 1]), 2) == pytest.approx((1.0 + 0.5) / 2)


def test_pearson_matches_hand_calculation():
    conductivity = [1.0, 2.0, 3.0, 4.0]
    viscosity = [1.0, 3.0, 2.0, 4.0]
    frame = make_frame([("A", 0.5 * (i + 1), x, y) for i, (x, y) in enumerate(zip(conductivity, viscosity))])
    assert audit.summarize_subset(frame)["pearson_linear"] == pytest.approx(0.8, abs=1e-12)
    assert statistics.correlation(conductivity, viscosity) == pytest.approx(0.8, abs=1e-12)


@pytest.fixture(scope="module")
def standard_library_rows() -> list[dict]:
    if not audit.RAW_PATH.exists():
        pytest.skip("raw OEDB file is not available")
    with audit.RAW_PATH.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def raw_frame() -> pd.DataFrame:
    if not audit.RAW_PATH.exists():
        pytest.skip("raw OEDB file is not available")
    return pd.read_csv(audit.RAW_PATH, encoding="utf-8-sig")


def has_both_outcomes(row: dict) -> bool:
    return all(row[name] and float(row[name]) > 0 for name in audit.PROPERTIES)


def is_lithium_fsi(row: dict) -> bool:
    return row[audit.CATION] == "Li" and row[audit.ANION] == "FSI"


def test_raw_counts_agree_with_standard_library_reader(standard_library_rows, raw_frame):
    valid = [row for row in standard_library_rows if has_both_outcomes(row)]
    assert len(standard_library_rows) == len(raw_frame)
    assert len(valid) == int(audit.valid_mask(raw_frame).sum())
    in_frame = audit.valid_mask(raw_frame) & audit.SUBSETS["LiFSI"](raw_frame)
    assert sum(map(is_lithium_fsi, valid)) == int(in_frame.sum())


def test_raw_lithium_fsi_pearson_agrees_with_standard_library(standard_library_rows, raw_frame):
    rows = [row for row in standard_library_rows if is_lithium_fsi(row) and has_both_outcomes(row)]
    independent = statistics.correlation(
        [float(row[audit.CONDUCTIVITY]) for row in rows],
        [float(row[audit.VISCOSITY]) for row in rows],
    )
    summary = audit.summarize_subset(raw_frame[audit.SUBSETS["LiFSI"](raw_frame)])
    assert summary["pearson_linear"] == pytest.approx(independent, abs=1e-12)


def test_audited_file_keeps_reported_lithium_fsi_pearson(raw_frame):
    assert audit.file_sha256(audit.RAW_PATH) == AUDITED_RAW_SHA256
    summary = audit.summarize_subset(raw_frame[audit.SUBSETS["LiFSI"](raw_frame)])
    assert summary["pearson_linear"] == pytest.approx(-0.21, abs=0.005)
