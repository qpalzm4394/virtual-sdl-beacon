# OEDB and Environment Audit (Phase 0, 2026-12-04)

> **[Public Snapshot Note]** This document belongs to a public research snapshot of the internal research repository (see [SOURCE_SNAPSHOT.md](../SOURCE_SNAPSHOT.md)). Its scientific content is unchanged and this note is the only insertion. Paths cited in the document refer to the internal repository; artifacts not listed here as included are withheld, and the full inventory is in SOURCE_SNAPSHOT.md, Sections 3 and 5. Not included: the raw OEDB file data/raw/OEDB Computational Dataset.csv, the reference PDFs, results/audit/excluded_candidates.csv and the other audit outputs except oedb_audit.json (included; aggregate statistics only), the internal files under results/phase1/ (the lock file is included as requirements-phase1.lock.txt in the repository root), and agentic_log.md. The provenance and license statements in Section 1 are the researcher-provided records of 2026-12-04; the exact public version of the local file remains unidentified. Data acquisition for this snapshot is described in docs/data_acquisition.md.

All statistics below use the full reference outcomes. **They must not feed any planner** (features, scaling, GP fitting or acquisition).

Reproduce:

```
conda run -n virtual_sdl python scripts/audit/audit_env.py
conda run -n virtual_sdl python scripts/audit/audit_oedb.py
conda run -n virtual_sdl python scripts/audit/check_oedb_figure4.py
conda run -n virtual_sdl python scripts/audit/inspect_outliers.py
conda run -n virtual_sdl python -m pytest tests/audit -q -p no:cacheprovider
```

## 1. File and provenance

| Item | Value |
|---|---|
| File | `data/raw/OEDB Computational Dataset.csv`, 992,364 bytes, UTF-8 with BOM |
| SHA-256 | `bd3377b5b1d68d03246414cca72564ebf10bb27d89261b0c47cfaf3559dce780` |
| Source | Researcher states it was downloaded from https://oedb.jp (not independently verified; download date and database version unrecorded, file timestamp 2026-12-04) |
| Shape | 5616 rows, 20 columns |
| Deterministic audit output | `results/audit/oedb_audit.json`, SHA-256 prefix `15ce1692`, identical on two consecutive runs |

The raw file hash was unchanged after the audit.

### License and version (information provided by the researcher, 2026-12-04)

The following was checked by the researcher at https://oedb.jp/about and reported to the agent. The agent did not access the site.

| Item | Reported value |
|---|---|
| OEDB site data license | CC BY 4.0, with citation of the original paper |
| Displayed data version | v2026-05-11 |

- **Whether the local CSV is version v2026-05-11 is unverified.** The CSV has no version field; the matching row count (5616) does not identify a version.
- The site data license is distinct from the article license (CC BY-NC-ND 4.0, OEDB paper p. 9) and from any license of a NIMS repository record; no NIMS repository terms were checked.
- Raw data, paper PDFs and extracted text stay excluded from Git.

### Reference PDF hashes (SHA-256)

| File | Hash |
|---|---|
| BEACON main | `552b33f3e5f6df17233e7580a538a682b72285d0f15c51598b2db35c4a71b665` |
| BEACON_supplementary.pdf | `58ee0fd3442cc813d17b20f8a9bbea7e8fd46c50dd530e2e7dbddb8a7bc808bd` |
| OEDB paper | `5d63bf1302914d7c922f56d28a8e0366a6f1bce4dc5cb8d7dc97b4024597b429` |
| Joule preview | `a1e517a79d0e3a99750bc90e793659f3add823eade2b2f062c8a6e1a1ab0609a` |

## 2. Columns

| Column | Type | Missing | Unit and meaning check | Planner input |
|---|---|---|---|---|
| ID | int | 0 | row identifier | identifier only |
| exp-ID | str | 5216 | 400 distinct values, Li rows only; **not defined in the paper** | no |
| Cation, Anion, Solvent | str | 0 | 3 / 9 / 26 levels, match paper pp. 6-7 | yes |
| Concentration (mol/kg) | float | 0 | molality, 8 levels, matches paper | yes |
| Ionic Conductivity (mS/cm) | float | 21 | header unit matches Fig. 3-4 | outcome |
| Viscosity (mPa.s) | float | 0 | header unit matches Fig. 3-4 | outcome |
| Cation's / Anion's / Solvent's Diffusivity (m2/s) | float | 5 / 6 / 0 | MD results | **no** |
| Coordination (two columns) | float | 0 | MD structure results | **no** |
| Density (g/cm3) | float | 0 | MD result | **no** |
| Anion SMILES, Solvent SMILES | str | 0 | identity, known a priori | allowed |
| Anion / Solvent PubChem CID | int | 0 | identifiers | identifier only |
| x, y | float | 0 | undocumented; **presumed** t-SNE coordinates of MD structure descriptors (Fig. 3) | **no** |

