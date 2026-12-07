# BEACON: Code Audit and Deviations

> **[Public Snapshot Note]** This document belongs to a public research snapshot of the internal research repository (see [SOURCE_SNAPSHOT.md](../SOURCE_SNAPSHOT.md)). Its scientific content is unchanged and this note is the only insertion. Paths cited in the document refer to the internal repository; artifacts not listed here as included are withheld, and the full inventory is in SOURCE_SNAPSHOT.md, Sections 3 and 5. The official BEACON clone (third_party/BEACON/) is not included; it must be obtained from the official repository at the commit named in this document (see docs/data_acquisition.md). The Phase 1 logs under results/phase1/, RESEARCH_PLAN.md and agentic_log.md are withheld.

Static review only. The official code was neither executed, imported nor modified. (Applies to Sections 1-7 as written in Phase 0; execution results are in Section 10 onward. The official source was not modified.)

## 1. Repository

| Item | Value |
|---|---|
| Path / remote | `third_party/BEACON/`, https://github.com/PaulsonLab/BEACON.git |
| Commit | `df4578f2518cc1da0d5eda627b26b96439d5b9af` (2026-10-11) |
| Tags | `v1.0.0` (`5374b790`, 2026-05-26, code as published), `v2.0.0` (refactor) |
| License | MIT, Copyright (c) 2026 PaulsonLab |
| Zenodo archive 10.5281/zenodo.20435036 | not accessed; correspondence to a tag **unverified** |
| Working tree | clean after audit |

Structure: package `beacon/` (acquisition, algorithms, models, thompson_sampling, metrics, runner, cli, device, optimization, paper, problems/), `experiments/`, `examples/`, `tests/`, `figures/`, `data/materials/`, `results/`, `models/`. It is an importable package, not only scripts. `data/materials/` includes a pickle file that must not be loaded without need.

## 2. Implementation as coded (v2.0.0)

| Topic | Behavior | Location |
|---|---|---|
| Surrogate | one `SingleTaskGP` per output in `ModelListGP`, constant mean, `Standardize(m=1)` | `models.py:99-162` |
| Kernels | rbf (ARD), matern (5/2, Gamma priors, ARD), tanimoto; no categorical | `models.py:67-78` |
| Likelihood | gamma (noise >= 1e-4), plain, noiseless | `models.py:81-96` |
| Fit failure | warns and continues with current hyperparameters | `models.py:124-142` |
| Discrete sampling | `exact`: `sub.posterior(candidates).rsample` per output; `rff`: pathwise; `auto`: exact up to 6000 candidates | `acquisition.py:87-164` |
| Latent vs noisy | posterior is called without observation noise, so the sample is of the latent function (static reading; confirm by test, including any approximate solver used at larger n) | `acquisition.py:132` |
| Archive | `posterior_mean` (default) or `observed` | `algorithms.py:71-73, 201-205` |
| Novelty | **sum** of Euclidean distances to k nearest, k clipped to archive size | `acquisition.py:28-53` |
| Distance scale | raw outcome units; no scaling | `acquisition.py:50` |
| Selection | argmax over `available` mask; ties go to the first index; error when exhausted | `algorithms.py:235-239` |
| Reachability | `GridPartition` from full-data min/max; normalized by cells occupied by the full dataset | `metrics.py:99-125, 211-216`; `datasets.py:162-187` |
| Input scaling | min-max over the whole candidate set (inputs only) | `problems/base.py:160-165` |
| Initial design | `np.random.RandomState(seed).choice` without replacement | `problems/base.py:154-157` |
| Loop | discrete observations are noise-free lookups; optional early stop when reachability reaches 1 | `runner.py:106-131` |
| Baselines | **MaxVar and random search are not part of the package**; only saved results exist | `experiments/README.md:168-169` |

## 3. Information isolation

| Process | Uses full-pool outcomes? | Verdict |
|---|---|---|
| GP training | no: `targets[ids]` only (`runner.py:125-126`) | no leakage |
| Output scaling | no: `Standardize` on training data | no leakage |
| BEACON acquisition and selection | no | no leakage |
| Reachability | yes: bounds and denominator | evaluation only for BEACON |
| Early stopping | yes: the evaluator metric stops the loop (`runner.py:119`) | affects only stopping at full coverage; not adopted |
| UG-BEACON | yes: the guidance partition bounds come from full-data min/max (`datasets.py:175`, `oil_sorbent.py`) and steer selection | bounds enter decisions; relevant only if UG-BEACON is adopted |
| Input min-max | inputs only | legitimate for a known candidate library |

