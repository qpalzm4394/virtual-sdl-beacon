# Data Acquisition and Reproduction Instructions

This file explains how to obtain the external inputs and how the project's commands are organized. It was written for the public snapshot from the internal records and from a **static reading** of the code. No code was executed, no package was installed and no data was retrieved while writing it.

Two labels are used throughout:

- **Verified (original environment):** recorded in the internal logs and documents as executed in the original research environment.
- **Static inspection:** read from the source files of this snapshot and not executed. Treat as expectations, not as verified behavior.

A clean external installation, other operating systems and execution of any command from this public copy are **not verified**.

## 1. Verified environment

| Item | Value |
|---|---|
| Operating system | Windows 11 (10.0.26100), 28 logical CPUs |
| Python | 3.12.16 (conda environment `virtual_sdl`) |
| Packages | torch 2.15.0+cpu, botorch 0.18.1, gpytorch 1.15.2, linear_operator 0.6.1, numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, scikit-learn 1.9.1, matplotlib 3.11.2, pytest 9.2.0 |
| Execution | CPU only; the benchmark runner reported 20 torch threads |
| Shell used | Git Bash and `conda run -n virtual_sdl python ...` |

`environment.yml` lists these versions. `requirements-phase1.lock.txt` is a **partial** hash-pinned lock: it pins the 17 packages that were added to the existing environment during the project (torch, botorch, gpytorch, linear_operator and their dependencies) by file hash. Other packages, such as numpy, pandas, scipy, matplotlib, scikit-learn and pytest, are pinned by version only, and the base conda packages are not pinned. The lock therefore does not guarantee exact restoration of the environment (`docs/data_audit.md`, Section 8).

How the environment was built (verified in the original environment, with network access approved at the time): the 17 packages were added to an existing environment with an isolated, hash-checked `pip install --require-hashes --no-deps --only-binary=:all:` run, followed by `pip check`; the full command is in `docs/data_audit.md`, Section 8. Creating the environment from `environment.yml` with `conda env create -f environment.yml` is **not verified**.

## 2. Official BEACON code

The project imports the unmodified official BEACON package.

| Item | Value |
|---|---|
| Repository | https://github.com/PaulsonLab/BEACON |
| Exact commit | `df4578f2518cc1da0d5eda627b26b96439d5b9af` |
| Required location | `third_party/BEACON/` in the repository root |

Static inspection:

- `scripts/phase1/official_beacon.py` sets the location to `<root>/third_party/BEACON` and adds it to `sys.path` at import. It sets `sys.dont_write_bytecode`, so imports do not write bytecode into it.
- The code runs `git -C third_party/BEACON rev-parse HEAD` and records the result, so the location must be a Git checkout, not an unpacked archive. The benchmark runner additionally requires that clone to have no uncommitted changes.
- Do not install it with `pip install -e third_party/BEACON`; it would write into the official source tree (`docs/data_audit.md`, Section 8).

Expected steps (the commit and location are documented; **this exact command sequence was not run from this snapshot**):

```
git clone https://github.com/PaulsonLab/BEACON.git third_party/BEACON
git -C third_party/BEACON checkout df4578f2518cc1da0d5eda627b26b96439d5b9af
```