Temperature has no column; the paper states 298 K. No uncertainty or convergence column exists. No mixed solvents (no disconnected SMILES; one SMILES per solvent name; 26 distinct). BC SMILES carries stereochemistry.

## 3. Quality

| Check | Result |
|---|---|
| Full factorial 3 x 9 x 26 x 8 | 5616, all present |
| Duplicate IDs / compositions / rows | 0 / 0 / 0 |
| Conflicting values for one composition (by names and by structure) | none (no composition repeats) |
| Infinite, zero or negative outcomes | none |
| Rows with both outcomes valid | 5595 |
| Excluded | 21, all missing conductivity; listed with reasons in `results/audit/excluded_candidates.csv` |

Missing conductivity by group: Na 10, K 6, Li 5; TFA 10, OTf 4, BF4 3, ClO4 3, PF6 1; DMC 5, EMC 4, EA 3, EP 3, others 6; mostly at or below 1.5 mol/kg (16 of 21). **Selection bias [Interpretation]:** missingness is concentrated in particular anion-solvent combinations, plausibly weakly conducting ones; the cause is not recorded. LiFSI, LiTFSI and LiPF6 subsets have no missing outcomes.

## 4. Correlation correctness and literature comparison (LiFSI)

Two separate questions.

**Computation correctness (tests in `tests/audit/`):** the pipeline Pearson function returns 0.8 for a hand-calculated example; on the current CSV it agrees with `statistics.correlation` applied to rows read by the standard-library CSV reader (tolerance 1e-12); for the audited file hash the value rounds to -0.21 (tolerance 0.005).

**Literature comparison (`scripts/audit/check_oedb_figure4.py`): status UNRESOLVED.** The paper value is not a test expectation for the current data.

| Variant | Role | n | Pearson(conductivity, viscosity) | Mean absolute gap over 15 pairs |
|---|---|---|---|---|
| Paper Fig. 4 | reference | not stated | -0.42 | - |
| All LiFSI rows | literature comparison | 208 | -0.210 | 0.175 |
| Rows inside the Fig. 4 axis limits (removes the 8 SN rows) | post hoc diagnostic | 200 | -0.414 | 0.044 |

Eight LiFSI rows have viscosity above 80 mPa.s (147-449), **all in succinonitrile (SN)**, with conductivity 0.008-0.049 mS/cm. The post hoc exclusion brings many values closer to the figure but smaller gaps remain (for example CN_solvent-CN_anion -0.80 vs -0.90). It does not establish how the figure was produced. Database version and figure filtering conditions are unconfirmed. **No rows are removed from the candidate pool.**

[Unverified, general knowledge] Pure SN is not a liquid at 298 K, and EC also melts above 298 K; the physical meaning of such entries should be checked.

## 5. Subset comparison (valid candidates)

| Subset | n | Solvents | Anions | 40 / n | Pearson linear | Pearson log10 | Spearman | PC1 share (log10) |
|---|---|---|---|---|---|---|---|---|
| LiFSI | 208 | 26 | 1 | 19.2% | -0.21 | -0.85 | -0.85 | 0.92 |
| LiTFSI | 208 | 26 | 1 | 19.2% | -0.25 | -0.87 | -0.89 | 0.93 |
| LiFSI+LiTFSI | 416 | 26 | 2 | 9.6% | -0.22 | -0.86 | -0.87 | 0.93 |
| +LiPF6 | 624 | 26 | 3 | 6.4% | -0.21 | -0.85 | -0.85 | 0.92 |
| Li, all anions | 1867 | 26 | 9 | 2.1% | -0.19 | -0.61 | -0.60 | 0.80 |
| All | 5595 | 26 | 9 | 0.7% | -0.19 | -0.48 | -0.47 | 0.74 |

Each subset has 8 molality levels. All outcomes are positive, so log10 is defined.

| Subset | Conductivity min / median / max (mS/cm) | Viscosity min / median / max (mPa.s) |
|---|---|---|
| LiFSI | 0.0083 / 1.36 / 66.0 | 0.24 / 14.7 / 449 |
| LiTFSI | 0.0087 / 1.14 / 89.0 | 0.35 / 15.5 / 347 |
| LiFSI+LiTFSI | 0.0083 / 1.27 / 89.0 | 0.24 / 15.2 / 449 |
| +LiPF6 | 0.0083 / 1.52 / 126 | 0.24 / 13.7 / 449 |
| Li, all anions | 0.0015 / 0.99 / 126 | 0.18 / 10.5 / 449 |

Linear outcomes are strongly skewed (skew 3-6); after log10 the absolute skew is below 0.5.

### Behavior grids (equal width between reference min and max)

Entries: occupied cells / expected coverage of 40 uniform draws without replacement (analytic property of the pool, not a benchmark run).