## 4. Differences: paper vs SI vs code (confirmed by reading)

| # | Paper / SI | Code | Location |
|---|---|---|---|
| 1 | eq. (6): mean over k | sum (same maximizer, stated in the docstring) | `acquisition.py:5-10` |
| 2 | eq. (6): denoised posterior-mean archive | material and oil presets use `archive="observed"` | `datasets.py:26-34`, `oil_sorbent.py` |
| 3 | same | paper-era `v1.0.0` joint-gas script passes raw `train_y` as the archive | `v1.0.0:experiments/discrete/multi-outcome/joint-gas-beacon.py` |
| 4 | SI Sec. 2.1: Matern 5/2 for MOF studies | joint-gas uses RBF ARD (both `v1.0.0` and `datasets.py:177`) | |
| 5 | Sec. 5: 20 initial points unless stated | material default 10, joint-gas 50 | `datasets.py:27, 177` |
| 6 | SI: k = 10 unless noted | oil-sorbent preset k = 3 | `oil_sorbent.py` |
| 7 | eq. (1): divide by total regions | datasets divide by regions occupied by the dataset | `metrics.py:213-216` |
| 8 | - | `v2.0.0` fixes three Thompson-sampler/evaluation bugs and a joint-gas binning change; results are not bit-identical to the paper | `thompson_sampling.py:29-36`, `experiments/README.md:171-181` |

## 5. Reuse strategy

| Approach | Assessment |
|---|---|
| 1. Use `run_experiment` directly | Not suitable: its loop owns the data and has no failures, retries or isolation boundary |
| **2. Adapter around `BEACON.suggest` (recommended)** | `suggest(train_x, train_y, candidates=, available=)` receives only observed outcomes; our orchestrator owns state |
| 3. Copy selected functions (MIT, keep notice) | Fallback if importing the package fails; `knn_novelty` is small and self-contained |
| 4. Independent re-implementation | Last resort; must be labeled "BEACON-style" |

Reused: `knn_novelty`, `draw_discrete_samples` / `candidate_scores`, `BEACON.suggest/archive/select_candidate`, GP fitting utilities.
New: data preparation, outcome transform, categorical kernel (via `BEACON.fit` override, supported by the README extension notes), MaxVar, random search, virtual laboratory, orchestrator, QC, history, evaluator.

A useful property [static inference, to be tested]: passing already-transformed outcomes to `suggest` sets the novelty distance scale, while the internal `Standardize` handles GP fitting separately. No source modification is needed.

