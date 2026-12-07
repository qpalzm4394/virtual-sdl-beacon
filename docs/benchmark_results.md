# Benchmark Results (Phase 4)

> **[Public Snapshot Note]** This document belongs to a public research snapshot of the internal research repository (see [SOURCE_SNAPSHOT.md](../SOURCE_SNAPSHOT.md)). Its scientific content is unchanged and this note is the only insertion. Paths cited in the document refer to the internal repository; artifacts not listed here as included are withheld, and the full inventory is in SOURCE_SNAPSHOT.md, Sections 3 and 5. Included from results/phase4/: the seven figures, summary.csv, paired.csv, bounds.csv, operational.csv, diagnostics.csv, overview.json, final_verify.log, closure_diagnostics.log and pytest_all.log. Withheld: campaign histories and manifests, the per-attempt, per-fit, per-seed, trajectory and accepted-count tables, and closure_gradients.log. Statements here that figures or logs are not tracked describe the internal repository. Data-source attribution for Figure 4: Figure 4 is a derived visualization that the researcher generated from OEDB property values (Open Electrolyte Database, https://oedb.jp; data license CC BY 4.0 as stated on the OEDB website). The researcher reports a direct download of the underlying CSV from OEDB (data_audit.md, Sec. 1); the download date was not recorded and the exact public database version of the local file has not been independently identified. The separate CC BY-NC-ND 4.0 license of the OEDB article does not apply to the database. The figure was not regenerated for this snapshot. See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

Protocol: `docs/benchmark_protocol.md`, configuration `configs/benchmark.json`. All outcome values are OEDB MD computations, not experimental measurements. The environment is a lookup of those values; injected faults are assumed test conditions.

Revised in Phase 5B (documentation only). No result, seed, setting or statistical method was changed; the Phase 4 text is preserved at commit `cb19421`.

## 1. Provenance

| Item | Value |
|---|---|
| Project commit (harness and protocol) | `cad1421c894aa6ed61a331283e40572e97b25ec9`, clean tree before and after both stages |
| Previous checkpoint (Phase 3 state) | `2f461b090f87d7c211ecea9ced9372804f8751a9` |
| Official BEACON | `df4578f2518cc1da0d5eda627b26b96439d5b9af`, unchanged |
| Source hash | `4b2fb33c765962d5b1045ebf2b29e92e4021ba1c27e8f561a0c21e3908119a74` |
| Configuration file hash (SHA-256 of `configs/benchmark.json`; stored as `protocol_sha256` in manifests and histories) | `c7dee88303284d6193981f0e1c9ba48fe3677fe783868a1853aef475c857576f` |
| Protocol document hash (SHA-256 of `docs/benchmark_protocol.md`; computed during the Phase 5 review, not recorded at run time) | `cca0f8e8a6ebc879388b978d1665cb27210206637f32e1b695ff2a437c5cc4af` |
| Raw CSV hash | `bd3377b5b1d68d03246414cca72564ebf10bb27d89261b0c47cfaf3559dce780`, unchanged |
| Software | Python 3.12.16, Windows 11, torch 2.15.0+cpu (20 threads), botorch 0.18.1, gpytorch 1.15.2, linear_operator 0.6.1, numpy 2.5.5, pandas 3.1.2, scipy 1.18.1 |
| Seeds | 0-19 (stage 1: 0-4; stage 2: 5-19). Bootstrap: generator seed 20261204, 10,000 resamples |

## 2. Completion and verification

- 120 of 120 campaigns ended `completed_budget` (40 attempts each). No numerical failure, software failure, insufficient-observation stop or unevaluable history, so the bounds table equals the point values.
- No setting was changed and no seed was rerun or replaced.
- Independent verification: all checks passed (`results/phase4/final_verify.log`), including recomputation of trajectories, R(40), AURC and the 30-observation values from the raw CSV, shared initial lists and fault schedules for all 20 seeds, 4,800 attempts checked for disallowed selections, 2,400 attempts of fault campaigns ending in the state their injected fault defines, independent paired means and bootstrap intervals, identical repeated analysis, and identical decisions when the six seed-0 campaigns were rerun through the single-campaign command line.
- The verification code is separate from the evaluator and analysis modules but was written in the same development process; it is not an external audit.

## 3. Primary result and AURC

Mean (SD) over 20 seeds. Reachable cells: 29 (8x8), 14 (5x5), 37 (10x10). Medians and quartiles: `results/phase4/analysis/summary.csv`.

| Condition | Method | R(40) 8x8 | AURC 8x8 | R(40) 5x5 | AURC 5x5 | R(40) 10x10 | AURC 10x10 |
|---|---|---|---|---|---|---|---|
| fault-free | Random | 0.614 (0.052) | 0.400 (0.036) | 0.675 | 0.512 | 0.580 | 0.358 |
| fault-free | MaxVar | 0.697 (0.052) | 0.437 (0.038) | 0.807 | 0.585 | 0.618 | 0.374 |
| fault-free | BEACON | 0.671 (0.040) | 0.416 (0.026) | 0.739 | 0.532 | 0.616 | 0.374 |
| fault-injected | Random | 0.550 (0.053) | 0.351 (0.037) | 0.639 | 0.472 | 0.511 | 0.310 |
| fault-injected | MaxVar | 0.628 (0.066) | 0.380 (0.042) | 0.782 | 0.536 | 0.551 | 0.323 |
| fault-injected | BEACON | 0.572 (0.055) | 0.356 (0.036) | 0.682 | 0.482 | 0.535 | 0.323 |

Reachability after the initial selections is identical across methods within a condition (8x8 mean 0.266 fault-free, 0.259 fault-injected).

AURC averages R(t) over all 40 attempts, including the initial phase. Without faults the 10 initial selections are identical across methods, so a between-method AURC difference equals 30/40 of the mean difference of R(t) over attempts 11-40. With faults, retries make the attempt range of the initial phase differ between seeds, so this ratio does not apply, although the initial phase is still shared by the methods within a seed. In the fault loss (fault-free minus fault-injected) the initial phase can itself contribute.

## 4. Paired comparisons

Mean paired difference, bootstrap 95% interval, seeds with positive/zero/negative difference. The intervals describe variation over seeds (initial design, planner randomness, fault schedule) with the candidate pool held fixed; they do not describe variation over pools or datasets. No multiplicity adjustment was made, so no confirmatory statistical significance is claimed. Interval ends are the 2.5th and 97.5th percentiles of 10,000 resampled means, with linear interpolation between order statistics (the NumPy default quantile method). † marks an interval end that is exactly zero for the recorded resamples (see below).

### BEACON minus Random

| Condition | Metric | 8x8 | 5x5 | 10x10 |
|---|---|---|---|---|
| fault-free | R(40) | +0.057 [0.026, 0.086] 13/4/3 | +0.064 [0.032, 0.096] 13/6/1 | +0.036 [0.003, 0.069] 12/3/5 |
| fault-free | AURC | +0.016 [0.001, 0.031] 14/0/6 | +0.020 [-0.001, 0.041] 11/1/8 | +0.016 [0.003, 0.028] 17/0/3 |
| fault-injected | R(40) | +0.022 [-0.012, 0.053] 12/3/5 | +0.043 [0.004, 0.082] 10/7/3 | +0.024 [-0.015, 0.064] 12/2/6 |
| fault-injected | AURC | +0.005 [-0.010, 0.019] 10/1/9 | +0.010 [-0.015, 0.035] 12/0/8 | +0.013 [-0.000, 0.026] 14/0/6 |

### BEACON minus MaxVar

| Condition | Metric | 8x8 | 5x5 | 10x10 |
|---|---|---|---|---|
| fault-free | R(40) | -0.026 [-0.052, 0.000†] 5/4/11 | -0.068 [-0.089, -0.046] 0/5/15 | -0.001 [-0.030, 0.024] 10/3/7 |
| fault-free | AURC | -0.021 [-0.034, -0.007] 5/1/14 | -0.053 [-0.070, -0.035] 1/0/19 | -0.000 [-0.013, 0.011] 11/0/9 |
| fault-injected | R(40) | -0.055 [-0.086, -0.024] 3/4/13 | -0.100 [-0.143, -0.050] 2/1/17 | -0.016 [-0.049, 0.019] 5/5/10 |
| fault-injected | AURC | -0.024 [-0.038, -0.009] 3/1/16 | -0.053 [-0.074, -0.033] 2/0/18 | +0.000 [-0.012, 0.013] 9/0/11 |

† Fault-free BEACON minus MaxVar, R(40), 8x8: the stored upper end is `1.1102230246251566e-17`, a floating-point residue. Each paired difference is an integer cell-count difference divided by 29, so a resampled mean of 20 differences is S/580 for an integer sum S. With 10,000 resamples and linear interpolation, the 97.5th percentile lies at zero-based position 9,749.025 and equals (39 S_9749 + S_9750)/23,200, where S_i are the sorted resampled sums. The existing closure record (`results/phase4/closure_diagnostics.log`, lines 163-166) reports both bracketing sums as 0, so for the recorded resamples the endpoint is exactly 0 (the lower end is -30/(20 x 29) = -0.0517). The interval therefore reaches zero: it neither excludes zero nor extends above it, and it does not show equivalence. It is not a small positive value. No execution-time hash of the diagnostic's source was recorded. Other bootstrap seeds need not give the same endpoint; the Monte Carlo stability and actual coverage of the intervals were not evaluated.

Reading: on the primary endpoint, mean R(40) on the 8x8 grid, BEACON covered more cells than Random without faults; with faults the point estimate was smaller and its interval included zero (no separate paired contrast between the two conditions was reported). On the same endpoint BEACON did not outperform MaxVar in either condition: the fault-free interval reaches zero (†) and the fault-injected interval lies below zero. The mean R(40) difference BEACON minus MaxVar was negative on all three grids in both conditions; its size and clarity depended on grid resolution, and no clear difference was observed on 10x10, which does not show equivalence. Two secondary point estimates favour BEACON over MaxVar: fault-injected AURC on 10x10 (+0.0003 [-0.012, 0.013]) and fault-free reachability at 30 accepted observations on 10x10 (+0.007 [-0.016, 0.030], Section 6).

## 5. Effect of the fault condition (fault-free minus fault-injected)

| Method | Metric | 8x8 | 5x5 | 10x10 |
|---|---|---|---|---|
| Random | R(40) | +0.064 [0.036, 0.091] 16/1/3 | +0.036 [0.011, 0.061] | +0.069 [0.043, 0.095] |
| MaxVar | R(40) | +0.069 [0.050, 0.088] 17/2/1 | +0.025 [0.000†, 0.054] | +0.066 [0.051, 0.082] |
| BEACON | R(40) | +0.098 [0.074, 0.121] 18/2/0 | +0.057 [0.029, 0.086] | +0.081 [0.055, 0.108] |
| Random | AURC | +0.049 [0.031, 0.066] 18/0/2 | +0.040 [0.022, 0.057] | +0.047 [0.034, 0.062] |
| MaxVar | AURC | +0.057 [0.043, 0.072] 20/0/0 | +0.049 [0.028, 0.067] | +0.051 [0.039, 0.063] |
| BEACON | AURC | +0.060 [0.050, 0.071] 20/0/0 | +0.049 [0.035, 0.065] | +0.051 [0.037, 0.065] |

† MaxVar, R(40), 5x5: the stored lower end `-1.1102230246251566e-17` is a floating-point residue. With 14 reachable cells and 20 paired seeds a resampled mean is S/280 for an integer sum S; the 2.5th percentile lies at zero-based position 249.975 and equals (S_249 + 39 S_250)/11,200. The existing closure record (`results/phase4/closure_diagnostics.log`, lines 163-166) reports both bracketing sums as 0, so for the recorded resamples the endpoint is exactly 0. The interval reaches zero and does not show the absence of a loss. The caveats of the footnote in Section 4 apply.

Seeds with positive/zero/negative fault loss on the other grids:

| Method | R(40) 5x5 | AURC 5x5 | R(40) 10x10 | AURC 10x10 |
|---|---|---|---|---|
| Random | 12/5/3 | 17/0/3 | 16/2/2 | 20/0/0 |
| MaxVar | 8/9/3 | 17/0/3 | 19/1/0 | 20/0/0 |
| BEACON | 12/7/1 | 19/0/1 | 18/1/1 | 20/0/0 |

All methods lost mean coverage under faults. The mean R(40) loss was numerically largest for BEACON; a comparison of losses between methods was not pre-specified and is not claimed.

## 6. Secondary analysis at 30 accepted observations

All 20 fault-free seeds and 18 fault-injected seeds reached 30 accepted observations (seeds 17 and 18 are missing under faults). Fault-condition values and paired losses here are conditional on reaching that count: they describe those 18 seeds, not all 20. The fault-free means in the table use all 20 seeds, the paired losses the 18 common seeds.

| 8x8 | Random | MaxVar | BEACON |
|---|---|---|---|
| fault-free (n=20) | 0.545 | 0.595 | 0.569 |
| fault-injected (n=18) | 0.534 | 0.605 | 0.548 |
| paired loss | +0.010 [-0.025, 0.044] | -0.008 [-0.036, 0.021] | +0.021 [0.002, 0.040] |

Paired loss on 5x5 / 10x10: Random 0.004 / 0.000, MaxVar 0.004 / -0.009, BEACON 0.036 [0.004, 0.071] / 0.000 [-0.023, 0.024].

Method differences at 30 accepted observations: mean, bootstrap 95% interval, seeds positive/zero/negative (secondary, unadjusted; n = 20 fault-free, n = 18 with faults).

| Comparison | Condition | 8x8 | 5x5 | 10x10 |
|---|---|---|---|---|
| BEACON - Random | fault-free | +0.024 [-0.003, 0.053] 10/5/5 | +0.064 [0.025, 0.104] 12/5/3 | +0.034 [0.009, 0.058] 15/2/3 |
| BEACON - Random | fault-injected | +0.013 [-0.019, 0.042] 10/3/5 | +0.040 [-0.004, 0.083] 9/6/3 | +0.032 [-0.006, 0.069] 11/2/5 |
| BEACON - MaxVar | fault-free | -0.026 [-0.053, 0.003] 6/3/11 | -0.061 [-0.096, -0.029] 1/8/11 | +0.007 [-0.016, 0.030] 9/3/8 |
| BEACON - MaxVar | fault-injected | -0.057 [-0.086, -0.029] 1/7/10 | -0.095 [-0.135, -0.056] 2/1/15 | -0.009 [-0.041, 0.026] 5/5/8 |

The estimated fault-associated reachability losses were generally smaller in the matched accepted-count analysis. However, this analysis used a different evaluation criterion (reachability after 30 accepted observations instead of after 40 attempts) and a subset of 18 seeds (seeds 17 and 18 are missing; the 40-attempt analysis uses all 20), and therefore does not provide a causal decomposition of the observed performance losses. That the lower number of valid observations contributed to the loss is a hypothesis; the accepted candidates also differ between conditions. Separately, there is no no-retry control, so the effect of retrying cannot be assessed. A substantial BEACON loss remained on 5x5 (0.036 [0.004, 0.071] at 30 accepted, 18 seeds; 0.057 [0.029, 0.086] at 40 attempts, 20 seeds), a smaller one on 8x8 (0.021 [0.002, 0.040] at 30 accepted), and the estimated difference was close to zero on 10x10 (0.000 [-0.023, 0.024]), with an interval spanning zero. This does not show that there is no effect or that the conditions are equivalent. Ratios between the two analyses are not attenuation estimates.

## 7. Operation under faults (software verification)

Per method, 20 fault campaigns: 800 attempts, 653 accepted (0.816), 71 response failures (0.089), 76 invalid observations (0.095), 115 retries, 86 successful (0.748), 29 exhausted candidates. The three methods have identical counts. Directly verified (`results/phase4/final_verify.log`): a common fault schedule in each of the 20 seeds; for all 2,400 fault-campaign attempts, the scheduled fault follows the seeded rule and the attempt ends in the prescribed state (normal response `ACCEPTED`, response failure `FAILED`, invalid observation `REJECTED`); completion of the 40-attempt budget in all campaigns; no failures in fault-free campaigns; immediate retry of unsuccessful candidates and no selection of exhausted or accepted candidates. Deduced from these: within each seed the sequence of attempt states, and hence the accepted count, is the same for the three methods; equality of the retry, successful-retry and exhausted-candidate counts additionally depends on the common retry and exhaustion policy. These per-seed sequences were not tallied separately across methods. The methods are therefore not three independent fault samples: the data contain 20 fault schedules (800 scheduled attempts), each applied to three methods.

Accounting per method: 147 unsuccessful attempts (71 + 76) = 118 unsuccessful first attempts + 29 unsuccessful retries. Of the 118, 115 were retried (86 successful, 29 unsuccessful, each of the latter exhausting its candidate) and 3 fell on attempt 40 and could not be retried (seeds 5, 7 and 13); those candidates are not counted as exhausted. 653 accepted + 147 unsuccessful = 800 attempts.

Over all 120 campaigns: 0 budget violations, 0 reselections of accepted candidates, 0 selections of exhausted or unknown candidates, 0 immediate-retry violations, 0 computational failures, 0 software failures. Fault-free: 2,400 of 2,400 attempts accepted; retry success rate is not applicable.

These are statements about **software robustness**: the pipeline handled the injected faults as specified. They are separate from **optimization robustness**, meaning how much exploration performance is kept under faults, which Section 5 shows decreased for all three methods.

## 8. Numerical diagnostics and MaxVar ties

| | MaxVar free | MaxVar faults | BEACON free | BEACON faults |
|---|---|---|---|---|
| Model-based decisions | 600 | 485 | 600 | 485 |
| GP fits | 1200 | 970 | 1200 | 970 |
| Fits with 1 / 2 restart runs | 1188 / 12 | 968 / 2 | 1192 / 8 | 962 / 8 |
| Largest restart gain of one fit | 0.058 | 0.0000087 | 0.078 | 0.074 |
| Recorded warnings, unhealthy fits, non-SUCCESS restarts | 0 | 0 | 0 | 0 |
| Decisions with tied candidates | 580 (96.7%) | 460 (94.8%) | 0 | 0 |
| Mean / maximum tied candidates | 8.4 / 19 | 9.0 / 19 | 1.0 / 1 | 1.0 / 1 |

**Counting units.** 4,340 is the number of fit records: one output GP at one model-based decision of one campaign (2,170 decisions x 2 outputs; retries do not refit, Random fits nothing). They cover 4,092 distinct (ordered accepted list, output) combinations, because campaigns of one seed start from shared data and a decision after an exhausted candidate sees unchanged data. Each record had one initial optimizer run (no BoTorch retry); there were 4,370 restart runs, all `SUCCESS`. Every fit record has at least one restart run. Every fit record satisfied the predefined bounded-restart termination criterion, including its objective-gain and solver-status requirements: each restart has to end `SUCCESS` with a finite objective and finite hyperparameters and without a deterioration beyond the floating-point allowance of 1e-10, and the restarts end when a gain lies within [-1e-10, 1e-6], after at most five restarts; the existing health checks also apply (`docs/fitting_study.md` Sec. 7). This criterion does not certify first-order stationarity or local or global optimality (Section 8.1, final gradients).

### 8.1 Objective gains from restarts

Objective J: (log marginal likelihood + log priors) / n on the standardized outcome of one output, n = accepted observations, larger is better. It is the same function (`map_objective`) as the per-datum MAP objective of Phase 3. The gain of a fit is **cumulative**: J of the kept state minus J after the initial fit, over all restart runs. Because J is per datum, gains at different n are not equal amounts of total log posterior.

| Quantity | Fit records | Distinct (ordered accepted list, output) combinations |
|---|---|---|
| Cumulative gain > 1e-6 (equals: first restart gain > 1e-6, so a second run was made) | 30 | 29 |
| Cumulative gain >= 0.01 | 12 | 11 |

The largest cumulative gain, 0.078326, is almost entirely the first restart (0.078326); the second added 2.4e-12. No later restart anywhere gained more than 1.8e-7.

Largest case: fault-free, BEACON, seed 19, attempt A020, output 0 (log10 conductivity), n = 19.

| Stage | J | Optimizer status and message | Iterations | Largest projected gradient |
|---|---|---|---|---|
| Initial fit | -1.70114 | `SUCCESS`, `CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH` | 10 | not recorded |
| Restart 1 | -1.62282 | `SUCCESS`, same message | 21 | 2.7e-5 |
| Restart 2 | -1.62282 | `SUCCESS`, `CONVERGENCE: NORM OF PROJECTED GRADIENT <= PGTOL` | 1 | 8.4e-7 |

The gradient and hyperparameters at the end of the initial fit were not recorded and were not recomputed.

All 12 cases with gain >= 0.01 had the initial run end on the relative-reduction (`ftol`) test with status `SUCCESS`: 7 on output 0 and 5 on output 1; 5 in fault-free MaxVar, 3 in fault-free BEACON, 4 in fault-injected BEACON. (Over all records, 1,471 initial runs ended on that test and 2,869 on the gradient test; ending on `ftol` alone does not indicate an early stop.)

**Relation to Phase 3.** In Phase 3 the severe early stops (about 0.05) were four fits, all on conductivity in the seed 100 MaxVar history, and none recurred in the development-validation histories of seeds 101-103 (largest further gain there 3.3e-6). The benchmark seeds contain new cases of comparable or larger size, also on viscosity and in BEACON histories. This extends the evidence that the default single fit can report `SUCCESS` while a restart still reaches a clearly higher objective value, and that restarts changed such fits here. Stagnation of the limited-memory approximation is a possible explanation; it was not tested. The gain is measured against the restart rule itself; no independent probe or multi-start was run on benchmark data. It does not establish that restarts reach a global optimum, and it does not establish the cause of the early stop.

**Final gradients.** Of 4,340 kept states, 19 have a largest projected gradient above 1e-3, one of them above 1e-2 (0.0196: fault-free BEACON, seed 10, A031, output 1). In that fit the first restart gained 1.04e-5 (projected gradient 8.1e-4); the second gained 2.0e-9, ended `SUCCESS` on the relative-reduction (`ftol`) test with projected gradient 0.0196, satisfied the termination criterion and was kept. The Phase 3 protocol lists values above 1e-2 for review and does not by itself treat them as failures; the count above 1e-3 is a description, not a review threshold. Whether these states are stationary, why the second restart ended on `ftol`, and whether any acquisition decision was affected are unresolved. The small share of such records is not evidence that the effect is small.

Solvents (26 in the pool):

| | Random free | MaxVar free | BEACON free | Random faults | MaxVar faults | BEACON faults |
|---|---|---|---|---|---|---|
| Mean distinct accepted solvents | 21.6 | 26.0 | 24.7 | 19.2 | 26.0 | 22.1 |
| Minimum - maximum over campaigns | 19-23 | 26-26 | 23-26 | 17-22 | 26-26 | 19-25 |
| Unobserved-solvent frequency, initial | 0.845 | 0.845 | 0.845 | 0.855 | 0.855 | 0.855 |
| Unobserved-solvent frequency, sequential | 0.438 | 0.585 | 0.540 | 0.485 | 0.769 | 0.610 |

**Representation symmetry.** Here "shared length scale" means the isotropic length scale that is common to all input dimensions within each output GP; the conductivity and viscosity GPs are not forced to have the same value. Under one-hot inputs with such a length scale, solvents without any accepted observation are exchangeable under the posterior: the 26 x 8 pool is closed under relabelling them, the kernel depends only on solvent equality and molality difference, and the fitted hyperparameters, constant mean and uniform diagonal jitter do not depend on their labels. Posterior exchangeability, symmetry of the distribution of acquisition scores and symmetry of selection probabilities are different statements. The score distribution is symmetric if, in addition, the archive and the acquisition rule are unchanged by the relabelling; the archive holds posterior means at accepted inputs. Equal selection probability for two such solvents at the same molality further requires an eligibility mask that is unchanged by swapping them, symmetric tie handling (seeded uniform tie-breaking for MaxVar) and idealized random numbers. For BEACON, equal selection probabilities additionally require an almost surely unique maximizer or a permutation-symmetric tie-breaking rule. The implementation uses first-index argmax, and no tied decisions were recorded in the benchmark; this empirical observation does not establish that ties are impossible. Continuous sampled scores alone do not guarantee a unique maximizer. Under faults, an exhausted candidate of an unobserved solvent can break the mask condition for the relabellings that involve that solvent; it need not do so for every relabelling. These are distributional statements; each seeded decision is deterministic.

**MaxVar ties.** This symmetry provides a mathematical mechanism that can produce MaxVar ties, but the causes of individual observed ties were not established. Ties are also possible among observed solvents: two solvents with accepted observations at the same set of molalities have equal posterior variance at equal molality for given hyperparameters (their means may differ). Without faults, 580 of 600 decisions had tied candidates and 249 selected an already observed solvent, so at least 229 decisions did both. This lower bound follows from the two counts; which mechanism produced each individual tie was not checked.

MaxVar is nevertheless not plain random search: every one of its 40 campaigns accepted all 26 solvents (exactly, not a rounded mean), and it selected unobserved solvents more often than Random. This active exploration of solvents may have contributed to its reachability; that is a hypothesis, not a tested causal relation.

**Molality of MaxVar selections (pre-specified illustrative seed only).** In the pre-specified illustrative seed (seed 0), all 30 model-based MaxVar selections without faults were at a molality bound (0.5 or 4.0 mol/kg). With faults, all 28 planner-phase attempts of MaxVar were at a molality bound, comprising 25 new acquisition decisions and 3 retry attempts (seed 0). The retries repeat a candidate and are not new acquisition decisions, and the decisions of a campaign are sequential and depend on earlier observations. For comparison, 18 of 30 model-based BEACON selections without faults were at a bound (seed 0). Posterior variance is not guaranteed to be largest at a bound; with this kernel and these observation patterns it can tend to be. Seeds other than 0 were not tallied. Whether boundary molalities or solvent coverage contributed to MaxVar's reachability is a hypothesis.

## 9. Run time

120 campaigns: 402 s wall in the runner (stage 1 103 s, stage 2 299 s), excluding process start. Mean campaign time (s), fault-free / faults: Random 0.05 / 0.06, MaxVar 5.15 / 3.82, BEACON 5.90 / 4.56. GP fitting took 329 s of 383 s total planner time. From task log time stamps, analysis took about 8 s, verification about 29 s and figures about 6 s.

## 10. Figures

The figures are in `results/phase4/figures/` (not tracked). They are the unchanged Phase 4 outputs; the captions below were added in Phase 5B. Colours follow a colour-blind-safe set, with redundant line styles, markers or hatching in most panels (the retry panel of Figure 3 distinguishes its series by colour and bar order only); no automated palette check was run (Node is not installed).

### Figure 1: `figure1_reachability_attempts.png`

Reachability on the primary 8x8 grid (fraction of the 29 cells occupied by the 208-candidate LiFSI pool that contain at least one accepted candidate) against experiment attempts for Random Search, MaxVar and BEACON, without faults (left) and with injected faults (right; assumed rates 80% normal, 10% response failure, 10% invalid observation). Every attempt, including a failed, rejected or retried one, counts against the 40-attempt budget. Lines are means (not medians) over seeds 0-19. Bands span the 25th-75th percentiles across seeds; they are not confidence intervals. The primary endpoint is the value at attempt 40. The vertical line marks attempt 10: without faults it is the end of the initial selections, which the methods share within a seed; with faults, retries can extend the initial phase beyond it, so the line does not necessarily mark its end. Where lines coincide, only the line drawn last is visible. Outcomes are OEDB MD computations, not experimental measurements.

### Figure 2: `figure2_final_aurc_paired.png`

Final reachability R(40) (primary endpoint, left column) and AURC, the mean of R(t) over all 40 attempts (secondary, right column), on the 8x8 grid for seeds 0-19. Top: one point per seed and the median of each group (black line); within each panel the fault-free groups are on the left and the fault-injected groups on the right. Points are spread horizontally, along the categorical axis only, by evenly spaced offsets that carry no information; their vertical positions are the plotted values. The vertical axes do not start at zero and differ between the two panels. The tables report means, not these medians. Bottom: per-seed paired differences (grey), their mean (diamond) and the percentile bootstrap 95% interval of the mean (10,000 resamples of seeds, n = 20 in every row), unadjusted for multiplicity. Here the offsets are vertical, along the comparison axis only; horizontal positions are the differences. Horizontal scales differ between the columns. For BEACON minus a comparator, a negative value means that BEACON is lower; for fault-free minus injected, a positive value means a lower result with faults. For the fault-free BEACON minus MaxVar R(40) interval, the upper endpoint is numerically zero to floating-point precision (Section 4). An interval that includes zero does not show equivalence, and fault losses were not contrasted between methods. Outcomes are OEDB MD computations.

### Figure 3: `figure3_operations.png`

Operational outcomes of Random Search, MaxVar and BEACON without faults (free) and with injected faults (faults; assumed rates 80/10/10), 20 seeds per method and condition, budget 40 attempts. Left: mean attempts per campaign that were accepted, lost to a response failure or rejected as an invalid observation ("Budget not used" is zero in every group). Middle: mean retries, successful retries (a subset of the retries) and exhausted candidates (unsuccessful on both permitted attempts) per campaign; fault-free campaigns had no retries. Right: termination status; all campaigns completed the budget. The three fault-injected groups are identical. The verification confirmed common paired fault schedules (faults keyed by seed and attempt number), the prescribed final state of every fault-campaign attempt (normal response accepted, response failure failed, invalid observation rejected) and completion of the full 40-attempt budget in every campaign; identical counts follow from these by deduction together with the common retry and exhaustion policy (Section 7). A shared fault schedule alone would not in general guarantee identical operational outcomes. The three groups are therefore not independent fault samples. The figure describes how injected faults were handled; it shows neither a benefit of retrying nor a difference between methods in fault sensitivity or exploration performance.

### Figure 4: `figure4_property_space.png`

Accepted candidates of a pre-specified illustrative seed (seed 0) for each method (columns), without faults (top) and with injected faults (bottom). Axes: log10(conductivity / 1 mS/cm) (horizontal) and log10(viscosity / 1 mPa.s) (vertical) of the OEDB MD values. Grey: all 208 pool candidates; squares: accepted in the initial phase; circles: accepted in the sequential phase. Failed and rejected attempts are not shown. Thin lines: the 8x8 evaluation grid, of equal width between the pool bounds; the R(40) in each panel title is the fraction of the 29 pool-occupied cells that were reached. A single seed does not describe average behaviour and is not evidence about fault effects or method ranking: in this seed R(40) is higher with faults than without for Random (0.552 against 0.517) and for MaxVar (0.724 against 0.690), unlike the 20-seed means of Section 3.

### Figure S1 (5x5): `figureS1_reachability_5x5.png`

Secondary grid-sensitivity analysis: reachability on the 5x5 grid (fraction of the 14 cells occupied by the 208-candidate LiFSI pool that contain at least one accepted candidate) against experiment attempts for Random Search, MaxVar and BEACON, without faults (left) and with injected faults (right; assumed rates 80% normal, 10% response failure, 10% invalid observation). Every attempt, including a failed, rejected or retried one, counts against the 40-attempt budget. Lines are means over seeds 0-19. Bands span the 25th-75th percentiles across seeds; they are not confidence intervals. The vertical line marks attempt 10: without faults it is the end of the initial selections, which the methods share within a seed; with faults, retries can extend the initial phase beyond it. Where lines coincide, only the line drawn last is visible. Outcomes are OEDB MD computations.

### Figure S1 (10x10): `figureS1_reachability_10x10.png`

Secondary grid-sensitivity analysis: reachability on the 10x10 grid (fraction of the 37 cells occupied by the 208-candidate LiFSI pool that contain at least one accepted candidate) against experiment attempts for Random Search, MaxVar and BEACON, without faults (left) and with injected faults (right; assumed rates 80% normal, 10% response failure, 10% invalid observation). Every attempt, including a failed, rejected or retried one, counts against the 40-attempt budget. Lines are means over seeds 0-19. Bands span the 25th-75th percentiles across seeds; they are not confidence intervals. The vertical line marks attempt 10: without faults it is the end of the initial selections, which the methods share within a seed; with faults, retries can extend the initial phase beyond it. The MaxVar and BEACON means nearly coincide and partly hide each other; this is not evidence of statistical equivalence. Outcomes are OEDB MD computations.

### Figure S2: `figureS2_accepted_count.png`

Secondary analysis: reachability on the 8x8 grid against the number of accepted observations (top) and the number of seeds contributing at each count (bottom) for Random Search, MaxVar and BEACON, without faults (left) and with injected faults (right; assumed rates 80/10/10). Lines are means and bands the 25th-75th percentiles over the contributing seeds; the bands are not confidence intervals. The vertical line marks the designated count of 30. The "20 seeds" in the figure title is the number of seeds in the benchmark; it does not mean that all 20 contribute at every accepted count. Without faults, 20 seeds contribute. With faults, 20 seeds contribute up to 28 accepted observations, 18 at 30 (seeds 17 and 18 are missing) and 1 at the right-most point. Changes of the contributing seeds can affect both the mean lines and the percentile bands: changes across accepted counts may reflect both exploration progress and changes in the contributing seed set, and comparisons at a given accepted count are conditional on the seeds contributing at that count. A seed ends with the same number of accepted observations under all three methods, a deduction from the verified common fault schedules, the verified fault-to-final-state correspondence and the completed 40-attempt budgets (Section 7); the contributing seed set at a given count is therefore the same for the three methods, and their lines in the lower panels coincide. The contributing seed sets were not tallied separately across methods. This analysis uses a different criterion from the 40-attempt endpoint and is not a causal decomposition of the fault loss. Outcomes are OEDB MD computations.

## 11. What can and cannot be claimed

Supported, for this 208-candidate LiFSI MD pool, this representation, GP and budget, over seeds 0-19:

- On the primary endpoint without faults, BEACON reached more 8x8 cells than Random: mean difference in reachability +0.057 [0.026, 0.086], that is 5.7 percentage points of the 29 reachable cells, about 1.7 cells.
- BEACON did not outperform MaxVar on the pre-specified primary endpoint (mean R(40), 8x8) in either condition: BEACON minus MaxVar -0.026 [-0.052, 0.000†] without faults and -0.055 [-0.086, -0.024] with faults. This comparison is conditional on this pool, GP, budget and a one-hot representation with one isotropic length scale within each output GP, which makes solvents without accepted observations exchangeable under the posterior (Section 8). The size and clarity of the difference depended on grid resolution.
- Under the defined fault condition the mean coverage of all three methods decreased.
- The virtual pipeline followed its predefined budget, retry, exclusion and recording rules in all campaigns.

Not supported:

- Superiority or inferiority of BEACON in general, on other pools, salts, representations, budgets or grids.
- Any statement about experimental truth, new electrolytes or real equipment robustness.
- A benefit of retrying, or detection of plausible but wrong values.
- A cause for the BEACON-MaxVar difference. BEACON maximizes distance-based novelty of sampled outcomes. That is related to grid reachability but is not the same objective, and neither it nor the representation was varied.
- A causal decomposition of the fault loss.
- Statistical significance in a confirmatory sense: many intervals are reported without multiplicity adjustment, and the seeds vary only initial design, planner randomness and fault schedule on one fixed pool.
- That MaxVar is better in every condition or metric, that BEACON is statistically inferior in every comparison, or that the two are equivalent.
- A difference in fault sensitivity between methods; no paired contrast of the losses between methods was reported.
- Stationarity or local or global optimality of fitted hyperparameters, or an exploration benefit of the restart policy.

**Limitation of this problem instance.** The two log10 outcomes are strongly correlated on the LiFSI pool (Pearson in log10 space -0.85, Spearman -0.85; in linear space Pearson -0.21), and the first principal component explains 0.92 of the variance. These are values reported by the existing Phase 0 audit (`docs/data_audit.md` Sec. 5); they were not recomputed, and the preprocessing of the principal component analysis was not rechecked in Phase 5. This suggests a low effective dimension of the property space and is relevant to the behaviour grids and to modelling the outputs independently. It does not determine an intrinsic dimension or show that the property space is physically one-dimensional. Its effect on the method comparison was not tested.

## 12. Open items carried forward

- Phase 1 Gate 2 remains CONDITIONAL PASS. `tests/phase1/test_beacon_synthetic.py::test_identical_inputs_receive_the_same_sample[3]` and `[10]` fail (maximum differences 3.95e-4 and 3.82e-4 against bounds 2.31e-4 and 2.04e-4; `docs/beacon_deviations.md`).
- The Pearson correlation of the current LiFSI rows (-0.210, 208 rows) differs from OEDB Fig. 4 (-0.42); database version and figure filtering are unconfirmed (`docs/data_audit.md`).
- Early stops of the single default fit, their cause, stationarity of kept states with large projected gradients, their effect on decisions, and global optimality (Section 8.1).
- The closure checks of Sections 7 and 8 only read existing histories and tables (`results/phase4/closure_diagnostics.log`, `closure_gradients.log`; not tracked). No campaign or GP fit was run for them.