| Subset | log10 5x5 | log10 8x8 | log10 10x10 | linear 10x10 |
|---|---|---|---|---|
| LiFSI | 14 / 0.68 | 29 / 0.60 | 37 / 0.56 | 17 / 0.44 |
| LiTFSI | 13 / 0.79 | 30 / 0.56 | 40 / 0.53 | 14 / 0.47 |
| LiFSI+LiTFSI | 13 / 0.74 | 31 / 0.53 | 42 / 0.48 | 18 / 0.38 |
| +LiPF6 | 14 / 0.71 | 31 / 0.53 | 44 / 0.47 | 18 / 0.36 |
| Li, all anions | 21 / 0.52 | 45 / 0.39 | 65 / 0.33 | 18 / 0.31 |

For LiFSI, singleton cells are 3 (5x5), 5 (8x8), 8 (10x10). The ceiling at 40 evaluations is 1.0 except where occupied cells exceed 40.

### Structure for surrogate modeling

In-sample R2 of additive least-squares effects on log10 outcomes (LiFSI):

| Factors | Conductivity | Viscosity |
|---|---|---|
| molality only | 0.13 | 0.30 |
| solvent only | 0.78 | 0.67 |
| solvent + molality | 0.91 | 0.97 |

This uses all levels and says nothing about unseen solvents. **GP learning and generalization were not tested** (GP code is out of Phase 0 scope). In LiFSI+LiTFSI, adding anion raises R2 by about 0.006 (conductivity) and below 0.001 (viscosity).

Viscosity rises between adjacent molalities in 92% of LiFSI steps; conductivity in 28%. Pooled residual SD around per-series quadratics (log10): conductivity 0.17, viscosity 0.055. **This mixes model approximation error with MD uncertainty and is not an observation-noise estimate.** Adjacent-molality conductivity jumps above 0.5 decade occur 10 times in LiFSI and 334 times overall, which indicates rough or noisy conductivity values.

### Scale fixed from 10 random candidates (5000 draws, LiFSI)

| Quantity | 2.5% / 50% / 97.5% |
|---|---|
| initial SD / pool SD, log10 conductivity | 0.55 / 0.97 / 1.41 |
| initial SD / pool SD, log10 viscosity | 0.54 / 0.96 / 1.44 |
| relative axis weight versus pool-SD scaling | 0.67 / 1.00 / 1.47 |

No draw had zero SD; the smallest were 0.18 and 0.13 log10 units. Pool SDs are 0.80 and 0.59.

### Exact joint-sampling linear algebra cost

Median of 3 dense Cholesky factorizations plus one sample, NumPy on CPU:

| n | seconds | matrix MB |
|---|---|---|
| 208 | 0.0003 | 0.35 |
| 416 | 0.0013-0.0015 | 1.4 |
| 624 | 0.007-0.009 | 3.1 |

The first audit run also timed 1872 (0.038 s, 28 MB) and 5616 (0.45 s, 252 MB matrix, larger intermediates). The script is now limited to 624 candidates. These timings exclude GP fitting and BoTorch overhead.

## 6. Candidate pool (approved by the researcher)

**LiFSI, 208 candidates, inputs = solvent identity + molality, all rows kept.**

- Reasons: single well-defined salt that the OEDB paper analyzes (Fig. 4) and partly validates experimentally; both outcomes complete (no exclusion bias); smallest input representation; 26 solvents and 8 molalities; negligible sampling cost. The choice is not based on any method comparison.
- Costs: 40 attempts cover 19% of the pool, so random search is already moderately effective; about 1.5 observations per solvent; unresolved Fig. 4 discrepancy; SN rows stretch the viscosity range.
- Alternative: LiFSI+LiTFSI (416). Budget share halves and adds anion diversity, but occupied log10 cells barely increase (29 to 31 at 8x8) and the representation gains a dimension.

### Novelty search on this pool

- For: log10 outcomes span 3.3-3.9 decades with solvent-dependent off-trend regions and sparse tails; strong solvent structure may be learnable.
- Against: the log10 space is close to one-dimensional (PC1 92%); unseen solvents are poorly predictable under categorical inputs; rare cells (SN tail) may only be found once SN is sampled. The correlation alone is not a reason to reject the pool. *(Phase 5 note: PC1 explained variance ratio 0.92, as reported by this Phase 0 audit, indicates strong outcome correlation; it is not an estimate of intrinsic or physical dimension. The PCA preprocessing was not rechecked in Phase 5.)*

## 7. Gate 1: OEDB suitability - CONDITIONAL PASS

Pass: both outcomes available, complete in the recommended subset, no duplicates or conflicts, units consistent with the paper, low computational cost.
Resolved: site data license and citation requirement (researcher-provided, Sec. 1); candidate pool approved.
Remaining conditions: local file version and download date unverified; Fig. 4 difference unresolved and carried as a limitation; keep `exp-ID`, MD-derived columns and `x`, `y` out of planner inputs.

