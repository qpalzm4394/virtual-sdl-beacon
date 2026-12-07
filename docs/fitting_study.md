# GP Fitting Reliability Study (Phase 3A)

> **[Public Snapshot Note]** This document belongs to a public research snapshot of the internal research repository (see [SOURCE_SNAPSHOT.md](../SOURCE_SNAPSHOT.md)). Its scientific content is unchanged and this note is the only insertion. Paths cited in the document refer to the internal repository; artifacts not listed here as included are withheld, and the full inventory is in SOURCE_SNAPSHOT.md, Sections 3 and 5. Included from results/phase3/: fitting_study_run2.log, restart_check.log, trace_stall_run2.log and validate_restart_run1.log. Other files of results/phase3/ (other runs, traces, campaign directories and edit scripts) are withheld.

## 1. Current setting (verified in the installed packages)

| Item | Value |
|---|---|
| Call | `fit_gpytorch_mll(mll)`, no optimizer options |
| Optimizer | `fit_gpytorch_mll_scipy`, SciPy L-BFGS-B |
| Tolerances | SciPy defaults: `ftol` 2.220446049250313e-9, `gtol` 1e-5, `maxiter` 15000, `maxfun` 15000, `maxcor` 10, `maxls` 20 |
| Objective | minimized: -(log marginal likelihood + log priors) / n |
| Noise | raw parameter is the standardized noise variance itself, lower bound 1e-4, initial value 2.0, Gamma(1.1, 0.05) prior |
| Length scale, outputscale | softplus transform, unbounded raw values, initial value ln 2, Gamma(3, 6) and Gamma(2, 0.15) priors |
| Constant mean | unconstrained, initial 0 |
| Retry | up to 5 attempts; a retry follows an `OptimizationWarning` (non-success status other than iteration or time limit) or `NotPSDError`; later attempts start from prior samples |
| Discarded by the API | SciPy message, status and iteration count are returned by the optimizer but not by `fit_gpytorch_mll`; the number of function evaluations is not part of `OptimizationResult` |

An iteration or function-evaluation limit gives status `STOPPED` without a warning.

## 2. Protocol (written before the comparison was run)

Prior knowledge: a Phase 2 post hoc refit of four MaxVar fits (A028-A031, warm start, `ftol` 1e-15, `gtol` 1e-10) raised the objective by about 0.05.

### Settings

| Name | `ftol` | `gtol` | `maxiter` | Role |
|---|---|---|---|---|
| D (`botorch_default`) | default | default | default | Phase 1 and 2 behavior |
| S (`strict_lbfgsb`) | 1e-12 | 1e-8 | 15000 | candidate operating policy |
| R | 1e-15 | 1e-10 | 15000 | reference only |

All settings use the same model, priors, initial values, bounds and retry mechanism.

### Datasets

All 120 model fits of the Phase 2 `campaign-maxvar-s100` and `campaign-beacon-s100` histories (30 decisions, 2 outputs each), and the 16 fits on the first n = 2..9 points of the shared initial design. Training data are accepted observations only.

### Comparable conditions

A new model with default initial values for D and S; the torch generator is seeded with the decision seed before the two fits of a decision, in an isolated RNG scope.

### Measures

Objective (per datum, larger is better), SciPy status and message, iterations, attempts, largest raw gradient and largest projected gradient (projection on the bounds, as in the L-BFGS-B `pgtol` test), hyperparameters, posterior mean and variance over the 208 candidates, fit time, and the candidate each planner would select from the same history and decision seed. Reachability is not computed in this study.

### Definitions and criteria

- **Premature stop:** continuing from the returned solution with setting R raises the objective by more than 1e-6.
- **Other mode:** the best objective found by R from default values, from the D and S solutions and from 10 prior-sampled starts (fixed seed) exceeds the solution by more than 1e-6 although the solution is not a premature stop.
- A gradient value alone never decides success or failure.
- S is adopted if on all datasets (A1) every fit ends without final failure and with status `SUCCESS`, and (A2) no S solution is a premature stop.
- If S fails A1 or A2, the only fallback is the R tolerances from default values, judged by the same A1 and A2. If that also fails, the problem is reported as unresolved.
- Other modes are reported as a limitation of single-start MAP fitting; they do not change the policy.
- Settings are not adjusted according to selections or search behavior.

