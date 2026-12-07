"""Benchmark figures from the analysis tables. Reference values are read for post hoc display only."""

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from virtual_sdl.benchmark import load_protocol  # noqa: E402

import lifsi_smoke  # noqa: E402

METHODS = ["random", "maxvar", "beacon"]
LABELS = {"random": "Random", "maxvar": "MaxVar", "beacon": "BEACON"}
COLORS = {"random": "#6b6b6b", "maxvar": "#D55E00", "beacon": "#0072B2"}
LINES = {"random": ":", "maxvar": "--", "beacon": "-"}
MARKERS = {"random": "o", "maxvar": "s", "beacon": "^"}
SCENARIOS = ["fault_free", "fault_injected"]
TITLES = {"fault_free": "Fault-free", "fault_injected": "Fault-injected (80/10/10)"}
OUTCOMES = [
    ("accepted", "Accepted", "#0072B2", ""),
    ("response_failures", "Response failure", "#D55E00", "///"),
    ("invalid_observations", "Invalid observation", "#E69F00", "..."),
]

plt.rcParams.update(
    {"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25}
)


def save(figure, output: Path, name: str) -> None:
    figure.savefig(output / f"{name}.png", dpi=200, bbox_inches="tight")
    plt.close(figure)


def band_plot(axis, table, x_column: str) -> None:
    for method in METHODS:
        group = table[table.method == method].groupby(x_column).reachability
        if not len(group):
            continue
        x = np.array(sorted(group.groups))
        axis.fill_between(x, group.quantile(0.25), group.quantile(0.75), color=COLORS[method], alpha=0.15, linewidth=0)
        axis.plot(x, group.mean(), color=COLORS[method], linestyle=LINES[method], linewidth=2, label=LABELS[method])


def trajectories_figure(trajectories, bins: int, seeds: int, protocol, output: Path, name: str) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(9, 3.6), sharey=True)
    for axis, scenario in zip(axes, SCENARIOS):
        table = trajectories[(trajectories.scenario == scenario) & (trajectories.bins == bins)]
        band_plot(axis, table, "attempt")
        axis.axvline(protocol["initial_selections"], color="#999999", linewidth=0.8)
        counts = table[table.attempt == 1].groupby("method").seed.nunique()
        used = ", ".join(f"{LABELS[m]} {counts.get(m, 0)}" for m in METHODS)
        axis.set_title(f"{TITLES[scenario]}\nevaluable seeds: {used}", fontsize=9)
        axis.set_xlabel("Experiment attempts (including failures and retries)")
        axis.set_ylim(0, 1)
    axes[0].set_ylabel(f"Reachability, {bins}x{bins} grid (fraction)")
    axes[0].legend(frameon=False, loc="upper left")
    figure.suptitle(
        f"LiFSI pool, {seeds} seeds: mean and 25th-75th percentile band; vertical line at attempt "
        f"{protocol['initial_selections']}",
        y=1.04,
    )
    save(figure, output, name)


def comparison_figure(campaigns, paired, per_seed, bins: int, seeds: int, output: Path) -> None:
    figure, axes = plt.subplots(2, 2, figsize=(10, 8), gridspec_kw={"height_ratios": [1, 1.25]})
    for column, (metric, label) in enumerate(
        [(f"final_{bins}", "Final reachability R(40)"), (f"aurc_{bins}", "AURC over 40 attempts")]
    ):
        axis = axes[0, column]
        for s, scenario in enumerate(SCENARIOS):
            for m, method in enumerate(METHODS):
                values = campaigns[(campaigns.scenario == scenario) & (campaigns.method == method)][metric].dropna()
                position = s * 4 + m
                jitter = np.linspace(-0.25, 0.25, len(values)) if len(values) > 1 else np.zeros(len(values))
                axis.scatter(position + jitter, values, s=14, color=COLORS[method], marker=MARKERS[method], alpha=0.55)
                if len(values):
                    axis.hlines(values.median(), position - 0.35, position + 0.35, color="black", linewidth=1.8)
        axis.set_xticks([s * 4 + m for s in range(2) for m in range(3)], [LABELS[m] for m in METHODS] * 2, rotation=45)
        axis.set_title(f"{label}: seeds (points) and median (line)\nleft: fault-free, right: fault-injected", fontsize=9)
        axis.set_ylabel("Fraction of reachable cells")

        axis = axes[1, column]
        rows = paired[paired.metric == metric].reset_index(drop=True)
        names = []
        for position, row in rows.iterrows():
            seeds_of = per_seed[(per_seed.metric == metric) & (per_seed.comparison == row.comparison) & (per_seed.fixed == row.fixed)]
            jitter = np.linspace(-0.2, 0.2, len(seeds_of)) if len(seeds_of) > 1 else np.zeros(len(seeds_of))
            axis.scatter(seeds_of.difference, position + jitter, s=10, color="#999999")
            if not np.isnan(row.ci_low):
                axis.errorbar(
                    row["mean"], position, xerr=[[row["mean"] - row.ci_low], [row.ci_high - row["mean"]]],
                    color="black", marker="D", markersize=4, capsize=3, linewidth=1.5,
                )
            if row.comparison.startswith("beacon_minus_"):
                other = LABELS[row.comparison.removeprefix("beacon_minus_")]
                names.append(f"BEACON - {other}, {row.fixed.replace('_', '-')} (n={row.n})")
            else:
                names.append(f"Fault-free - injected, {LABELS[row.fixed]} (n={row.n})")
        axis.axvline(0, color="#555555", linewidth=0.8)
        axis.set_yticks(range(len(names)), names if column == 0 else [""] * len(names))
        axis.invert_yaxis()
        axis.set_xlabel(f"Paired difference in {label}")
        axis.set_title("Per seed (grey), mean and bootstrap 95% interval (black)", fontsize=9)
    figure.suptitle(f"LiFSI pool, {bins}x{bins} grid, {seeds} seeds, 40 attempts", y=1.0)
    figure.tight_layout()
    save(figure, output, "figure2_final_aurc_paired")


