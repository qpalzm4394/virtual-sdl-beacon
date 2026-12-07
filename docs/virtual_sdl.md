# Virtual SDL: Architecture, Run Instructions and Verification

> **[Public Snapshot Note]** This document belongs to a public research snapshot of the internal research repository (see [SOURCE_SNAPSHOT.md](../SOURCE_SNAPSHOT.md)). Its scientific content is unchanged and this note is the only insertion. Paths cited in the document refer to the internal repository; artifacts not listed here as included are withheld, and the full inventory is in SOURCE_SNAPSHOT.md, Sections 3 and 5. The campaign output directories results/phase2/ and results/phase3/ cited here, including check_fit_convergence.py, are withheld. Sections 6-8 record the Phase 2 state; the data and run instructions for this snapshot are in README.md and docs/data_acquisition.md. The raw OEDB file in data/raw/ is not included.

Sections 7 and 8 record the state at Phase 2. Phase 3 changes and results are in Sections 9-11 and supersede them where they differ.

## 1. Closed loop

```
Planner -> Orchestrator -> Virtual sample preparation -> Virtual characterization -> QC -> History -> next proposal
                                                                                              |
                                                          Evaluator (post hoc) <--------------+
```

## 2. Modules and information access

| Module (`virtual_sdl/`) | Role | Candidate inputs | Accepted observations | Reference outcomes |
|---|---|---|---|---|
| `pool.py` | candidate table, input allowlist, unique IDs and unique encoded inputs | yes | no | no |
| `planners.py` | Random Search, MaxVar, BEACON behind `Planner.propose(PlanningContext)` | yes | yes | no |
| `numerics.py` | warning classification and finiteness checks | - | - | no |
| `orchestrator.py` | initial design, budget, eligibility, state transitions, stop rules | yes | yes | no (receives one observation per request) |
| `laboratory.py` | recipe validation, virtual sample, characterization of the requested candidate | recipes | no | **yes** |
| `quality.py` | identity, composition, missing, non-finite, non-positive checks | - | - | no |
| `history.py` | JSONL events and CSV summary | - | written | no |
| `evaluation.py` | post hoc reachability | - | reads history | **yes** |
| `environment.py`, `cli.py` | provenance and command line | - | - | `cli.py` only constructs the laboratory and evaluator |

`records.py` holds the data types, states and error types. Separation is by interface (the planner receives only `PlanningContext`), checked by an import test and by tests that alter every unmeasured reference value. It is not a security sandbox: all objects live in one Python process.

## 3. Reuse of verified code

- The official `beacon` package (commit `df4578f2518cc1da0d5eda627b26b96439d5b9af`) is imported unchanged. BEACON proposals use its `suggest` (exact joint sampler, default jitter, novelty score); reachability uses `beacon.metrics`.
- From `scripts/phase1/`: `electrolyte_gp.py` (isotropic Matern 5/2 BEACON subclass, fit records) and `lifsi_smoke.py` (data separation, input encoding, log10 transform).
- One change to Phase 1 code: `fit_and_record` now attaches the captured fit warnings to the exception when fitting raises. Successful fits behave as before; the Phase 1 tests give the same results, including the same two failures.

## 4. Planners

| | Random Search | MaxVar | BEACON |
|---|---|---|---|
| Model | none | independent GPs on log10 outcomes | same as MaxVar |
| Score | none | sum of latent posterior variances in log10 units | sum of distances from one joint posterior sample to the 10 nearest denoised archive points |
| Uses observed values | no | through fitted hyperparameters | yes |
| Ties (project choice) | - | candidates within relative 1e-9 of the maximum, chosen at random | official argmax |

All methods share the initial design (`numpy.random.RandomState(seed).choice`, as in the official code). Each decision uses the seed `SeedSequence([seed, attempt_number])`, and the global torch generator is left unchanged.

## 5. States, budget and failures

- `PROPOSED -> RUNNING -> MEASURED -> ACCEPTED | REJECTED`, `RUNNING -> FAILED`.
- Candidate ID, sample ID and attempt ID are distinct. Every attempt consumes budget. Accepted candidates are never repeated; any candidate is attempted at most twice.
- `InstrumentFailure` (equipment) marks the attempt FAILED and the campaign continues. QC failure marks it REJECTED. No fault injection and no recovery logic exist yet. *(Phase 2 state; fault injection and immediate retry were added in Phase 3, Sec. 9.)*
- `NumericalFailure` (optimizer computation) stops the campaign with status `failed_numerical`. There is no fallback to random selection. Other exceptions are recorded as `failed_software` and raised.
- Normal statuses: `completed_budget`, `completed_pool_exhausted`.