Adapter responsibilities: map candidate IDs to encoded inputs; pass only ACCEPTED observations; apply the fixed outcome transform; maintain the `available` mask (retry exceptions are the orchestrator's job); control seeds; set `archive="posterior_mean"`, `discrete_sampler="exact"`; never receive reference paths.

## 6. Deviations and decisions (nothing implemented yet)

*Status as of Phase 0; see Sections 10-12.*

| ID | Item | Status | Reason |
|---|---|---|---|
| D1 | electrolyte GP: isotropic Matern 5/2 through a project-side `fit` override; official RBF and ARD Matern only to confirm the original implementation | decided | official `matern` is ARD (27 length scales here) |
| D2 | `archive="posterior_mean"` | decided | follows eq. (6), unlike the material presets |
| D3 | outcomes log10 after division by 1 mS/cm and 1 mPa.s; unit Euclidean distance | decided | raw units would let one property dominate |
| D4 | exact joint latent sampling (`discrete_sampler="exact"`); `rff` is an approximation and not used | decided | pool of 208 |
| D5 | MaxVar written by us: sum of latent posterior variances in the log10 space | decided | baseline absent upstream; SI trace is unit dependent |
| D6 | random tie-breaking in MaxVar; documented tie handling | proposal → approved at the Phase 2 checkpoint (`agentic_log.md`) | unseen categories can tie |
| D7 | reachability from reference values of ACCEPTED candidates; no early stop on evaluator output | decided (reference values); proposal (no early stop) | measurement errors must not count as discovery; isolation |
| D8 | 40 attempts including 10 initial selections and retries | decided | differs from paper settings |
| E1 | exchangeable categorical x Matern 5/2 kernel | extension candidate, after the basic system is verified | not rejected as unsuitable |

*Note on D7 (Phase 5): Historical proposal retained. The subsequently frozen Phase 4 benchmark uses a fixed attempt budget, subject to the predefined failure and termination conditions (a campaign still ends before the budget on pool exhaustion, insufficient observations, numerical failure or software failure; `benchmark_protocol.md` Sec. 4). The separate historical approval of this proposal was not established in the available records.*

Representation limitation under D1: see `RESEARCH_PLAN.md`, "Input representation and kernel".

D1 implementation note (static, unverified on botorch 0.18.1): `get_matern_kernel_with_gamma_prior(ard_num_dims=None)` is expected to give an isotropic kernel with the same priors as the official ARD path; confirm prior values and length-scale shape after installation. (Later checked: `fitting_study.md` Sec. 1; Section 10.)

## 7. Risks

| Risk | Note |
|---|---|
| Current BoTorch/GPyTorch behavior differs from the tested versions | unverified until installed |
| pandas 3 / numpy 2.5 / Python 3.12 | code comments mention pandas >= 3; untested |
| Approximate solvers in GPyTorch for larger candidate sets | verify sample covariance in tests |
| Importing from `third_party` writes `__pycache__` | set `PYTHONDONTWRITEBYTECODE=1` |
| Runtime | README: one Ackley-4D replicate of 200 evaluations about 1 minute on CPU; our cost unmeasured |

## 8. Gate 2: BEACON source suitability - CONDITIONAL PASS (not PASS)

Updated after execution (Sec. 10). Official package imports and the selected tests pass; one pre-fixed synthetic criterion fails. Missing upstream: MaxVar, random search, categorical kernel.

## 9. Phase 1 verification protocol (fixed before execution; requires approvals B and C)

Official code is the object under test. Reference values are computed independently with NumPy in float64. Official source and official test expectations are not modified; a failing criterion is reported with its cause and is not relaxed.

### Selected official tests

Run: `test_acquisition`, `test_thompson_sampling`, `test_algorithms`, `test_metrics`, `test_cli_and_runner::test_run_experiment_discrete`, `test_cli_and_runner::test_seeded_runs_are_reproducible`. Excluded: other CLI tests, `test_examples`, `test_direct_reachability` (subprocesses and file output), `test_repo_hygiene`, `test_problems`, `test_tanimoto`, slow and GPU tests. Use `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`, `--basetemp` under `results/phase1/`; compare commit and `git status --ignored` before and after.

### Synthetic fixture

x = 21 equally spaced points on [0, 1]; outcomes sin(2 pi x) and x^2; observations at indices {1, 6, 10, 14, 19} with Gaussian noise of SD 0.1 from `numpy.random.default_rng(0)`; official default RBF. The GP is fitted once per module and the fitted model and posterior are reused.

A closeness check passes when |a - b| <= atol + rtol * |b|, in original outcome units.

| Check | Reference | Criterion |
|---|---|---|
| posterior mean | NumPy eq. (4) with fitted hyperparameters, standardization inverted | rtol 1e-6, atol 1e-8 |
| latent posterior variance and covariance | same, without observation noise | rtol 1e-6, atol 1e-9 |
| joint sampling, official `draw_discrete_samples(method="exact")`, S = 5000, fixed torch seed | posterior mean m and covariance C | \|mean error_i\| <= 5 sqrt(C_ii / S) + 1e-8; \|cov error_ij\| <= 5 sqrt((C_ii C_jj + C_ij^2) / S) + 1e-8 |
| identical candidate inputs | joint sample | difference <= 0.01 posterior SD + 1e-6 |
| denoised archive (core criterion) | independent posterior mean at observed inputs | rtol 1e-6, atol 1e-8 |
| denoising has an effect (noisy fixture only) | raw observations | max over points of \|mean - observation\| > 1e-3; not required at every point |
| k-NN novelty, archive {(0,0),(1,0),(0,2)}, sample (0,0.5) | hand calculation | k = 2: sum 1.618034; k = 10: sum 3.118034; atol 1e-6 |
| selection | NumPy argmax on the sample from the same RNG state | identical index |
| exclusion | exhaust the pool | no repeat; explicit error when exhausted |
| reproducibility | two runs, same seed | identical sequence |

### LiFSI smoke test

Separate candidate inputs from reference outcomes; one-hot solvent and normalized molality; development seed 100; 10 initial selections; lookup returns only requested candidates; BEACON with isotropic Matern 5/2, k = 10, denoised archive, exact sampling; 5 sequential selections; record times, warnings, length scales and selections. Official RBF and ARD Matern are also run once. Leakage test: altering every unevaluated outcome leaves scores and next selection unchanged; positive control: altering one observed value changes the scores. No reachability or method comparison.

## 10. Phase 1 execution results (2026-12-04)

Environment: Python 3.12.16, torch 2.15.0+cpu, botorch 0.18.1, gpytorch 1.15.2, linear_operator 0.6.1; official commit `df4578f`, unchanged before and after. Logs in `results/phase1/` (Git-ignored).

Reproduce (project root, `PYTHONDONTWRITEBYTECODE=1`):

```
conda run -n virtual_sdl python -B -m pytest tests -v -p no:cacheprovider --basetemp results/phase1/pytest_final
conda run -n virtual_sdl python -B -W always scripts/phase1/lifsi_smoke.py
conda run -n virtual_sdl python -B -W always scripts/phase1/diagnose_duplicate_inputs.py
```

### Official tests

51 passed, 15 deselected (GPU and slow variants), 0 failed. Three `NumericalWarning` (jitter 1e-8). Official benchmarks, subprocess tests and problem-loading tests were not run.

### Synthetic verification: 26 passed, 2 failed

| Check | Result |
|---|---|
| standardization mean and SD | pass, error 0 |
| posterior mean | pass, max absolute error 1.3e-15 |
| latent variance / covariance / observation variance | pass, at most 3.8e-16 |
| Matern/RBF variants on the 2-D fixture (added in implementation, same tolerances) | pass, means at most 6.0e-15, covariances at most 1.2e-15 |
| official joint sampler, S = 5000 | pass: mean error at most 0.39 x bound, covariance error at most 0.51 x bound; independent marginals would give 9.9 x bound |
| denoised archive | pass, max error 8.3e-16; differs from observations by up to 0.127 |
| k-NN hand case | pass |
| selection vs independent argmax (5 seeds, k = 3 and 10) | pass; score error at most 2.7e-15 |
| no repeats, explicit exhaustion error, reproducibility | pass |
| **identical candidate inputs (candidates 3 and 10)** | **FAIL**: max difference over 200 draws 3.95e-4 and 3.82e-4 vs bounds 2.31e-4 and 2.04e-4 (1.71 x and 1.87 x), output 1; output 0 within bound |

The number of draws (200, maximum over draws) was chosen when writing the test; the protocol did not state it. It has not been changed after seeing the result.

**Cause (post hoc diagnostic, `diagnose_duplicate_inputs.py`).** The posterior covariance with repeated inputs is singular, so linear_operator adds diagonal jitter 1e-8. The difference between the two copies has SD about 1.45e-4 for both outputs, close to sqrt(2 x 1e-8), and falls tenfold when jitter is reduced a hundredfold (1e-10, 1e-12). The jitter acts as an absolute value in outcome units, not relative to the outcome scale. The criterion therefore fails where the posterior SD is small (0.020-0.023) and holds where it is large (0.17-0.21). The agent's first prediction, jitter in standardized units, was wrong.

### LiFSI smoke test: 11 tests passed

Isotropic Matern 5/2: 10 initial (seed 100) and 5 sequential selections. All 10 per-step GP fits met the health criteria (no exception, no `OptimizationWarning`, finite values, MAP objective not worse); no warnings during fitting or sampling.

| Step | Selected | Solvent observed before | sigma (mS/cm) | eta (mPa.s) | Score (runner-up) | Length scale (sigma / eta) |
|---|---|---|---|---|---|---|
| 1 | AN, 1.0 m | no | 46.4 | 0.626 | 26.71 (26.70) | 0.536 / 0.545 |
| 2 | BC, 4.0 m | no | 0.079 | 69.2 | 29.86 (29.54) | 0.545 / 0.560 |
| 3 | DMSO, 0.5 m | once | 14.3 | 1.35 | 24.86 (22.55) | 0.579 / 0.594 |
| 4 | Ac2O, 4.0 m | no | 0.482 | 36.0 | 19.85 (17.47) | 0.678 / 0.707 |
| 5 | EB, 1.0 m | no | 4.37 | 2.54 | 25.46 (24.41) | 0.691 / 0.732 |

Implied correlation between different solvents at equal molality: 0.05-0.15; within one solvent over the full molality range: 0.17-0.34. Time per decision: 0.54 s first, then 0.14-0.19 s; each GP fit 0.05-0.10 s. No reachability or method comparison was computed.

Official kernels on the same data (unmodified GP path):

| Kernel | Behavior |
|---|---|
| ARD Matern | no warnings; unidentified length scales stay near 0.33 (prior mode); selections AN 1.0, BC 4.0, DMSO 0.5, SN 2.0, TEP 2.0 |
| ARD RBF (default) | **numerically unhealthy**: Cholesky jitter up to 1e-3 at several steps; `OptimizationWarning` (ABNORMAL) in a viscosity or conductivity fit at steps 3-5 followed by BoTorch retry; length scales from about 1e-7 to 65; noise near 0.93 (standardized) in some fits; eigendecomposition (`symeig`) fallback at step 5. Candidates were returned, but this run is **not** counted as a successful verification |

Isolation: altering all 193 never-measured outcomes by random factors left all five selections and all scores bitwise identical; altering all 198 outcomes unobserved at the first decision left it identical; changing one observed value changed the scores; two runs with the same seed were identical. The posterior of the project GP on the initial observations matches the NumPy reference within the Sec. 9 tolerances.

### Differences of the project GP from the official `matern` option

One shared length scale instead of ARD; fitting calls `fit_gpytorch_mll` directly so that errors propagate and warnings are recorded (the official helper warns and continues); last model, sample and scores are retained. Kernel family, priors, likelihood, mean, `Standardize`, acquisition, archive and sampler are the official or BoTorch ones.

### Gate 2: CONDITIONAL PASS (not PASS)

Verified: import, selected official tests, posterior mathematics, official joint sampler, denoised archive, novelty, selection, exclusion, reproducibility, isolation, CPU execution with botorch 0.18.1.
Open: (1) the identical-input criterion fails; (2) the official default RBF is unstable with this input encoding and is not suitable for the electrolyte campaign as is; (3) agreement with the paper's numbers was not tested.

## 11. Phase 2 decisions and observations (2026-12-04)

- Researcher decisions after Phase 1: keep the official sampler and default jitter; keep the failing tests and tolerances; require unique encoded GP inputs; isotropic Matern 5/2 stays default; official ARD RBF is not used for the electrolyte inputs; exchangeable categorical kernel is a priority extension. The weak cross-solvent covariance and the unestablished unseen-solvent generalization remain documented limitations. The smoke test supports no conclusion about kernel performance or the cause of selections.
- Differences from the official runner: project orchestrator with attempt states, per-decision seeds, eligibility mask (accepted excluded, at most two attempts per candidate), stop on numerical failure.
- MaxVar is a project baseline reusing the same GP fit; random tie-breaking within relative 1e-9.
- Observed in Phase 2: four fits stopped early while passing the health rule, and most MaxVar decisions involved ties (`virtual_sdl.md` Sec. 8).

## 12. Phase 3 decisions (2026-12-04)

- Operating GP fits restart L-BFGS-B from the previous solution until the MAP objective gain is at most 1e-6 (at most 5 restarts; otherwise failure). Tighter tolerances alone did not remove the early stops (`fitting_study.md`). The Phase 1 code default is unchanged.
- Kernel, likelihood, priors, standardization, outcome space, official sampler and jitter are unchanged.
- Attempt-level fault injection, immediate single retry and candidate exhaustion are project additions.