def operations_figure(campaigns, budget: int, seeds: int, output: Path) -> None:
    figure, axes = plt.subplots(1, 3, figsize=(12, 3.8))
    order = [(s, m) for s in SCENARIOS for m in METHODS]
    names = [f"{LABELS[m]}\n{'free' if s == 'fault_free' else 'faults'}" for s, m in order]
    groups = [campaigns[(campaigns.scenario == s) & (campaigns.method == m) & campaigns.evaluable] for s, m in order]
    x = np.arange(len(order))
    bottom = np.zeros(len(order))
    for column, label, color, hatch in OUTCOMES:
        heights = np.array([g[column].mean() if len(g) else 0 for g in groups], dtype=float)
        axes[0].bar(x, heights, bottom=bottom, color=color, hatch=hatch, edgecolor="white", label=label)
        bottom += heights
    unused = np.where([len(g) > 0 for g in groups], budget - bottom, 0)
    axes[0].bar(x, unused, bottom=bottom, color="#dddddd", edgecolor="white", label="Budget not used")
    axes[0].set_ylabel("Mean attempts per campaign")
    axes[0].set_title("Attempt outcomes", fontsize=9)
    axes[0].legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2)

    for offset, (column, label, color) in enumerate(
        [("retries", "Retries", "#999999"), ("successful_retries", "Successful retries", "#009E73"),
         ("exhausted_candidates", "Exhausted candidates", "#CC79A7")]
    ):
        axes[1].bar(x + (offset - 1) * 0.27, [g[column].mean() if len(g) else 0 for g in groups], width=0.26, color=color, label=label)
    axes[1].set_ylabel("Mean count per campaign")
    axes[1].set_title("Retry policy outcomes", fontsize=9)
    axes[1].legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2)

    statuses = sorted(campaigns.status.unique())
    palette = ["#0072B2", "#56B4E9", "#D55E00", "#E69F00", "#CC79A7", "#000000"]
    bottom = np.zeros(len(order))
    for status, color in zip(statuses, palette):
        heights = np.array([((campaigns.scenario == s) & (campaigns.method == m) & (campaigns.status == status)).sum() for s, m in order])
        axes[2].bar(x, heights, bottom=bottom, color=color, edgecolor="white", label=status.replace("_", " "))
        bottom += heights
    axes[2].set_ylabel("Number of campaigns")
    axes[2].set_title("Termination status", fontsize=9)
    axes[2].legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=1)
    for axis in axes:
        axis.set_xticks(x, names, fontsize=7)
        axis.grid(axis="x", visible=False)
    figure.suptitle(f"Operational outcomes, {seeds} seeds per method and condition, budget {budget} attempts", y=1.02)
    figure.tight_layout()
    save(figure, output, "figure3_operations")