### Operating failure rule added

In addition to the Phase 2 rules, a fit whose final optimizer status is not `SUCCESS` stops the campaign.

## 3. Results of the pre-registered comparison (2026-12-04)

Command: `python scripts/phase3/fitting_study.py` (log `results/phase3/fitting_study_run2.log`). 68 datasets, 136 model fits per setting. Setting D reproduces the 60 Phase 2 decisions with hyperparameter difference 0 and the same candidates.

| | D (default) | S (1e-12, 1e-8) | R tolerances from default values (fallback) |
|---|---|---|---|
| Final failures / final status | 0 / all `SUCCESS` | 0 / all `SUCCESS` | 0 / all `SUCCESS` |
| Retried fits (warnings) | 0 | 0 | 5 |
| Stop by `ftol` / by `gtol` | 74 / 62 | 110 / 26 | 125 / 11 |
| Iterations median / max | 19 / 39 | 22 / 41 | 23 / 43 |
| **Premature stops** | **4** (A028-A031) | **2** (A028, A030) | **2** (A028, A030) |
| Other modes | 0 | 0 | 0 |
| Largest projected gradient, median / max | 1.2e-5 / 0.144 | 1.6e-7 / 0.127 | 8.3e-9 / 0.127 |
| Fit seconds, total | 9.35 | 9.84 | 12.02 |
| Same candidate as D | - | 76 / 76 | 73 / 76 (BEACON A023, A024, A029) |

All premature stops are in output 0 (conductivity) of the MaxVar history; the gain of continuing is about 0.05 per datum. For A029 and A031 the default and strict posteriors differ by up to 0.66-0.69 in log10 units. The three BEACON selections that change under R have posterior differences below 3e-5.

**Outcome: S and the fallback both fail criterion A2. By the protocol the problem is unresolved and no new policy is adopted.**

## 4. Cause

- Fact: the premature runs end with `CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH` while the projected gradient is far from zero (0.12-0.14). The noise bound is not active, so projected and raw gradient agree.
- Fact: in the A028 trace (`results/phase3/trace_stall_run2.log`) the loss stalls at 1.60433 with relative reductions falling to 1.3e-14. A new L-BFGS-B run from that point improves the objective by about 0.05.
- [Interpretation] The limited-memory quasi-Newton approximation stagnates, so the function-reduction test fires at a non-stationary point. The untransformed noise parameter may contribute through poor scaling; this was not tested. Tighter tolerances alone do not address stagnation. (see Sec. 9)

## 5. Exploratory check outside the protocol (not adopted)

`scripts/phase3/restart_check.py`: after fitting, restart L-BFGS-B from the returned solution until the objective gain is at most 1e-6 (at most 5 restarts). Log: `results/phase3/restart_check.log`.

| | D + restarts | S + restarts |
|---|---|---|
| All restarts `SUCCESS` | yes | no (5 `ABNORMAL` warnings) |
| Fits needing a second restart | 4 | 2 |
| Premature stops by the continuation test | 0 | 0 |
| Largest projected gradient | 2.4e-4 | 1.6e-5 |
| MaxVar selections changed | none | none |

Limits: the same datasets were used to find the problem and to check this remedy; BEACON selections were not replayed with restarts; the continuation test also uses an L-BFGS-B restart, so it is not independent of the remedy.

## 6. Current state

*Superseded: state before the validation of Sec. 7-8. `bounded_restart` was adopted (Sec. 8) and Phases 3B and 4 were completed.*

Operating planners still use D, as in Phase 2. Added without changing fit results: selectable `FitPolicy` (default D), optimizer status, message and iterations, largest projected gradient, and a stop if the final optimizer status is not `SUCCESS`. Phase 3B has not been started. Waiting for the researcher's decision.

## 7. Bounded restart policy and validation protocol (researcher approved; written before the validation run)

The restart check of Sec. 5 motivated this policy. It is not validation evidence.

### Policy `bounded_restart`