Severity rule, fixed before the campaigns: jitter of 1e-4 or more in warnings outside fitting, eigendecomposition fallback, non-finite hyperparameters, posterior, samples or scores, final MAP objective below the initial one, computation exceptions, negative variance below -1e-8, or fewer than 2 accepted observations. Smaller jitter, other warnings and BoTorch fit retries are recorded only.

## 6. Run instructions

```
conda run -n virtual_sdl python -m virtual_sdl run --method {random,maxvar,beacon} --seed 100 --initial 10 --budget 40 --output results/phase2/<new directory>
conda run -n virtual_sdl python -m virtual_sdl evaluate --campaign results/phase2/<directory>
```

`--config FILE.json` accepts `method`, `seed`, `initial_selections`, `attempt_budget`, `max_attempts_per_candidate`, `output`; command line values take precedence. Exit codes: 0 completed, 2 numerical failure, otherwise 1. An existing history is never overwritten. The raw OEDB file must be present in `data/raw/`. *(Exit code 3 was added in Phase 3 for insufficient observations, Sec. 9; current operating tests also include `tests/phase3` and `tests/phase4`.)*

Outputs: `history.jsonl` (events `campaign_started`, `decision`, `state`, `campaign_failed`, `campaign_finished`), `summary.csv`, `evaluation.json`.

Tests:

```
conda run -n virtual_sdl python -m pytest tests/audit tests/phase1/test_lifsi_smoke.py tests/phase2   # operating scope
conda run -n virtual_sdl python -m pytest tests/phase1/test_beacon_synthetic.py                       # includes known numerical limitation
```

## 7. Phase 2 verification (2026-12-04, development seed 100)

| Group | Result | Exit |
|---|---|---|
| Operating scope (audit 14, LiFSI smoke 11, Phase 2 88) | 113 passed | 0 |
| Phase 1 synthetic diagnostics | 26 passed, **2 failed** (`test_identical_inputs_receive_the_same_sample[3]`, `[10]`) | 1 |
| All tests | 139 passed, **2 failed** (the same two) | 1 |

The two failures are the known jitter limitation (`beacon_deviations.md` Sec. 10); test and tolerance are unchanged. The pool refuses duplicate encoded inputs, so LiFSI campaigns do not contain that case.

LiFSI campaigns, 10 initial selections, fault injection disabled:

| Method | Budget | Attempts / accepted | Repeated | Status | Campaign s / command s | Reachability 8x8 (29) | 5x5 (14) | 10x10 (37) |
|---|---|---|---|---|---|---|---|---|
| Random | 40 | 40 / 40 | 0 | completed_budget | 0.03 / 4.3 | 0.586 | 0.643 | 0.541 |
| MaxVar | 40 | 40 / 40 | 0 | completed_budget | 5.07 / 9.4 | 0.655 | 0.857 | 0.568 |
| BEACON | 40 | 40 / 40 | 0 | completed_budget | 5.75 / 10.1 | 0.655 | 0.786 | 0.649 |

**These values are an integration check from one development seed. They do not support any ranking of the methods.**

- Short campaigns (budget 12) also completed for all three; their 12 selections equal the first 12 of the 40-attempt runs.
- Across the campaigns no warning was recorded in planner decisions or fits, and there were no fit retries. The process emitted the `torch.jit.script` FutureWarning at import.
- Campaigns ran on uncommitted code on top of commit `95560db`; each history stores the source SHA-256 (`495a57964b7e0a6b...`), package versions and input hashes.
- Raw CSV SHA-256 and the official repository are unchanged.

## 8. Known limitations

1. **Premature fit termination passes the health rule.** In the MaxVar campaign, the conductivity GP fits of decisions A028-A031 ended with largest gradients of 0.12-0.14. A post hoc refit with tighter tolerances (`results/phase2/check_fit_convergence.py`) raised the objective by about 0.05 and moved the standardized noise variance from 0.16-0.18 to 0.005-0.006. The fits met every pre-fixed criterion (no warning, finite, objective improved). Each chosen candidate is also in the top set of the refitted model. Other fits had gradients below 0.01 and were not refitted. Criteria and optimizer settings were not changed.
2. **MaxVar is often decided by ties.** 29 of 30 model-based MaxVar decisions had 2 or more equivalent best candidates (up to 18). [Interpretation] Unseen solvents at equal molality are indistinguishable under one-hot inputs with a shared length scale, so this part of MaxVar acts as random choice among solvents. (see also Sec. 11)
3. Cross-solvent covariance is weak and chemically uninformed; generalization to unseen solvents is not established.
4. Duplicate encoded inputs with exact joint sampling remain a numerical limitation of the official sampler.
5. Severity thresholds are project choices and were not calibrated; they never triggered in these campaigns.
6. No checkpoint or resume; a campaign stopped by a failure cannot be continued.
7. Computational MD reference values, lookup laboratory without synthesis or instrument physics.

## 9. Phase 3: fitting policy, faults and retry