def property_space_figure(attempts, campaigns, bins: int, seed: int, output: Path) -> None:
    reference = lifsi_smoke.load_reference()
    values = lifsi_smoke.to_log_outcomes(reference[lifsi_smoke.OUTCOMES].to_numpy(dtype=float))
    position = {int(i): values[row] for row, i in enumerate(reference[lifsi_smoke.ID])}
    lower, upper = values.min(axis=0), values.max(axis=0)
    figure, axes = plt.subplots(2, 3, figsize=(10.5, 7), sharex=True, sharey=True)
    for row_index, scenario in enumerate(SCENARIOS):
        for column, method in enumerate(METHODS):
            axis = axes[row_index, column]
            axis.grid(False)
            for edge in np.linspace(lower[0], upper[0], bins + 1):
                axis.axvline(edge, color="#e4e4e4", linewidth=0.6, zorder=0)
            for edge in np.linspace(lower[1], upper[1], bins + 1):
                axis.axhline(edge, color="#e4e4e4", linewidth=0.6, zorder=0)
            axis.scatter(values[:, 0], values[:, 1], s=9, color="#bdbdbd", label="Pool (208)")
            chosen = attempts[(attempts.seed == seed) & (attempts.scenario == scenario) & (attempts.method == method)]
            for phase, marker, color, label in [("initial", "s", "#E69F00", "Accepted, initial"), ("planner", "o", "#0072B2", "Accepted, sequential")]:
                ids = chosen[(chosen.phase == phase) & (chosen.state == "ACCEPTED")].candidate_id
                points = np.array([position[int(i)] for i in ids]).reshape(-1, 2)
                axis.scatter(points[:, 0], points[:, 1], s=24, marker=marker, color=color, edgecolor="black", linewidth=0.4, label=label)
            match = campaigns[(campaigns.seed == seed) & (campaigns.scenario == scenario) & (campaigns.method == method)]
            final = match[f"final_{bins}"].iloc[0] if len(match) else np.nan
            axis.set_title(f"{LABELS[method]}, {TITLES[scenario]}\nR(40) = {final:.3f}", fontsize=9)
    for axis in axes[1]:
        axis.set_xlabel("log10 ionic conductivity (mS/cm)")
    for axis in axes[:, 0]:
        axis.set_ylabel("log10 viscosity (mPa·s)")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    figure.legend(handles, labels, frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.03))
    figure.suptitle(f"Accepted candidates in the MD reference property space, seed {seed} (fixed in advance), {bins}x{bins} grid")
    figure.tight_layout()
    save(figure, output, "figure4_property_space")


def accepted_count_figure(by_accepted, bins: int, checkpoint: int, seeds: int, output: Path) -> None:
    figure, axes = plt.subplots(2, 2, figsize=(9, 5.6), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    for column, scenario in enumerate(SCENARIOS):
        table = by_accepted[(by_accepted.scenario == scenario) & (by_accepted.bins == bins)]
        band_plot(axes[0, column], table, "accepted_count")
        for method in METHODS:
            counts = table[table.method == method].groupby("accepted_count").seed.nunique()
            axes[1, column].plot(counts.index, counts.values, color=COLORS[method], linestyle=LINES[method], linewidth=1.5)
        for axis in axes[:, column]:
            axis.axvline(checkpoint, color="#999999", linewidth=0.8)
        axes[0, column].set_title(TITLES[scenario], fontsize=9)
        axes[0, column].set_ylim(0, 1)
        axes[1, column].set_ylim(0, seeds + 1)
        axes[1, column].set_xlabel("Accepted observations")
    axes[0, 0].set_ylabel(f"Reachability, {bins}x{bins} (fraction)")
    axes[1, 0].set_ylabel("Seeds included")
    axes[0, 0].legend(frameon=False, loc="upper left")
    figure.suptitle(f"Secondary analysis against accepted observations ({seeds} seeds); line at {checkpoint}")
    figure.tight_layout()
    save(figure, output, "figureS2_accepted_count")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    protocol = load_protocol(arguments.protocol)
    overview = json.loads((arguments.analysis / "overview.json").read_text(encoding="utf-8"))
    seeds = len(overview["seeds"])
    representative = protocol["representative_seed"] if protocol["representative_seed"] in overview["seeds"] else overview["seeds"][0]
    arguments.output.mkdir(parents=True, exist_ok=True)

    def table(name):
        return pd.read_csv(arguments.analysis / f"{name}.csv", na_values=["missing", "not applicable"])

    campaigns, trajectories = table("campaigns"), table("trajectories")
    primary = protocol["primary_bins"]
    trajectories_figure(trajectories, primary, seeds, protocol, arguments.output, "figure1_reachability_attempts")
    comparison_figure(campaigns, table("paired"), table("paired_per_seed"), primary, seeds, arguments.output)
    operations_figure(campaigns, protocol["attempt_budget"], seeds, arguments.output)
    property_space_figure(table("attempts"), campaigns, primary, representative, arguments.output)
    for bins in protocol["sensitivity_bins"]:
        trajectories_figure(trajectories, bins, seeds, protocol, arguments.output, f"figureS1_reachability_{bins}x{bins}")
    accepted_count_figure(table("by_accepted_count"), primary, protocol["accepted_checkpoint"], seeds, arguments.output)
    print(f"figures written to {arguments.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