1. Initial fit: setting D through `fit_gpytorch_mll`, including BoTorch retries.
2. Restart k (at most 5 additional runs): one new SciPy L-BFGS-B run (`fit_gpytorch_mll_scipy`, default options) from the hyperparameters of the best state so far. Optimizer memory starts empty. No prior resampling.
3. J is the per-datum MAP objective (larger is better) and gain_k = J_k - J_(k-1).
4. Floating-point allowance: a gain below -1e-10 is a deterioration.
5. Computation failure (campaign stops): non-finite J or hyperparameters; restart status other than `SUCCESS`; deterioration; gain still above 1e-6 after the fifth restart.
6. Settled when -1e-10 <= gain_k <= 1e-6. The model keeps the best finite state among the initial fit and all restarts.
7. Existing health checks stay. Restarts consume no experiment budget and use no random numbers.

Restarts do not guarantee a global optimum. The explanation that stale limited-memory curvature information causes the early stop is a likely cause, not an established fact. (see Sec. 9)

### Cases

| Group | Content | Role |
|---|---|---|
| P | seed 100 MaxVar decisions A028-A031 | development (problem was found here) |
| N | seed 100 decisions A011, A016, A021, A026, A036, A040 of MaxVar and BEACON | development (previously normal) |
| V | all model-based decisions of new fault-free 40-attempt MaxVar and BEACON campaigns for development-validation seeds 101, 102, 103, with histories generated once under D and once under `bounded_restart` | new histories |
| S | first n = 2..9 points of the initial designs of seeds 101, 102, 103 | new small data |

Final benchmark seeds (reserved: 0-19) are not used.

### Checks independent of the restart rule

- I1 objective: a NumPy/SciPy implementation of the same MAP objective (same kernel, priors, standardization) agrees with the GPyTorch value within 1e-6 for every restart-policy fit.
- I2 local probe: derivative-free Nelder-Mead on the NumPy objective, started at the solution (raw parameters, noise bound 1e-4, initial simplex step 0.1, `xatol` 1e-10, `fatol` 1e-12, 4000 iterations, run twice in sequence). The fit passes if the objective improves by at most 1e-6.
- I3 positive control: I2 applied to the four known early-stopped D fits of group P must report improvements above 1e-6 in all four; otherwise I2 is not a valid check.
- I4 posterior: mean and latent variance on the 208 candidates agree with `tests/phase1/gp_reference.py` using the Phase 1 tolerances (mean rtol 1e-6, atol 1e-8; variance rtol 1e-6, atol 1e-9).
- I5 selection: MaxVar choice is within relative 1e-6 of the largest independently computed eligible variance sum. BEACON scores agree with independent k-NN sums (rtol 1e-10, atol 1e-10), the archive with the independent posterior mean (rtol 1e-6, atol 1e-8), and the choice is the eligible argmax.
- I6 joint sampling: official exact sampler, 5000 samples, on the final restart-policy BEACON model of seeds 101-103, with the Phase 1 mean and covariance bounds.
- I7 multi-start diagnostic on preselected cases only: group P conductivity; restart-history decision A025 of both methods for seeds 101-103 (both outputs); seed 101, n = 2 and 5 (both outputs). 20 prior-sampled starts (seeds 2000-2019), one L-BFGS-B run each (`ftol` 1e-12, `gtol` 1e-8), same objective and constraints. A start better than the restart solution by more than 1e-6 counts as a different local optimum if the restart solution passes I2, otherwise as an early stop. No result is called a global optimum.

Projected gradients and optimizer statuses are reported for all fits; values above 1e-2 are listed for review but are not by themselves failures.

### Adoption criteria (all required)

1. No computation failure of `bounded_restart` on P, N, V and S, including the six V campaigns generated with it.
2. I2 passes for every restart-policy fit and I3 passes.
3. I1, I4, I5 and I6 pass.
4. I7 classifies no case as an early stop.
5. Fault-free seed 100 campaigns of the three methods complete 40 attempts.

Different local optima and selections that differ from D are reported and are not failures. If a criterion fails, the result is kept, the work stops, and the operational effect and options are reported.

### Counting units

A **dataset** is one set of accepted observations. A **decision** is one planner call on a dataset. A **model fit** is one output of one decision. An **optimizer run** is one L-BFGS-B call. Phase 3A (Sec. 3) used 68 datasets, 76 decisions (the 8 small datasets were used by both planners) and, per setting, 152 executed model fits of which 136 are distinct (dataset, output) pairs.