The BEACON paper names a Zenodo archive (https://doi.org/10.5281/zenodo.20435036). Its contents and their correspondence to this commit have not been verified; do not substitute it for the commit without checking.

### Can Random Search run without the BEACON clone?

By static inspection, **no**. Although Random Search itself calls no GP code, the command line cannot be imported without the clone:

- `virtual_sdl/cli.py` and `virtual_sdl/pool.py` import `lifsi_smoke`.
- `scripts/phase1/lifsi_smoke.py` imports `electrolyte_gp`.
- `scripts/phase1/electrolyte_gp.py` imports `beacon.algorithms` and `beacon.models` at module level, together with BoTorch and GPyTorch.
- `virtual_sdl/evaluation.py` imports `beacon.metrics`, which the evaluator uses for reachability.

Without the clone these imports are expected to fail before any campaign starts. This was not executed.

## 3. OEDB data

The data are **not included** in this repository (`THIRD_PARTY_NOTICES.md`).

1. Download the computational dataset CSV from the Open Electrolyte Database, https://oedb.jp. The data license stated on the website is CC BY 4.0; cite the OEDB paper (DOI 10.1038/s41524-026-02093-y). The OEDB article's separate license, CC BY-NC-ND 4.0, is not the database license.
2. Place the file at exactly `data/raw/OEDB Computational Dataset.csv` (the name contains spaces).
3. Check it against the audited file:

| Item | Expected value (`docs/data_audit.md`, Section 1) |
|---|---|
| SHA-256 | `bd3377b5b1d68d03246414cca72564ebf10bb27d89261b0c47cfaf3559dce780` |
| Size | 992,364 bytes |
| Shape | 5,616 rows, 20 columns; UTF-8 with BOM |

```
sha256sum "data/raw/OEDB Computational Dataset.csv"
```

The database version displayed on the website when the researcher checked it was v2026-05-11. The researcher reports downloading the file from OEDB, the download date was not recorded, and the CSV carries no version field. The match between the local file and that version is unverified.

**If a new download has a different SHA-256, the original benchmark cannot be claimed to have been exactly reproduced** with it. Do not accept it automatically. A different file is a different dataset version that needs its own audit: the pool of 208 candidates, the outcome values, the grid bounds and every number in the report depend on the exact values. Record the new hash, the download date and the displayed database version, and report results obtained with it as a new, separate study.

## 4. Data processing

By static inspection, the processed files are generated by the code and need no manual step:

- `lifsi_smoke.prepare_lifsi_files()` reads the raw CSV, keeps the rows with cation `Li` and anion `FSI` sorted by ID, checks that there are exactly 208 rows with finite positive outcomes, and writes two files:
  - `data/processed/lifsi_candidates.csv`: ID, solvent and molality (the only planner inputs).
  - `data/processed/lifsi_reference.csv`: ID and the two reference outcomes, read only by the virtual laboratory and the evaluator.
- `python -m virtual_sdl run` calls it (`virtual_sdl/cli.py`, line 79) and so does `python -m virtual_sdl benchmark` (`virtual_sdl/benchmark.py`, line 87), as do the tests that need the files. Calling `python scripts/phase1/lifsi_smoke.py` also runs it, but that script also executes a development smoke test; it is not needed.
- In the call sites searched, the `evaluate` and `analyze` commands do not call it. They read the processed files, so run a `run` or `benchmark` command first, or make sure the files exist.

The `data/` directory is ignored by `.gitignore`. The processed reference file contains the outcomes of every candidate and must not be given to a planner.

## 5. Commands

The command forms below are those of the project documents (`docs/virtual_sdl.md`, Section 6; `docs/benchmark_protocol.md`, Section 8). Run them from the repository root, after the steps above. The original paths used `results/phase2/` and `results/phase4/`. **For local runs use new output directories** such as `results/reproduction/...`. The runner never overwrites an existing campaign directory, and `results/phase4/analysis` and `results/phase4/figures` already contain published files. `results/reproduction/` is ignored by `.gitignore`.

Static inspection of the code (not executed here) shows that the campaign and benchmark commands record `git rev-parse HEAD` and `git status --porcelain` of the project, so the repository must be a Git repository with at least one commit. For benchmark seeds the runner refuses to start unless both the project tree and the BEACON clone are clean.

**Representative single campaign** (verified in the original environment with development seed 100 and an output under `results/phase2/`; the output path below differs and is not verified):

```
conda run -n virtual_sdl python -m virtual_sdl run --method beacon --seed 100 --initial 10 --budget 40 --output results/reproduction/beacon-s100
```

`--method` is `random`, `maxvar` or `beacon`. Fault injection is enabled with `--response-failure-rate 0.1 --invalid-observation-rate 0.1` (static inspection of `cli.py`).

**Evaluation** of a finished campaign:

```
conda run -n virtual_sdl python -m virtual_sdl evaluate --campaign results/reproduction/beacon-s100
```

**Benchmark** (frozen protocol `configs/benchmark.json`; all outputs under a new directory):

```
conda run -n virtual_sdl python -m virtual_sdl benchmark --protocol configs/benchmark.json --seeds 0-4  --output results/reproduction/benchmark
conda run -n virtual_sdl python -m virtual_sdl benchmark --protocol configs/benchmark.json --seeds 5-19 --output results/reproduction/benchmark
conda run -n virtual_sdl python -m virtual_sdl analyze   --protocol configs/benchmark.json --seeds 0-19 --campaigns results/reproduction/benchmark --output results/reproduction/analysis
conda run -n virtual_sdl python scripts/phase4/verify_benchmark.py --protocol configs/benchmark.json --campaigns results/reproduction/benchmark --analysis results/reproduction/analysis --seeds 0-19 --output results/reproduction/verification
conda run -n virtual_sdl python scripts/phase4/make_figures.py --protocol configs/benchmark.json --analysis results/reproduction/analysis --output results/reproduction/figures
```

In the original environment the 120 campaigns ran in about 402 s wall time, analysis in about 8 s, verification in about 29 s and figures in about 6 s (`docs/benchmark_results.md`, Section 9). Those commands, with `results/phase4/` outputs, are the ones that were verified there. Whether `verify_benchmark.py` accepts a different commit or output location was not checked.

What can be compared after a local run:

- The configuration hash recorded by the original run is `c7dee88303284d6193981f0e1c9ba48fe3677fe783868a1853aef475c857576f`, and `configs/benchmark.json` in this snapshot has that SHA-256. It is a byte hash and can change if Git converts line endings at checkout.
- The source hash recorded by the original run is `4b2fb33c765962d5b1045ebf2b29e92e4021ba1c27e8f561a0c21e3908119a74`. The same algorithm (`virtual_sdl/environment.py`, `source_sha256`) applied to the files of this snapshot gives the same value (see `SOURCE_SNAPSHOT.md`). That statement concerns the files, not a run of the code from this snapshot.
- The original campaigns ran at project commit `cad1421c894aa6ed61a331283e40572e97b25ec9`. A new repository has a different commit, which the new histories will record.
- Re-running the six seed-0 campaigns gave identical decisions **in the original environment**. Identical results in another environment are not claimed.

## 6. Tests

Results recorded in the internal logs (verified in the original environment, Phase 4):

| Scope | Result | Log |
|---|---|---|
| Operational acceptance tests | 193 passed, 3 warnings | `results/phase4/pytest_operating.log` (withheld) |
| Full suite | 219 passed, **2 failed**, 5,869 warnings | `results/phase4/pytest_all.log` (included) |

The command recorded at the end of the full-suite log:

```
conda run -n virtual_sdl python -B -X utf8 -W always -m pytest -v -rsfE --tb=short -p no:cacheprovider --basetemp results/phase4/pytest_all
```

For a local run replace the `--basetemp` directory with a new one (for example `results/reproduction/pytest_all`).

The exact command that produced the 193 operational acceptance results could not be readily identified and is **not verified**. `docs/virtual_sdl.md`, Section 6, describes the operating scope as the audit tests, `tests/phase1/test_lifsi_smoke.py` and `tests/phase2`, and notes that the current operating tests also include `tests/phase3` and `tests/phase4`. A selection built from that description, for example `pytest tests/audit tests/phase1/test_lifsi_smoke.py tests/phase2 tests/phase3 tests/phase4`, is a reconstruction and is not confirmed to give 193.

**Two known failures.** In the synthetic official-code tests, `tests/phase1/test_beacon_synthetic.py::test_identical_inputs_receive_the_same_sample[3]` and `[10]` fail (largest differences 3.95e-4 and 3.82e-4 against bounds of 2.31e-4 and 2.04e-4). Jitter in the official exact sampler for duplicate inputs is a documented contributing factor; the complete cause was not established ([beacon_deviations.md](beacon_deviations.md), Sections 9-10; [technical_report.md](technical_report.md), Section 6.1). The test and its tolerance were left unchanged, and the source-suitability gate is a CONDITIONAL PASS. Any other failure on a new installation should be treated as unexplained.

The tests need the raw OEDB file in `data/raw/`, the BEACON clone and the installed packages. Whether any test depends on a file that is not included in this snapshot was not checked.

## 7. Summary of verification status

| Statement | Status |
|---|---|
| Original benchmark, analysis, verification and tests in the original Windows environment | verified (internal logs; a subset is included) |
| Hash of the raw CSV, configuration and source files | recorded; the configuration and source hashes were re-checked on the snapshot files |
| Environment creation from `environment.yml` or the lock file on a clean machine | **not verified** |
| Cloning BEACON and running the commands above from this public copy | **not verified** |
| Other operating systems, GPU, other package versions | **not verified** |
| Newly downloaded OEDB data equal to the audited file | **unknown until the hash is compared** |