## 8. Environment

| Item | Value |
|---|---|
| Conda environment | `virtual_sdl` |
| Interpreter | `<anaconda>\envs\virtual_sdl\python.exe` |
| Python | 3.12.16 |
| OS / logical CPUs | Windows 11 (10.0.26100) / 28 |
| numpy / pandas / scipy | 2.5.5 / 3.1.2 / 1.18.1 |
| scikit-learn / matplotlib / pytest | 1.9.1 / 3.11.2 / 9.2.0 |
| torch, gpytorch, botorch, linear-operator | not installed |

Official requirements (`requirements.txt`, `pyproject.toml`): Python >= 3.10, torch >= 2.0, botorch >= 0.10, gpytorch >= 1.11, numpy, scipy, pandas; the paper used botorch 0.10.0. CPU is sufficient statically (`beacon/device.py` uses CUDA only if available). **Install and runtime compatibility are untested.**

### Dependency dry-run (Phase 1, approved; nothing installed)

Network access was limited to dependency checks against https://download.pytorch.org/whl/cpu and https://pypi.org/simple. The two indexes were never combined in one command, because pip gives no priority between `--index-url` and `--extra-index-url`.

1. torch versions queried on the PyTorch CPU index only; `torch==2.15.0+cpu` (cp312, win_amd64) dry-run with `--no-deps` gave the wheel URL and SHA-256. The index serves the file from `download-r2.pytorch.org`.
2. Full resolution on PyPI only, with torch as that direct URL with hash, `botorch>=0.10`, `gpytorch>=1.11`, and every installed package constrained to its current version. It succeeded.
3. The 17 selected files were written to a hash-pinned lock file and the exact install command was dry-run again.

| Package | Version | Source |
|---|---|---|
| torch | 2.15.0+cpu | download-r2.pytorch.org |
| botorch / gpytorch / linear_operator | 0.18.1 / 1.15.2 / 0.6.1 | files.pythonhosted.org |
| filelock / fsspec / Jinja2 / MarkupSafe | 4.3.2 / 2026.9.0 / 3.1.6 / 3.0.4 | files.pythonhosted.org |
| sympy / mpmath / networkx | 1.14.0 / 1.3.0 / 3.7 | files.pythonhosted.org |
| multipledispatch / ninja | 1.0.0 / 1.13.2 | files.pythonhosted.org |
| pyre-extensions / typing-inspect / mypy_extensions / typing_extensions | 0.0.32 / 0.9.0 / 1.2.0 / 4.16.0 | files.pythonhosted.org |

17 new packages; **no change to existing packages**. No GPU packages are selected on Windows (the CUDA requirements in the torch metadata are Linux-only). No optional experiment extras.

Files in `results/phase1/` (Git-ignored): `pip_freeze_before.txt`, `constraints_existing.txt`, `conda_list_before.txt`, `conda_explicit_before.txt`, `pip_dryrun_torch.json`, `pip_dryrun_full.json`, `pip_dryrun_lock.json`, `requirements_phase1.lock.txt` (SHA-256 prefix `ebd95299`), helper scripts, and a pip cache of about 138 MB containing the downloaded torch wheel.

These listings record the environment but do not guarantee exact restoration.

**Installed on 2026-12-04 (approval B)** and verified: `pip check` clean, only these 17 packages added, CPU torch, imports and minimal float64 checks pass (`docs/agentic_log.md`). An identical copy of the lock file is kept as `requirements-phase1.lock.txt`; versions are in `environment.yml`. The table of installed versions at the top of this section describes the environment before installation.

Install command used (Git Bash, project root; the project's absolute path is written here as `$(pwd -W)`):

```
export TMP="$(pwd -W)/results/phase1/pip-tmp" TEMP="$(pwd -W)/results/phase1/pip-tmp"
conda run -n virtual_sdl python -m pip --isolated --cache-dir results/phase1/pip-cache install --require-hashes --no-deps --only-binary=:all: --index-url https://pypi.org/simple -r results/phase1/requirements_phase1.lock.txt
conda run -n virtual_sdl python -m pip check
conda run -n virtual_sdl python -m pip freeze --all
```

Recommendation: add to the existing `virtual_sdl` environment (dedicated to this project, additions only). Create a separate environment instead if `pip check` fails or any existing package would have to change.

Unverified until approval C: compatibility of official BEACON with botorch 0.18.1 (the paper used 0.10.0); GP numerical behavior. Hashes pin file identity, not safety; no vulnerability scan or source review of the packages was performed. License metadata is absent for Jinja2 and pyre-extensions in the report and was not checked elsewhere.

Avoid `pip install -e third_party/BEACON` because it writes into the official source tree; add the path at runtime instead.