## 8. Validation results (2026-12-04)

Command: `python scripts/phase3/validate_restart.py` (log `results/phase3/validate_restart_run1.log`, exit 0).

### Counting

| Unit | Count |
|---|---|
| Decisions validated | 424 (P 4, N 12, S 48, V 360) |
| Model fits executed with `bounded_restart` | 848 |
| Optimizer runs | 848 initial, 854 restarts |
| Distinct datasets | 216 (P 4, N 11, S 24, V 177), i.e. 432 distinct (dataset, output) pairs |

The V campaigns generated under D and under `bounded_restart` selected identical candidates (6 of 6 histories), so V decisions are duplicated. The MaxVar and BEACON decisions A011 of one seed share the same data. The same correction applies to Sec. 3 and Sec. 7: Phase 3A had 67 distinct datasets and 134 distinct (dataset, output) pairs; its tables count 136 fits over 68 named datasets.

### Criteria

| Criterion | Result |
|---|---|
| 1 No computation failure (all cases, six V campaigns) | passed: 0 failures, all 854 restarts `SUCCESS`, no fit or decision warnings, no initial-fit retry |
| 2 Local probe I2 / positive control I3 | passed: largest probe gain 5.1e-7; control detected 4/4 (0.050-0.057) |
| 3 I1, I4, I5, I6 | passed: objective difference at most 1.4e-8; posterior at most 3e-6 of the tolerance; 0 selection mismatches; joint sampling at most 0.93 of the bound without warnings |
| 4 Multi-start I7 | passed: no start better than the restart solution in 20 cases |
| 5 Fault-free seed 100 campaigns | passed: 40/40 for all three methods |

Restart counts: one for 842 fits, two for 6 fits. Fits improved by more than 1e-6: the four P cases (about 0.05) and one dataset of seed 102 (3.3e-6, counted twice). Largest projected gradient 7.0e-4. Fit time total 59.9 s against 51.2 s for D. Selections equal those of D in all 424 decisions.

**Decision: `bounded_restart` is adopted as the common operating policy of MaxVar and BEACON. D remains the default of the Phase 1 code.**

### What this does not show

- No early stop of the severe kind (gain about 0.05) occurred in the new development histories; the repair of that kind is demonstrated only on the four cases where it was found, checked there by the local probe and multi-start.
- The cause (stagnating limited-memory curvature information) remains a likely explanation, not a proven one. (see Sec. 9)
- Neither the probe nor the multi-start establishes a global optimum.

## 9. Later review note (Phase 5)

Sections 4, 7 and 8 are kept as written. The cause of the early stops is to be read as a possible explanation only: a restart resets more than the limited memory, and no controlled test was run. "Settled" in Sec. 7 denotes the predefined bounded-restart termination criterion, including its solver-status, objective-gain and finiteness requirements; it does not certify first-order stationarity or local or global optimality. A benchmark fit that satisfied the criterion with a largest projected gradient of 0.0196 is recorded in `docs/benchmark_results.md` Sec. 8.1; its stationarity and its effect on decisions are unresolved.

Implementation note on the restart state (Phase 5B-4B). Sec. 7, item 2, is kept as written. `restart_until_settled` (`scripts/phase1/electrolyte_gp.py`) does not explicitly reload the saved best state before each restart; each run continues from the state left by the previous run. A further restart is executed only after a finite, `SUCCESS` run whose gain exceeds 1e-6. Because that run started from the best state, it necessarily becomes the new best and the saved best state is updated from it. Whenever another restart begins, the fitted parameter state left by the previous run is therefore also the best state so far. The saved best state (the model's `state_dict`: fitted parameters and persistent buffers) is restored on normal termination of the loop and on its handled restart-failure paths. Gradient state, optimizer history (each run starts with empty memory), prediction caches and training/evaluation mode are not part of that saved state; the library behaviour on mode transitions was not independently inspected, and bitwise equality of all internal model and optimizer state is not claimed. The state at the end of the last optimizer run can differ from the finally retained best state. The policy does not guarantee stationarity or local or global optimality.