**Fitting.** MaxVar and BEACON use `bounded_restart` (`fitting_study.md` Sec. 7-8). A restart-limit, restart-status or deterioration failure stops the campaign as a numerical failure.

**Faults** (`virtual_sdl/faults.py`). `FaultInjectingLaboratory` wraps the virtual laboratory. The fault of an attempt is a function of `SeedSequence([seed, attempt_number, 0xFA17])` only, so methods share it and planner random use cannot shift it. Normal, response failure and invalid observation are exclusive. Invalid values are NaN, Inf, missing, 0 or -1 in one of the two properties. Rates are assumed test conditions. Labels are written to `fault_log.json`, separate from the history; the planner, QC and orchestrator do not import the fault module.

**Retry.** An unsuccessful attempt (FAILED or REJECTED) is retried at once if the candidate has an attempt left and budget remains. After two unsuccessful attempts the candidate is EXHAUSTED. Every attempt and retry consumes budget. The initial phase consists of the 10 shared candidates including their retries.

**Termination.** `completed_budget`, `completed_pool_exhausted`, `stopped_insufficient_observations` (model planner with fewer than 2 accepted observations; exit code 3), `failed_numerical` (exit 2), `failed_software`.

**History additions.** `candidate_attempt`, `accepted`, `remaining_budget` on state events; `retry_decision` events with reason and candidate status; `termination_reason`; fit restarts. Non-finite values are written as text.

**Run with faults.**

```
conda run -n virtual_sdl python -m virtual_sdl run --method beacon --seed 100 --initial 10 --budget 40 --max-attempts 2 --response-failure-rate 0.1 --invalid-observation-rate 0.1 --output results/<new directory>
```

## 10. Phase 3 verification (2026-12-04, development seed 100)

Tests: operating scope (`tests/audit`, `tests/phase1/test_lifsi_smoke.py`, `tests/phase2`, `tests/phase3`) 172 passed. Phase 1 synthetic 26 passed, 2 known failures. All 198 passed, 2 failed.

| Condition | Method | Status | Attempts / accepted | Response failures / invalid | Retries / successful | Exhausted | Reachability by attempt 8x8 / 5x5 / 10x10 |
|---|---|---|---|---|---|---|---|
| fault-free | Random | completed_budget | 40 / 40 | 0 / 0 | 0 / 0 | 0 | 0.586 / 0.643 / 0.541 |
| fault-free | MaxVar | completed_budget | 40 / 40 | 0 / 0 | 0 / 0 | 0 | 0.655 / 0.857 / 0.568 |
| fault-free | BEACON | completed_budget | 40 / 40 | 0 / 0 | 0 / 0 | 0 | 0.655 / 0.786 / 0.649 |
| 80/10/10 | Random | completed_budget | 40 / 32 | 3 / 5 | 8 / 8 | 0 | 0.379 / 0.571 / 0.351 |
| 80/10/10 | MaxVar | completed_budget | 40 / 32 | 3 / 5 | 8 / 8 | 0 | 0.621 / 0.786 / 0.514 |
| 80/10/10 | BEACON | completed_budget | 40 / 32 | 3 / 5 | 8 / 8 | 0 | 0.483 / 0.714 / 0.541 |
| 100% silent | Random | completed_budget | 40 / 0 | 40 / 0 | 20 / 0 | 20 | 0 |
| 100% silent | MaxVar, BEACON | stopped_insufficient_observations | 20 / 0 | 20 / 0 | 10 / 0 | 10 | 0 |

One development seed; these are software integration results and support no ranking and no statement about fault robustness of a method. No computational or software failure occurred. The three methods received the same fault schedule and the same initial phase (13 attempts, 10 accepted). A repeated BEACON fault campaign was identical. Fault-free selections equal the Phase 2 selections for all methods. The seed 100 schedule produced no exhausted candidate and no zero or negative invalid value; those paths are covered by tests and the 100% condition.

## 11. Limitations after Phase 3

1. Restarts do not guarantee a global optimum; severe early stops did not recur in new data (`fitting_study.md` Sec. 8).
2. MaxVar decisions are frequently ties among solvents indistinguishable under the representation. An exchangeable categorical kernel would still not express chemical similarity among all unseen solvents. Ties can also arise among observed solvents with identical sets of observed molalities; per-decision causes were not checked (see `docs/benchmark_results.md` Sec. 8, which also states the conditions of the symmetry).
3. The duplicate-input sampling limitation and its two failing tests remain.
4. Faults are independent per attempt with assumed rates; no drift, correlated or plausible-but-wrong values; immediate retry only.
5. The same attempt number receives the same fault type in all methods, but applies to different candidates.
6. QC detecting injected NaN or missing values says nothing about fault detection on real equipment.
7. No checkpoint or resume.
