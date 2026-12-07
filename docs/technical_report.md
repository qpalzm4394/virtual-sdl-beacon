# Behavior-Space Exploration and Operational Reliability in a Virtual Self-Driving Laboratory for Electrolyte Discovery

> **[Public Snapshot Note]** This document belongs to a public research snapshot of the internal research repository (see [SOURCE_SNAPSHOT.md](../SOURCE_SNAPSHOT.md)). Its scientific content is unchanged and this note is the only insertion. Paths cited in the document refer to the internal repository; artifacts not listed here as included are withheld, and the full inventory is in SOURCE_SNAPSHOT.md, Sections 3 and 5. In this report, the links to RESEARCH_PLAN.md, literature_review.md and agentic_log.md do not resolve in this snapshot because those files are withheld. The statements that files under results/ are not tracked, and that the license, redistribution rights and choice of published files remain open (Phase 5C), describe the internal repository at the time of writing; for this snapshot see README.md, LICENSE, THIRD_PARTY_NOTICES.md and SOURCE_SNAPSHOT.md. Included from results/: the seven figures, the aggregate tables summary.csv, paired.csv, bounds.csv, operational.csv, diagnostics.csv and overview.json (phase4/analysis), the logs final_verify.log, closure_diagnostics.log and pytest_all.log (phase4), the four Phase 3 fitting logs cited by fitting_study.md, and results/audit/oedb_audit.json (aggregate statistics only). Withheld: campaign histories, the per-attempt, per-fit, per-seed, trajectory and accepted-count tables, closure_gradients.log, results/phase5/reviews/ and all other internal records. The paths cited in Section 13.2 for withheld items do not exist in this snapshot. Data-source attribution for Figure 4: Figure 4 is a derived visualization that the researcher generated from OEDB property values (Open Electrolyte Database, https://oedb.jp; data license CC BY 4.0 as stated on the OEDB website). The researcher reports a direct download of the underlying CSV from OEDB (data_audit.md, Sec. 1); the download date was not recorded and the exact public database version of the local file has not been independently identified. The separate CC BY-NC-ND 4.0 license of the OEDB article does not apply to the database. The figure was not regenerated for this snapshot. See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

**An AI-Assisted Investigation Using BEACON and Gaussian Process-Based Exploration**

Technical report, 5 December 2026. This report has not been peer reviewed or independently validated. All outcome values are molecular dynamics (MD) computations from the Open Electrolyte Database (OEDB), not experimental measurements.

Project documents are cited by their repository paths. Files under `results/` (campaign histories, analysis tables, logs and figures) are not currently tracked by Git and are not assumed to be publicly available; which of them will be published, and how the evidence files cited here are preserved, is to be decided during publication preparation (Phase 5C).

## 1. Abstract

Self-driving laboratories (SDLs) need decision methods that explore the space of attainable outcomes, and software that keeps working when measurements fail. This project studies both needs in a virtual SDL for liquid electrolytes. The laboratory looks up OEDB MD values of ionic conductivity and viscosity for a fixed pool of 208 LiFSI electrolytes (26 solvents x 8 molalities). The planning interface does not expose these reference outcomes; planners receive outcome values only through accepted observations, an application-level separation rather than an operating-system sandbox. Random Search, a maximum posterior variance baseline (MaxVar) and BEACON, a Gaussian process (GP) novelty-search method used through its official code, were compared. During development, the default GP hyperparameter fitting procedure sometimes reported successful termination despite substantial residual projected gradients and further objective improvement under restart. A bounded-restart fitting policy was therefore adopted, without claiming a guarantee of stationarity or optimality. A frozen benchmark of 120 campaigns followed: three methods, fault-free and fault-injected conditions, 20 paired seeds and 40 experiment attempts per campaign. On the primary endpoint, the fraction of the 29 pool-occupied cells of an 8x8 log10 outcome grid reached after 40 attempts, BEACON exceeded Random Search without faults (mean paired difference +0.057, percentile bootstrap 95% interval [0.026, 0.086]). Under injected faults, the corresponding difference was +0.022 [-0.012, 0.053], with the interval including zero. In this benchmark BEACON had lower mean reachability than MaxVar under both conditions (fault-free -0.026 [-0.052, 0.000], an interval that reaches zero; fault-injected -0.055 [-0.086, -0.024]). Mean reachability decreased under faults for all three methods, and every campaign followed the predefined budget, retry and exclusion rules. The results are conditional on one computational pool, one categorical representation and an assumed fault model, and the intervals are unadjusted for multiplicity. The work was researcher-directed and AI-assisted.

## 2. Introduction and Research Objectives

### 2.1 Behavior-space exploration and reliability

Many SDL campaigns optimize a single objective. In electrolyte and materials design it is often as important to learn which combinations of properties are attainable. BEACON [1] treats this as novelty search: inputs x map to outcomes f(x), the outcome ("behavior") space is partitioned into regions, and a campaign is scored by its *reachability*, the fraction of regions reached within a budget. Covering the outcome space differs from optimizing a property: a campaign can find the most conductive electrolyte and still miss most attainable conductivity-viscosity combinations. BEACON does not maximize reachability directly; it maximizes a distance-based novelty score on a GP posterior sample (Section 4.5).

In a closed loop, every decision depends on a surrogate fitted to the data so far. A hyperparameter fit that stops early without signalling failure makes the next choice with an unintended model, invisibly. Real laboratories also return failed and invalid measurements that consume budget and change the planner's data. Commentary on SDLs stresses state tracking, reliability and intervention [3]. This project therefore treats numerical verification of the surrogate and explicit handling of unsuccessful attempts as part of the study.

### 2.2 Scope

BEACON names closed-loop autonomous experimentation as future work [1], and OEDB [2] provides composition-resolved values of two properties that can serve as a hidden lookup oracle. The project combines them in a software-level virtual SDL: verification and adaptation of the official BEACON code for a categorical electrolyte input space, a study of GP fitting reliability, a virtual laboratory with detectable injected faults, and a frozen benchmark. It does not develop a new acquisition function, kernel or optimization theory, does not reproduce the published BEACON benchmarks, controls no hardware, and does not discover or validate electrolytes.

### 2.3 Research questions and contributions

The frozen benchmark protocol ([benchmark_protocol.md](benchmark_protocol.md) Sec. 1) defines:

- **RQ1:** behavior-space exploration efficiency of BEACON against Random Search and MaxVar.
- **RQ2:** how the exploration performance of the three methods differs under a defined fault condition.
- **RQ3 (software verification):** whether the virtual pipeline follows its operating policies under faults; this is not a study of a fault-detection or recovery algorithm.

The earlier research plan had RQ1 and two software-validation items; its fault-handling item corresponds to RQ3, and RQ2 was added in the protocol ([RESEARCH_PLAN.md](../RESEARCH_PLAN.md), correspondence table).

The contributions are limited to: (1) official-code verification and adaptation of BEACON for a categorical pool, with recorded deviations; (2) numerical verification of the GP and posterior-sampling path, and the identification of and a response to an early-termination problem in GP fitting; (3) a software-level virtual SDL with explicit attempt states and handling of detectable injected faults; (4) a frozen benchmark whose negative result, BEACON not outperforming MaxVar on the primary endpoint, is reported with its conditions; (5) a documented researcher-directed, AI-assisted development and review process.

## 3. Electrolyte Dataset and Problem Formulation

### 3.1 Data source and candidate pool

OEDB contains about 5,600 electrolyte formulations computed by automated high-throughput classical MD at 298 K: 3 cations, 9 anions and 26 solvents at 0.5-4.0 mol/kg in steps of 0.5 [2]. Conductivity (mS/cm) comes from an Einstein form of the Green-Kubo relation and viscosity (mPa.s) from stress fluctuations; the authors note the accuracy limits of classical force fields [2]. The file has no uncertainty column. The local file has 5,616 rows (SHA-256 `bd3377b5b1d68d03246414cca72564ebf10bb27d89261b0c47cfaf3559dce780`). The researcher reports that it came from the OEDB website, which displayed data version v2026-05-11 under a CC BY 4.0 data license; the download date was not recorded and whether the file is that version is unverified ([data_audit.md](data_audit.md) Sec. 1).

The researcher chose the LiFSI subset before any method comparison: 26 solvents x 8 molalities = 208 candidates, all with finite, positive values of both outcomes and no duplicates. All rows are kept, including 8 succinonitrile (SN) rows. The choice used full-pool audit statistics, so the design pool is the evaluated pool, and 40 attempts cover 19% of it, which makes Random Search moderately effective ([data_audit.md](data_audit.md) Sec. 6). Only solvent identity and molality are planner inputs; MD-derived columns (diffusivities, coordination, density) and undocumented columns are excluded.

### 3.2 Input and outcome representation

A candidate x = (s, m) with solvent s and molality m (mol/kg) is encoded as

$$\mathbf{u}(x) = \left(\mathbf{e}_s,\ \frac{m - 0.5}{3.5}\right) \in \{0,1\}^{26} \times [0, 1],$$

with $\mathbf{e}_s$ the one-hot solvent vector. Two different solvents are $\sqrt{2}$ apart at equal molality and at most $\sqrt{3}$, while two inputs of one solvent are at most 1 apart. Under one isotropic length scale, any cross-solvent pair is less correlated than any same-solvent pair, and all solvent pairs are equally similar; chemical similarity is not represented.

The outcome is the dimensionless vector

$$\mathbf{z}(x) = \left(\log_{10}\frac{\sigma}{1\ \text{mS/cm}},\ \log_{10}\frac{\eta}{1\ \text{mPa s}}\right)$$

for conductivity $\sigma$ and viscosity $\eta$. The transform is fixed; novelty distances are Euclidean in $\mathbf{z}$ with equal unit scale on both axes, and no axis weight depends on observed data. GP standardization is separate: each output GP standardizes its training outcomes with the mean and standard deviation of accepted observations only, and predictions are returned in $\mathbf{z}$ units.

### 3.3 Evaluation grid

For b in {5, 8, 10}, $\mathbf{z}$ space between the minimum and maximum over the pool is divided into b x b equal-width cells. The pool occupies 14 of 25 (5x5), 29 of 64 (8x8) and 37 of 100 (10x10) cells; these occupied cells are the reachability denominator (Section 7.2). The grid bounds are known only to the evaluator.

### 3.4 Outcome correlation and a literature discrepancy

In log10 space the two outcomes are strongly correlated on the pool: Pearson -0.85, Spearman -0.85, and the first principal component explains 0.92 of the variance; the linear Pearson coefficient is -0.21. These are Phase 0 audit values ([data_audit.md](data_audit.md) Sec. 5); the PCA preprocessing was not rechecked. They suggest a low effective dimension but do not determine an intrinsic dimension or show that the property space is physically one-dimensional.

The OEDB paper reports a linear Pearson correlation of -0.42 for LiFSI [2], against -0.210 for the 208 local rows. The local computation was tested against a hand example and an independent implementation. In a post hoc diagnostic, restricting the data to the axis limits of the paper's figure removes the 8 SN rows (viscosity 147-449 mPa.s) and gives -0.414; this does not establish how the figure was produced, and smaller gaps remain for other variables. The discrepancy is unresolved. The SN exclusion is diagnostic only; no row was removed from the pool.

## 4. Exploration Methods

### 4.1 Common elements

Within a seed, all methods start from the same 10 initial candidates, drawn without replacement as in the official code. Each later decision selects one *eligible* candidate: not accepted and attempted fewer than twice. Each decision has its own seed derived from the campaign seed and the attempt number.

### 4.2 GP surrogate

For each output j = 1, 2, an independent GP is fitted to the standardized outcomes of the n accepted observations, with an isotropic Matern 5/2 kernel

$$k_j(\mathbf{u}, \mathbf{u}') = s_j^2\left(1 + \frac{\sqrt{5}\,r}{\ell_j} + \frac{5 r^2}{3 \ell_j^2}\right)\exp\left(-\frac{\sqrt{5}\,r}{\ell_j}\right), \qquad r = \lVert \mathbf{u} - \mathbf{u}' \rVert_2 .$$

One length scale $\ell_j$ is shared by all 27 input dimensions *within* output GP j; the two GPs have separate length scales. Each has a constant mean $c_j$ and Gaussian noise with standardized variance $\tau_j^2 \ge 10^{-4}$. Priors, written Gamma(concentration, rate), are Gamma(3, 6) on $\ell_j$, Gamma(2, 0.15) on $s_j^2$ and Gamma(1.1, 0.05) on $\tau_j^2$, as in the official Matern option ([fitting_study.md](fitting_study.md) Sec. 1). The official option instead uses 27 length scales (automatic relevance determination), which was judged unsuitable for 10-40 observations ([beacon_deviations.md](beacon_deviations.md) Sec. 6, D1). The kernel is set in a project-side subclass of the official BEACON class; the official source is unchanged.

With training inputs U and kernel matrix K, the latent (noise-free) posterior is

$$\mu_D(\mathbf{u}) = c + k(\mathbf{u}, U)(K + \tau^2 I)^{-1}(\mathbf{y} - c\mathbf{1}), \qquad \Sigma_D(\mathbf{u}, \mathbf{u}') = k(\mathbf{u}, \mathbf{u}') - k(\mathbf{u}, U)(K + \tau^2 I)^{-1} k(U, \mathbf{u}'),$$

mapped back to $\mathbf{z}$ units by inverting the standardization. Hyperparameters $\theta_j$ are maximum a posteriori (MAP) estimates of the per-datum objective

$$J(\theta) = \frac{1}{n}\left[\log p(\mathbf{y} \mid U, \theta) + \log p(\theta)\right],$$

fitted as described in Section 6. A model-based planner with fewer than 2 accepted observations stops the campaign explicitly; this is an operating condition, not a statistical sufficiency claim.

### 4.3 Random Search and MaxVar

Random Search chooses uniformly among eligible candidates. MaxVar, a project baseline absent from the official package, selects the largest summed latent posterior variance in $\mathbf{z}$ units,

$$\alpha_{\mathrm{MV}}(x) = \sum_{j=1}^{2} \sigma_{D,j}^2(x),$$

the trace criterion of the BEACON supplementary information evaluated in transformed units. Eligible candidates within relative $10^{-9}$ of the maximum are tied, and one is chosen uniformly at random.

### 4.4 BEACON

Each decision draws one exact joint latent posterior sample $\mathbf{g}$ over all 208 candidates (full covariance across candidates, independent between outputs). The archive holds the posterior means at the accepted inputs, $\mathcal{A} = \{\boldsymbol{\mu}_D(x_i)\}$. The score is

$$\alpha_{\mathrm{B}}(x) = \sum_{i=1}^{k_{\mathrm{eff}}} \left\lVert \mathbf{g}(x) - \mathbf{a}_{(i)}(x) \right\rVert_2, \qquad k_{\mathrm{eff}} = \min(k, |\mathcal{A}|),\ k = 10,$$

with $\mathbf{a}_{(i)}(x)$ the i-th nearest archive point to $\mathbf{g}(x)$. The official step selects the arg max over eligible candidates, resolving ties to the first index.

**Table 1.** BEACON in the paper, the official code and this project ([beacon_deviations.md](beacon_deviations.md) Sec. 2, 4, 6; [literature_review.md](literature_review.md) Sec. 2).

| Aspect | Paper [1] | Official code (`df4578f`) | This project |
|---|---|---|---|
| Novelty aggregation | mean over the k nearest (eq. 6) | sum (same maximizer) | official sum |
| Archive smaller than k | handling not found in the paper | k clipped to the archive size | official |
| Archive | posterior means at observed inputs | default posterior mean; material presets use observed values | posterior mean |
| Posterior sample | decoupled (pathwise) sampling; discrete candidates scored exhaustively | exact, or approximate pathwise; an automatic option is exact up to 6,000 candidates | exact joint latent sample |
| Kernel | task-dependent (RBF, Matern 5/2, Tanimoto, SAAS) | RBF and Matern 5/2 with automatic relevance determination, Tanimoto | isotropic Matern 5/2 (project subclass) |
| Distance scale | user-defined | raw outcome units | fixed log10 units |
| Selection | arg max | arg max over an availability mask, first index on ties | official, with the project eligibility mask |
| Reachability denominator | all regions (eq. 1) | regions occupied by the dataset | regions occupied by the pool |

BEACON maximizes novelty, not reachability, and first-index tie resolution is not symmetric under relabelling of candidates (Section 9.2). The upstream version used here includes corrections made after publication, and its results are not bit-identical to the paper ([beacon_deviations.md](beacon_deviations.md) Sec. 4); agreement with the paper's numbers was not tested. This work is official-code verification and adaptation, not a reproduction of the published benchmarks.

## 5. Virtual SDL Architecture

### 5.1 Components and information flow

```
Planner --proposal (candidate index)--> Orchestrator --request (one candidate)--> [Fault injection] --> Virtual laboratory
   ^                                     |      ^                                 (fault scenario)      (hidden MD reference)
   |                                     |      |                                                                |
   +------- PlanningContext -------------+      +----------- QC <------ observation or failure ------------------+
                                         |
                                         v
                                      History --(after the campaign)--> Evaluator (reads history and reference values)
```

| Component | Role | Sees reference outcomes |
|---|---|---|
| Pool | candidate table, allowed inputs, unique identifiers and unique encoded inputs | no |
| Planner | Random Search, MaxVar or BEACON; receives only the planning context | no |
| Orchestrator | initial design, budget, eligibility, attempt states, retries, termination | no (one observation per request) |
| Virtual laboratory | recipe check and lookup of the one requested candidate | yes |
| Fault injection | wraps the laboratory in the fault scenario; may withhold or corrupt the returned value | only the requested observation |
| Quality control (QC) | identity, composition, missing, non-finite and non-positive checks | no |
| History | event log and summary | no |
| Evaluator | reachability after the campaign | yes |

The planning context contains the candidate inputs, the indices and outcomes of ACCEPTED observations, the eligibility mask and a decision seed. The planning interface does not expose the reference outcomes; outcome values reach a planner only through accepted observations. The separation is tested by an import test and by altering every unmeasured reference value, which must leave selections unchanged; a positive control changes one observed value ([beacon_deviations.md](beacon_deviations.md) Sec. 10). It is an application-level design within one Python process, not an operating-system sandbox or a security boundary ([virtual_sdl.md](virtual_sdl.md) Sec. 2).

### 5.2 Attempts, faults and retries

An attempt passes through PROPOSED, RUNNING and MEASURED and ends ACCEPTED or REJECTED, or goes from RUNNING to FAILED. Every attempt, including a failed, rejected or repeated one, consumes one unit of the 40-attempt budget.

In the fault scenario each attempt is normal (80%), a *response failure* (10%; no value, FAILED) or an *invalid observation* (10%; NaN, infinity, a missing value, 0 or -1 in one property; REJECTED by QC). The fault depends only on the seed and attempt number, so all methods share it and planner randomness cannot shift it. The rates are assumed. Fault labels are stored separately and are not read by the planner, QC or orchestrator. QC applies no physical range filter, so plausible wrong values would not be detected ([virtual_sdl.md](virtual_sdl.md) Sec. 9, 11).

An unsuccessful attempt is retried immediately if the candidate has an attempt left and budget remains. The orchestrator makes the retry without calling the planner, so a retry involves no model fit. After two unsuccessful attempts a candidate is *exhausted* and never proposed again; accepted candidates are never repeated. The initial phase consists of the 10 shared candidates including their retries.

### 5.3 Termination and failures

Normal terminations are budget completion and pool exhaustion. Too few accepted observations for a model-based planner, a numerical failure of fitting or acquisition, and a software failure end a campaign explicitly, each with its own status. Numerical failures include a failed restart (Section 6.2), non-finite hyperparameters, posterior values, samples or scores, a final objective below the starting one, a final optimizer status other than SUCCESS, jitter of $10^{-4}$ or more reported in warnings outside fitting, an eigendecomposition fallback, and negative variance below $-10^{-8}$; smaller jitter and other warnings are only recorded. There is no fallback to random selection. The history records every decision, state transition and retry decision, the fit diagnostics, and the source, configuration, package versions and input hashes.

## 6. Numerical Verification and GP Fitting Reliability

### 6.1 Verification of the official code and an early-termination problem

The official code was treated as the object under test, with tolerances fixed before execution ([beacon_deviations.md](beacon_deviations.md) Sec. 9-10). The selected official tests passed (51 passed, 15 GPU and slow variants deselected); official benchmarks were not run. On a synthetic two-output fixture, posterior means, latent covariances and the denoised archive agreed with an independent NumPy float64 implementation to 1.3e-15, 3.8e-16 and 8.3e-16. With 5,000 samples from the official exact sampler, mean and covariance errors were at most 0.39 and 0.51 of their bounds, while independent marginal draws would give 9.9 times the covariance bound, so the test detects a missing joint covariance.

Two checks failed. Two copies of one input should receive the same sample value within 0.01 posterior standard deviations plus 1e-6; the largest differences were 3.95e-4 and 3.82e-4 against bounds of 2.31e-4 and 2.04e-4. A post hoc interventional diagnostic supports the hypothesis that the Cholesky jitter of 1e-8, added to the singular covariance and acting in absolute outcome units, contributes to the observed discrepancies for duplicate inputs: the difference had a standard deviation of about 1.45e-4, close to $\sqrt{2 \times 10^{-8}}$, and fell tenfold when the jitter was reduced a hundredfold. The complete cause of the discrepancies was not established. The researcher kept the official sampler, the default jitter, and the failing test with its tolerance, and required unique encoded inputs so that campaigns contain no duplicates. The source-suitability gate is a CONDITIONAL PASS. The official default RBF kernel was numerically unhealthy on the electrolyte encoding and is not used.

During development (seed 100), four conductivity fits of MaxVar decisions passed every health check, yet a refit raised the per-datum objective by about 0.05. The default fit (SciPy L-BFGS-B through BoTorch, `ftol` about 2.2e-9, `gtol` 1e-5) had reported SUCCESS on the relative-reduction test (`CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH`) with a projected gradient of 0.12-0.14 ([fitting_study.md](fitting_study.md) Sec. 4). A pre-registered comparison on 68 named datasets (67 distinct) showed that tighter tolerances alone left two of the four premature stops; by its protocol the problem was declared unresolved and no tolerance change was adopted ([fitting_study.md](fitting_study.md) Sec. 2-3). A fresh L-BFGS-B run from a stalled point did improve the objective. Stagnation of the limited-memory curvature approximation is a possible explanation; it was not tested, and a restart resets more than the optimizer memory.

### 6.2 Bounded restart policy

The policy `bounded_restart`, used by MaxVar and BEACON throughout the benchmark, is ([fitting_study.md](fitting_study.md) Sec. 7; `restart_until_settled` in `scripts/phase1/electrolyte_gp.py`):

1. Initial fit with the BoTorch default, including BoTorch's own retries after optimizer warnings.
2. Restarts r = 1, ..., 5: each a new L-BFGS-B run with default options and empty memory, from the current best hyperparameters, using no random numbers and no experiment budget. Gain: $\Delta_r = J_r - J_{r-1}$.
3. **Failure** (numerical failure; the campaign stops): non-finite objective or hyperparameters; restart status other than SUCCESS; $\Delta_r < -10^{-10}$; or $\Delta_r > 10^{-6}$ after the fifth restart.
4. **Termination:** $-10^{-10} \le \Delta_r \le 10^{-6}$. The best finite state among the initial fit and all restarts is kept, and the health checks of Section 5.3 still apply.

Every fit thus has at least one restart. Status SUCCESS, satisfaction of this rule, first-order stationarity, local optimality and global optimality are distinct properties; the policy is a practical reliability rule and guarantees none of the last three.

*Implementation note.* The code does not explicitly reload the saved best state before each restart; a restart continues from the state left by the previous run. A further restart is executed only after a finite, SUCCESS run with $\Delta_r > 10^{-6}$. Because that run started from the best state, such a gain necessarily makes it the new best, and the saved best state is updated from it. Whenever another restart begins, the fitted parameter state left by the previous run is therefore also the best state so far. The saved best state (the model's `state_dict`: fitted parameters and persistent buffers) is restored on normal termination of the loop and on its handled restart-failure paths. Gradient state, optimizer history (each run starts with empty memory), prediction caches and training/evaluation mode are not part of that saved state, and the library behaviour on mode transitions was not independently inspected, so bitwise equality of all internal model and optimizer state is not claimed. The state at the end of the last optimizer run and the finally retained best state can differ.

### 6.3 Development validation

The policy was validated before the benchmark on development seeds 100-103 under criteria fixed in advance; the benchmark seeds were not used ([fitting_study.md](fitting_study.md) Sec. 7-8).

| Check | Result |
|---|---|
| Scope | 424 decisions, 848 fits, 854 restarts (all SUCCESS), 216 distinct datasets |
| Independent NumPy/SciPy objective | agrees within 1.4e-8 |
| Derivative-free local probe (Nelder-Mead) at each solution | largest improvement 5.1e-7 (threshold 1e-6) |
| Positive control: probe on the four known early stops | 4 of 4 detected (0.050-0.057) |
| Multistart, 20 prior-sampled starts on preselected cases | no start better than the restart solution |
| Posterior, selection and joint-sampling checks | passed |
| Selections compared with the default fit | identical in all 424 decisions |

The severe early stop did not recur in the new histories, so the repair is demonstrated only on the four cases where it was found. Neither probe nor multistart establishes a global optimum.

### 6.4 Test-suite warnings

The full test run recorded in Phase 4 (`results/phase4/pytest_all.log`, all warnings shown) ended with 219 passed, 2 failed (the two identical-input tests) and 5,869 warnings. The category-level classification in the Phase 5A review records is: 5,866 linear-algebra `NumericalWarning`s ("A not p.d., added jitter of 1.0e-08"), all attributed to the synthetic BEACON test file; 2 `FutureWarning`s from a deprecated `torch.jit.script` call at import; and 1 intended `RuntimeWarning` used as a test input. Their distribution over individual tests was not determined. The absence of recorded warnings in benchmark campaigns (Section 8.5) is a fact about what was recorded, not evidence of complete numerical reliability.

## 7. Benchmark Design and Evaluation Metrics

### 7.1 Frozen design

**Table 2.** Benchmark configuration ([benchmark_protocol.md](benchmark_protocol.md) Sec. 2; `configs/benchmark.json`).

| Item | Setting |
|---|---|
| Pool | LiFSI, 208 candidates including SN |
| Methods | Random Search, MaxVar, BEACON (k = 10, denoised archive, exact joint latent sample) |
| GP | independent-output isotropic Matern 5/2, `bounded_restart` fitting |
| Campaign | 10 shared initial candidates, 40 attempts, at most 2 attempts per candidate, immediate retry |
| Scenarios | fault-free; fault-injected (80% normal, 10% response failure, 10% invalid observation) |
| Seeds | 0-19 (development seeds 100-103 excluded) |
| Campaigns | 3 methods x 2 scenarios x 20 seeds = 120 |
| Grids | primary 8x8; sensitivity 5x5 and 10x10 |
| Bootstrap | 10,000 resamples of seeds, generator seed 20261204 |

Within a seed, all methods and both scenarios share the initial candidates, and the methods share the fault type of each attempt number, although the candidate it applies to may differ. Initial design, planner randomness and fault schedule use separate random streams. Seed 0 was fixed in advance as the illustrative seed of Figure 4 (configuration key `representative_seed`). The protocol, configuration and harness were committed (commit `cad1421`) before any benchmark seed was run, and nothing was changed after results were seen. Seeds 0-4 ran first as a technical check, then seeds 5-19; no seed was rerun or replaced. A complete proof that no benchmark seed ran before freezing is not available.

### 7.2 Metrics

An *attempt* is one request to the laboratory, including failed, rejected and repeated requests; an *accepted observation* is an attempt in state ACCEPTED. Let $A_t$ be the set of candidates accepted within attempts 1, ..., t, $\phi_b$ the map from $\mathbf{z}$ to the cells of the b x b grid, and X the pool:

$$R_b(t) = \frac{\left|\{\phi_b(\mathbf{z}(x)) : x \in A_t\}\right|}{\left|\{\phi_b(\mathbf{z}(x)) : x \in X\}\right|}, \qquad \mathrm{AURC}_b = \frac{1}{40}\sum_{t=1}^{40} R_b(t).$$

Only reference values of accepted candidates count, so a measurement error is never a discovery. The denominator is the number of pool-occupied cells (29 for 8x8), not $b^2$. The **primary endpoint** is $R_8(40)$, written R(40). AURC is secondary and includes the initial phase: without faults a between-method AURC difference equals 30/40 of the mean R(t) difference over attempts 11-40, whereas with faults the initial phase has seed-dependent length.

The *fault loss* of a method and seed is $R_{\text{free}}(40) - R_{\text{fault}}(40)$ (likewise for AURC); positive means lower with faults. The secondary *accepted-count analysis* evaluates reachability after n accepted observations, designated n = 30; a campaign with fewer is missing at n. Under faults 18 of 20 seeds reached 30 (seeds 17 and 18 did not).

### 7.3 Statistics

Per method and scenario the analysis reports mean, standard deviation (SD, ddof 1), median and quartiles. Seed-level paired differences are formed for BEACON minus Random and BEACON minus MaxVar in each scenario, and fault-free minus fault-injected for each method. Each is summarized by its mean, the counts of positive, zero and negative seeds, and a percentile bootstrap 95% interval: the seed-level differences are resampled with replacement 10,000 times and the 2.5th and 97.5th percentiles of the resampled means are taken, with linear interpolation between order statistics (the NumPy default quantile method).

There are no significance tests and no multiplicity adjustment, and several contrasts are reported without one being designated in advance. The intervals describe variation over seeds (initial design, planner randomness, fault schedule) on one fixed pool, not over pools or datasets. The number of seeds was not derived from a precision calculation.

## 8. Benchmark Results

All values are transcribed from [benchmark_results.md](benchmark_results.md), which reports the existing Phase 4 analysis tables; the 8x8 means and SDs of Table 3 were also compared with `results/phase4/analysis/summary.csv`. Nothing was recomputed for this report.

All 120 campaigns completed the budget; there was no numerical failure, software failure or insufficient-observation stop. A separate verification script passed all checks, including recomputation of the metrics from the raw CSV, the shared initial lists and fault schedules, 4,800 attempts checked for disallowed selections, the analysis and bootstrap, and identical decisions when the six seed-0 campaigns were rerun. It was written in the same development process and is not an external audit.

### 8.1 Primary endpoint and trajectories

**Table 3.** R(40) and AURC on the 8x8 grid, mean (SD) over 20 seeds.

| Condition | Method | R(40) | AURC |
|---|---|---|---|
| fault-free | Random | 0.614 (0.052) | 0.400 (0.036) |
| fault-free | MaxVar | 0.697 (0.052) | 0.437 (0.038) |
| fault-free | BEACON | 0.671 (0.040) | 0.416 (0.026) |
| fault-injected | Random | 0.550 (0.053) | 0.351 (0.037) |
| fault-injected | MaxVar | 0.628 (0.066) | 0.380 (0.042) |
| fault-injected | BEACON | 0.572 (0.055) | 0.356 (0.036) |

After the initial phase, mean 8x8 reachability was 0.266 without and 0.259 with faults, identical across methods within a condition.

![Figure 1](../results/phase4/figures/figure1_reachability_attempts.png)

**Figure 1** (`figure1_reachability_attempts.png`). Reachability on the primary 8x8 grid (fraction of the 29 pool-occupied cells that contain at least one accepted candidate) against experiment attempts for Random Search, MaxVar and BEACON, without faults (left) and with injected faults (right; 80% normal, 10% response failure, 10% invalid observation). Every attempt, including a failed, rejected or retried one, counts against the 40-attempt budget. Lines are means (not medians) over seeds 0-19; bands span the 25th-75th percentiles across seeds and are not confidence intervals. The primary endpoint is the value at attempt 40. The vertical line marks attempt 10: without faults it ends the shared initial selections; with faults, retries can extend the initial phase beyond it, so the line does not necessarily mark its end. Where lines coincide, only the line drawn last is visible. Outcomes are OEDB MD computations, not experimental measurements.

### 8.2 Paired comparisons

**Table 4.** Paired differences on the 8x8 grid: mean, percentile bootstrap 95% interval, and seeds with a positive/zero/negative difference (n = 20).

| Comparison | Condition | R(40) | AURC |
|---|---|---|---|
| BEACON - Random | fault-free | +0.057 [0.026, 0.086] 13/4/3 | +0.016 [0.001, 0.031] 14/0/6 |
| BEACON - Random | fault-injected | +0.022 [-0.012, 0.053] 12/3/5 | +0.005 [-0.010, 0.019] 10/1/9 |
| BEACON - MaxVar | fault-free | -0.026 [-0.052, 0.000*] 5/4/11 | -0.021 [-0.034, -0.007] 5/1/14 |
| BEACON - MaxVar | fault-injected | -0.055 [-0.086, -0.024] 3/4/13 | -0.024 [-0.038, -0.009] 3/1/16 |

\* The stored upper end, 1.1e-17, is numerically zero to floating-point precision. Each paired difference is an integer cell-count difference divided by 29, so a resampled mean of 20 differences is S/580 for an integer sum S. With 10,000 resamples and linear interpolation, the 97.5th percentile lies at zero-based position 9,749.025 and equals (39 S<sub>9749</sub> + S<sub>9750</sub>)/23,200, where S<sub>i</sub> are the sorted resampled sums. The existing Phase 4 closure record (`results/phase4/closure_diagnostics.log`, lines 163-166) reports both bracketing sums as 0, so for the recorded resamples the endpoint is exactly zero. No execution-time hash of the diagnostic's source was recorded; other bootstrap seeds need not give the same endpoint, and the Monte Carlo stability and actual coverage of the intervals were not evaluated. The interval reaches zero; it neither excludes zero nor extends above it, and it does not show equivalence.

Without faults, BEACON reached more cells than Random Search: +0.057 is 5.7 percentage points of the 29 reachable cells, about 1.7 cells, not a relative improvement of 5.7%. With faults the estimate was smaller and its interval included zero; no paired contrast between conditions was reported. BEACON did not outperform MaxVar in either condition: the fault-free interval reaches zero and the fault-injected interval lies below zero.

**Table 5.** Fault loss on the 8x8 grid (fault-free minus fault-injected; positive means lower with faults).

| Method | R(40) | AURC |
|---|---|---|
| Random | +0.064 [0.036, 0.091] 16/1/3 | +0.049 [0.031, 0.066] 18/0/2 |
| MaxVar | +0.069 [0.050, 0.088] 17/2/1 | +0.057 [0.043, 0.072] 20/0/0 |
| BEACON | +0.098 [0.074, 0.121] 18/2/0 | +0.060 [0.050, 0.071] 20/0/0 |

All methods lost mean coverage under faults. The mean R(40) loss was numerically largest for BEACON; a comparison of losses between methods was not pre-specified and is not claimed.

![Figure 2](../results/phase4/figures/figure2_final_aurc_paired.png)

**Figure 2** (`figure2_final_aurc_paired.png`). Final reachability R(40) (primary endpoint, left column) and AURC, the mean of R(t) over all 40 attempts (secondary, right column), on the 8x8 grid for Random Search, MaxVar and BEACON, seeds 0-19. Top: one point per seed and the group **median** (black line); fault-free groups on the left and fault-injected groups on the right of each panel. Points are spread by evenly spaced offsets along the categorical axis only; their vertical positions are the plotted values. Vertical axes do not start at zero and differ between panels; the tables report means, not these medians. Bottom: per-seed paired differences (grey), their **mean** (diamond) and the percentile bootstrap 95% interval of the mean (10,000 resamples of seeds, n = 20 in every row), unadjusted for multiplicity; here the offsets are vertical, along the comparison axis only. Horizontal scales differ between columns. For the fault-free BEACON minus MaxVar R(40) interval, the upper endpoint is numerically zero to floating-point precision. An interval that includes zero does not show equivalence, and fault losses were not contrasted between methods. Outcomes are OEDB MD computations.

### 8.3 Operational outcomes

Each method ran 20 fault campaigns with 800 attempts: 653 accepted (0.816), 71 response failures and 76 invalid observations; 115 retries, 86 successful (0.748); 29 exhausted candidates. Of 118 unsuccessful first attempts, 115 were retried and 3 fell on attempt 40, where no retry was possible. Over all 120 campaigns there were 0 budget violations, 0 reselections of accepted candidates, 0 selections of exhausted or unknown candidates, 0 immediate-retry violations and 0 computational or software failures; without faults all 2,400 attempts were accepted.

The three methods have identical fault-condition counts. The Phase 4 verification (`results/phase4/final_verify.log`) checked directly that the methods share a common fault schedule in every seed, that all 2,400 fault-campaign attempts follow the seeded rule and end in the prescribed state (normal response ACCEPTED, response failure FAILED, invalid observation REJECTED), that every campaign completed the 40-attempt budget, that fault-free campaigns had no failures, and that unsuccessful candidates were retried at once and exhausted or accepted candidates never selected again. It follows by deduction that within each seed the sequence of attempt states, and hence the accepted count, is the same for the three methods; equality of the retry, successful-retry and exhausted-candidate counts additionally depends on the common retry and exhaustion policy. These per-seed sequences were not tallied separately across methods. A shared schedule alone would not guarantee this. The data therefore contain 20 fault schedules applied to three methods, not 60 independent fault samples. These results concern *software robustness*, the handling of faults as specified, not *optimization robustness*, which decreased for all methods (Table 5). Whether a retry succeeds is set by the schedule, and without a no-retry control the retry success rate says nothing about a benefit of retrying.

![Figure 3](../results/phase4/figures/figure3_operations.png)

**Figure 3** (`figure3_operations.png`). Operational outcomes of Random Search, MaxVar and BEACON without faults (free) and with injected faults (80/10/10), 20 seeds per method and condition, budget 40 attempts. Left: mean attempts per campaign that were accepted, lost to a response failure or rejected as invalid ("Budget not used" is zero in every group). Middle: mean retries, successful retries (a subset of the retries) and exhausted candidates per campaign; fault-free campaigns had no retries. This panel distinguishes its series by colour and bar order only. Right: termination status; all campaigns completed the budget. The three fault-injected groups are identical: the verification confirmed common fault schedules keyed by seed and attempt number, the prescribed final state of every fault-campaign attempt (normal response accepted, response failure failed, invalid observation rejected) and completion of the full 40-attempt budget, and identical counts follow from these by deduction together with the common retry and exhaustion policy (Section 8.3). A shared schedule alone would not guarantee this, and the groups are not independent fault samples. The figure describes how injected faults were handled; it shows neither a benefit of retrying nor a difference between methods in fault sensitivity or exploration performance.

### 8.4 Grid sensitivity and accepted-count analysis

**Table 6.** Paired R(40) differences on the three grids (mean and bootstrap 95% interval).

| Comparison | Condition | 5x5 | 8x8 | 10x10 |
|---|---|---|---|---|
| BEACON - Random | fault-free | +0.064 [0.032, 0.096] | +0.057 [0.026, 0.086] | +0.036 [0.003, 0.069] |
| BEACON - Random | fault-injected | +0.043 [0.004, 0.082] | +0.022 [-0.012, 0.053] | +0.024 [-0.015, 0.064] |
| BEACON - MaxVar | fault-free | -0.068 [-0.089, -0.046] | -0.026 [-0.052, 0.000*] | -0.001 [-0.030, 0.024] |
| BEACON - MaxVar | fault-injected | -0.100 [-0.143, -0.050] | -0.055 [-0.086, -0.024] | -0.016 [-0.049, 0.019] |

The mean BEACON minus MaxVar difference was negative on all grids in both conditions. Its size and clarity depended on resolution: largest on 5x5, with no clear difference on 10x10, which does not show equivalence. Two secondary point estimates favour BEACON over MaxVar: fault-injected AURC on 10x10 (+0.0003 [-0.012, 0.013]) and fault-free reachability at 30 accepted observations on 10x10 (+0.007 [-0.016, 0.030]).

**Table 7.** 8x8 reachability at 30 accepted observations (secondary).

| | Random | MaxVar | BEACON |
|---|---|---|---|
| fault-free (n = 20) | 0.545 | 0.595 | 0.569 |
| fault-injected (n = 18) | 0.534 | 0.605 | 0.548 |
| paired loss (18 common seeds) | +0.010 [-0.025, 0.044] | -0.008 [-0.036, 0.021] | +0.021 [0.002, 0.040] |

Fault-condition values and losses at 30 accepted observations describe the 18 seeds that reached that count. The losses were generally smaller than at 40 attempts, but the analysis uses a different criterion and seed set and does not decompose the loss causally. That fewer valid observations contributed to the loss is a hypothesis; the accepted candidates also differ between conditions. For BEACON a loss remained on 5x5 (0.036 [0.004, 0.071]) and 8x8, and the 10x10 estimate was close to zero (0.000 [-0.023, 0.024]). Ratios between the two analyses are not attenuation estimates.

![Figure S1a](../results/phase4/figures/figureS1_reachability_5x5.png)

**Figure S1a** (`figureS1_reachability_5x5.png`). Secondary grid-sensitivity analysis: reachability on the 5x5 grid (fraction of the 14 pool-occupied cells that contain at least one accepted candidate) against experiment attempts for Random Search, MaxVar and BEACON, without faults (left) and with injected faults (right; 80% normal, 10% response failure, 10% invalid observation). Every attempt, including a failed, rejected or retried one, counts against the 40-attempt budget. Lines are means over seeds 0-19; bands span the 25th-75th percentiles across seeds and are not confidence intervals. The vertical line marks attempt 10: without faults it ends the shared initial selections; with faults, retries can extend the initial phase beyond it. Outcomes are OEDB MD computations.

![Figure S1b](../results/phase4/figures/figureS1_reachability_10x10.png)

**Figure S1b** (`figureS1_reachability_10x10.png`). Secondary grid-sensitivity analysis: reachability on the 10x10 grid (fraction of the 37 pool-occupied cells that contain at least one accepted candidate) against experiment attempts for Random Search, MaxVar and BEACON, without faults (left) and with injected faults (right; 80% normal, 10% response failure, 10% invalid observation). Every attempt, including a failed, rejected or retried one, counts against the 40-attempt budget. Lines are means over seeds 0-19; bands span the 25th-75th percentiles across seeds and are not confidence intervals. The vertical line marks attempt 10: without faults it ends the shared initial selections; with faults, retries can extend the initial phase beyond it. The MaxVar and BEACON means nearly coincide and partly hide each other; this is not evidence of statistical equivalence. Outcomes are OEDB MD computations.

![Figure S2](../results/phase4/figures/figureS2_accepted_count.png)

**Figure S2** (`figureS2_accepted_count.png`). Secondary analysis: 8x8 reachability against the number of accepted observations (top) and the number of seeds contributing at each count (bottom) for Random Search, MaxVar and BEACON, without faults (left) and with injected faults (right; 80/10/10). Lines are means and bands the 25th-75th percentiles over contributing seeds, not confidence intervals. The vertical line marks the designated count of 30. The "20 seeds" in the figure title is the number of benchmark seeds; it does not mean that 20 seeds contribute at every count. Without faults 20 seeds contribute; with faults 20 contribute up to 28 accepted observations, 18 at 30 (seeds 17 and 18 are missing) and 1 at the right-most point. Changes across accepted counts may therefore reflect both exploration progress and changes in the contributing seed set, and comparisons at a given count are conditional on the seeds contributing there. Each seed ends with the same number of accepted observations under all three methods, a deduction from the verified common fault schedules, the verified fault-to-final-state correspondence and the completed 40-attempt budgets (Section 8.3); the contributing seed sets are therefore identical across methods at every count, and the lower-panel lines coincide. The contributing seed sets were not tallied separately across methods. This analysis uses a different criterion from the 40-attempt endpoint and is not a causal decomposition of the fault loss.

### 8.5 Numerical and selection diagnostics

**Table 8.** GP and selection diagnostics of the model-based planners.

| | MaxVar free | MaxVar faults | BEACON free | BEACON faults |
|---|---|---|---|---|
| Model-based decisions | 600 | 485 | 600 | 485 |
| Fit records (decisions x 2 outputs) | 1,200 | 970 | 1,200 | 970 |
| Fit records with 1 / 2 restarts | 1,188 / 12 | 968 / 2 | 1,192 / 8 | 962 / 8 |
| Recorded warnings, unhealthy fits, non-SUCCESS restarts | 0 | 0 | 0 | 0 |
| Decisions with tied best candidates | 580 (96.7%) | 460 (94.8%) | 0 | 0 |
| Mean / maximum tied candidates | 8.4 / 19 | 9.0 / 19 | 1.0 / 1 | 1.0 / 1 |

**Counting units.** A fit record is one output GP at one model-based decision of one campaign: 2,170 decisions x 2 outputs = 4,340 records (retries do not refit; Random fits nothing). They cover 4,092 distinct combinations of an ordered accepted-observation list and an output, because the campaigns of a seed start from shared data and a decision after an exhausted candidate sees unchanged data. They are neither independent datasets nor independent experiments. All 4,370 restart runs ended SUCCESS, and every record satisfied the termination rule.

**Objective gains.** The gain of a fit is the kept objective minus the initial-fit objective. It exceeded 1e-6, meaning a second restart was needed, in 30 records (29 distinct combinations), and reached at least 0.01 in 12 records (11 distinct). The largest gain was 0.078326 (fault-free BEACON, seed 19, attempt A020, conductivity output, n = 19), almost entirely from the first restart. All 12 records with a gain of at least 0.01, on both outputs and in both planners, had an initial run that ended with SUCCESS on the relative-reduction test. Unlike the development cases of Section 6.1, the projected gradient at the end of the initial fit was not recorded in the benchmark. The gains are measured by the restart rule itself; no independent probe or multistart was run on benchmark data.

**Final gradients.** Of the 4,340 kept states, 19 have a largest projected gradient above 1e-3 and one above 1e-2: 0.0196 in fault-free BEACON, seed 10, attempt A031, viscosity output, a different case from the largest gain. Its second restart gained 2.0e-9, ended SUCCESS on the relative-reduction test and satisfied the rule. The development protocol lists values above 1e-2 for review without treating them as failures. Their stationarity and any effect on decisions are unresolved.

**Solvents.** MaxVar accepted all 26 solvents in each of its 40 campaigns. Mean distinct accepted solvents were 24.7 and 22.1 for BEACON and 21.6 and 19.2 for Random (without and with faults). In the sequential phase, the frequency of selecting a not-yet-observed solvent was 0.585 and 0.769 for MaxVar, 0.540 and 0.610 for BEACON, and 0.438 and 0.485 for Random.

### 8.6 Illustrative seed

![Figure 4](../results/phase4/figures/figure4_property_space.png)

**Figure 4** (`figure4_property_space.png`). Accepted candidates of a pre-specified illustrative seed (seed 0) for Random Search, MaxVar and BEACON (columns), without faults (top) and with injected faults (bottom). Axes: log10(conductivity / 1 mS/cm) and log10(viscosity / 1 mPa.s) of the OEDB MD values. Grey: all 208 pool candidates; squares: accepted in the initial phase; circles: accepted in the sequential phase. Failed and rejected attempts are not shown. Thin lines: the 8x8 grid with equal-width cells between the pool bounds; the R(40) in each panel title is the fraction of the 29 pool-occupied cells reached. A single seed does not describe average behaviour and is not evidence about fault effects or method ranking. In this seed R(40) is higher with faults than without for Random (0.552 against 0.517) and for MaxVar (0.724 against 0.690), unlike the 20-seed means.

In seed 0, all 30 model-based MaxVar selections without faults were at a molality bound (0.5 or 4.0 mol/kg). With faults, all 28 planner-phase attempts of MaxVar were at a bound: 25 new acquisition decisions and 3 retries, which repeat a candidate and are not new decisions. Without faults, 18 of 30 BEACON selections were at a bound. The decisions of a campaign are sequential and not independent. Posterior variance is not guaranteed to be largest at a bound, although with this kernel and these observation patterns it can tend to be. The counts are transcribed from [benchmark_results.md](benchmark_results.md) Sec. 8; other seeds were not tallied.

## 9. Scientific Discussion

This section labels statements as observations (O), deductions (D) or hypotheses (H).

### 9.1 Exploration performance and problem structure

(O) BEACON improved on Random Search without faults but stayed below MaxVar on the primary endpoint, with a gap largest on the coarsest grid and no clear difference on the finest. (O) Mean fault-free Random R(40), 0.614, is close to the analytic expected 8x8 coverage of 40 uniform draws without replacement, about 0.6028 (stored as 0.6027702566356532 for the LiFSI log10 8x8 grid in `results/audit/oedb_audit.json`; [data_audit.md](data_audit.md) Sec. 5), which shows how much a 40-attempt budget already covers in this pool. Fault-free Random Search draws 40 distinct candidates under this uniform without-replacement design, and all its observations were accepted; the analytic expression applies under these idealized assumptions and not directly to the fault-injected campaigns or the model-based methods. The agreement is not proof that the implementation is correct.

(H) Features of the problem may favour a variance-driven baseline. MaxVar spread its selections over all solvents, and with two strongly correlated log10 outcomes (Section 3.4), visiting many solvents may already visit many occupied cells; in seed 0 it also chose boundary molalities. BEACON maximizes a novelty distance that is related to grid reachability but is not the same objective. None of these explanations was tested, and the representation, kernel and objective were not varied. The result therefore does not show that BEACON is inferior in general, or that another representation would change the ranking.

### 9.2 Categorical representation and exchangeability

(D) Under one-hot inputs with an isotropic length scale within each output GP, solvents without accepted observations are exchangeable under the posterior: the pool is closed under relabelling them, the kernel depends only on solvent equality and molality difference, and the fitted hyperparameters, constant mean and uniform diagonal jitter do not depend on their labels.

Posterior exchangeability, symmetry of the score distribution and symmetry of selection probabilities are different statements. The score distribution is symmetric if, in addition, the archive and acquisition rule are unchanged by the relabelling. Equal selection probability for two such solvents at equal molality further requires an eligibility mask unchanged by swapping them, symmetric tie handling (seeded uniform tie-breaking for MaxVar) and idealized random numbers; for BEACON it also requires an almost surely unique maximizer or a permutation-symmetric tie rule, whereas the implementation uses first-index arg max. (O) No tied BEACON decision was recorded, but that does not show ties are impossible, and continuous sampled scores alone do not guarantee a unique maximizer. Under faults, an exhausted candidate of an unobserved solvent can break the mask condition for relabellings involving that solvent. Each seeded decision is deterministic; these are distributional statements.

(D) For fixed accepted inputs and fitted kernel and likelihood hyperparameters in standardized output space, the latent posterior variance does not depend directly on the observed output values. Transforming the variance back to log10 outcome space introduces the squared output-standardization scale (Section 3.2), which is common to all candidates for a given output and therefore preserves the variance symmetry. Under the isotropic kernel, homoscedastic noise and uniform diagonal jitter, a relabelling of solvents that preserves the set of accepted training inputs also preserves the relevant posterior covariance structure. Solvents with identical accepted molality patterns, including solvents with no accepted observations, therefore have equal latent posterior variances at the same molality in exact arithmetic; equal variances in both outputs give equal MaxVar sums, and for MaxVar selection this matters only when both corresponding candidates are eligible. Observed outcomes can affect the fitted hyperparameters, and the standardization scale depends on the accepted observations, so the posterior variance is not unconditionally independent of observed outcomes. Posterior means and joint posterior distributions need not be symmetric for observed solvents even when their variances coincide; whether they are depends also on the observed outcomes. This provides a mathematical mechanism that can produce MaxVar ties, but the causes of individual observed ties were not established, and the numerical tie tolerance (relative 1e-9, Section 4.3) is distinct from exact equality. (O) Without faults, 580 of 600 MaxVar decisions had ties and 249 selected an already observed solvent, so at least 580 + 249 - 600 = 229 decisions did both. This lower bound follows from the two counts; it does not establish the causes or the membership of the individual tie sets. MaxVar is nevertheless not plain random search: it accepted every solvent in every campaign and selected unobserved solvents more often than Random.

### 9.3 Numerical reliability in sequential exploration

(O) In the benchmark, restarts raised the objective by at least 0.01 in 12 fit records after the default fit had reported SUCCESS. In sequential design such silent differences can propagate, because the fitted model selects the next experiment and that experiment enters every later fit. (D) An optimizer status, and even a satisfied termination rule, is therefore weaker evidence than it appears; the optimizer message, restart gains and projected gradient deserve to be recorded with it. (O) In development validation the restart policy changed no selection in 424 decisions; on benchmark seeds no default-fit control was run, so its effect on benchmark selections and performance is unknown. The decision effect of the large-gradient states is unresolved, and no exploration benefit of restarts is claimed.

### 9.4 Operational reliability and experimental efficiency

(O) The fault-handling design kept every campaign within its rules: unsuccessful attempts were recorded with their cause, and invalid values never reached a planner. In each method's fault campaigns, 115 of 118 first failures were retried because budget remained, 3 first failures occurred at attempt 40 and were not retried (budget termination, not exhaustion), and 29 candidates failed on both permitted attempts and were exhausted. (D) Within a fixed attempt budget, faults reduce the number of valid observations, so a comparison under faults reflects both search behaviour and reduced data. (H) That this reduction contributed to the coverage loss is plausible, but the accepted-count analysis cannot show it. The design supports no claim of different fault sensitivity between methods or of a benefit of retrying.

### 9.5 Implications for future SDL research

The following are proposals, not results. GP-based exploration in a physical SDL should record optimizer diagnostics at every decision and define in advance which of them stop a campaign. Benchmarks of exploration methods should state whether the input representation makes untested categories exchangeable, because ties and selection behaviour depend on it. Analyses conditioned on accepted observations should report the number of contributing replicates at each point. From a process systems engineering perspective, the virtual laboratory interface (one candidate per request, explicit states, an attempt budget) could be coupled to more realistic measurement and failure models before hardware is involved.

## 10. Limitations and Future Research

### 10.1 Limitations

- **Data.** OEDB MD computations without uncertainty estimates, not experimental observations; local file version unverified; the difference from the published correlation unresolved; the physical meaning of some entries (for example SN at 298 K) not checked.
- **Problem instance.** One fixed finite pool of 208 candidates from one salt at one temperature, chosen with full-pool audit statistics; 40 attempts cover 19% of it.
- **Representation and model.** One-hot inputs without chemical similarity; one length scale per output GP fixes the relative influence of solvent and molality; independent outputs despite strong correlation; GP predictive adequacy and calibration not assessed.
- **Deterministic lookup and probabilistic GP.** The laboratory's normal lookup outcomes are deterministic, but the GP uses a nonzero observation-noise model; the noise term and the posterior-mean archive may smooth accepted outcomes. The effect of these modelling choices on the comparative exploration performance was not evaluated, and the fitted noise parameter is not an independently established physical measurement-noise magnitude.
- **Evaluation.** Reachability depends on grid resolution and pool bounds; the grid origin was not varied.
- **Fault model.** Two detectable fault types with assumed, independent per-attempt rates, independent of the candidate; no drift, correlated faults or plausible wrong values; no no-retry control.
- **Statistics.** 20 paired seeds without a precision calculation; several contrasts without multiplicity adjustment; inference limited to seed variation on one pool; the accepted-count analysis conditional on 18 seeds under faults; the Monte Carlo stability of the bootstrap intervals across resampling seeds not evaluated and their actual coverage at n = 20 not established; the exact-zero endpoint explanation (Table 4) concerns the recorded resamples only.
- **Numerics.** Two identical-input test failures and a CONDITIONAL PASS source-suitability gate; the enforced uniqueness of encoded pool inputs keeps exact duplicate inputs out of campaigns but does not remove the underlying duplicate-input numerical mechanism, whose effect on BEACON's exploration behaviour has not been separately established; unresolved cause of the early stops, stationarity of large-gradient states, their decision effect and global optimality of hyperparameters.
- **Software and validation.** No physical laboratory, instrument model, checkpoint or resume; application-level information separation; implementation, verification and review within the same AI-assisted process, without independent external validation or reproduction.

### 10.2 Future research

Possible directions, none carried out: molecular or physicochemical solvent descriptors; alternative categorical kernels, for example an exchangeable categorical kernel combined with a Matern kernel on molality; representation-sensitive comparisons of exploration methods; further candidate pools and electrolyte families; studies of how fitting differences change decisions; realistic measurement noise and failure models; and interfaces to physical laboratories.

## 11. AI-Assisted Research Workflow and Reproducibility

### 11.1 Disclosure

The project followed a researcher-directed, AI-assisted development workflow. The researcher established the research objectives, evaluated and approved methodological proposals, defined the acceptance criteria through iterative discussion, and directed corrections when issues were identified.

AI coding agents assisted with research planning, implementation, test development, approved numerical experiments, analysis and documentation. Verification routines were developed within the same AI-assisted development process.

The subsequent scientific critical-thinking, statistical and integrated review stages were also AI-assisted and researcher-directed. They should not be interpreted as independent human peer review or external validation.

### 11.2 Process and reproducibility

The work proceeded in phases, each closed by a researcher decision: data audit, official-code verification, virtual SDL, fitting reliability and fault handling, benchmark, and review and documentation. Scientific choices (pool, representation, kernel, metrics, fault rates, seeds, fitting policy) were the researcher's. Verification criteria were written before the runs they governed, and failed criteria were reported rather than relaxed. [agentic_log.md](agentic_log.md) keeps the recorded decisions, failures and corrections, including the two failing tests, the CONDITIONAL PASS gates, the unresolved tolerance study and errors made by the AI agent. Several AI sessions do not constitute independent verification.

Reproducibility evidence:

- The protocol and configuration were frozen in a commit before the benchmark seeds; histories store the commit, a source hash, the configuration hash, package versions and input file hashes ([benchmark_results.md](benchmark_results.md) Sec. 1).
- The environment is recorded in `environment.yml` and a hash-pinned lock file for the packages added during the project: Python 3.12.16 on Windows 11, torch 2.15.0+cpu, botorch 0.18.1, gpytorch 1.15.2, numpy 2.5.5, pandas 3.1.2, scipy 1.18.1.
- Rerunning the six seed-0 campaigns gave identical decisions, and a repeated analysis gave identical tables, both in the original environment.
- Hash comparisons confirmed that raw data, the official BEACON clone, the frozen configuration and protocol, and existing results stayed unchanged during the documentation work.

Limits: the repository has not been reproduced by an external researcher or tested in a clean environment, and only part of the environment is hash-locked. Campaign histories, analysis tables and figures are not tracked by Git and cannot be compared from a clone. The project license, redistribution rights for OEDB data and derived files, attribution and the choice of published result files remain open (Phase 5C).

## 12. Conclusions

**RQ1.** On a 208-candidate LiFSI pool of OEDB MD values, with an isotropic Matern 5/2 GP on one-hot solvent and normalized molality and 40 attempts, BEACON reached more primary-grid cells than Random Search without faults (+0.057 [0.026, 0.086]) but had lower mean reachability than MaxVar on the primary endpoint in both conditions (-0.026 [-0.052, 0.000], an interval reaching zero; with faults -0.055 [-0.086, -0.024]). The BEACON-MaxVar difference depended on grid resolution; no clear difference on 10x10 does not show equivalence.

**RQ2.** Under the assumed 80/10/10 fault condition, all methods lost mean coverage; the BEACON minus Random interval included zero, and BEACON remained below MaxVar on the primary endpoint. Differences in fault sensitivity were not tested, and the accepted-count analysis does not decompose the loss.

**RQ3.** All 120 campaigns completed their budget without budget violation, disallowed selection, retry violation, computational failure or software failure; the pipeline handled the injected, detectable faults as specified.

In addition, the official BEACON code was verified on the components used and adapted without source changes, with two documented test failures. During development the default GP fitting procedure sometimes reported successful termination despite substantial residual projected gradients and further objective improvement under restart; a bounded-restart policy was adopted and validated on development data without a guarantee of stationarity or optimality. The categorical representation makes untested solvents exchangeable under the posterior and gives solvents with identical accepted molality patterns equal latent posterior variances at equal molality for given fitted hyperparameters; this provides a mathematical mechanism that can produce MaxVar ties, although the causes of individual observed ties were not established, and it motivates studies with chemically informed representations. All conclusions are conditional on one computational pool, one representation, an assumed fault model and 20 seeds, and the work has not been independently validated.

## 13. References

### 13.1 External sources

1. W.-T. Tang, A. Chakrabarty and J. A. Paulson, "BEACON: a Bayesian optimization inspired strategy for efficient novelty search", *Digital Discovery*, 2026, **5**, 3116-3127. DOI: 10.1039/d6dd00123h.
2. K. Nakamura, N. Takenaka, M. Hanai, Y. Oikawa, R. Tamura, K. Tsuda, M. Nakayama, J. Shiomi and A. Yamada, "Open electrolyte database generated via an automated molecular dynamics simulation framework", *npj Computational Materials*, 2026, **12**, 215. DOI: 10.1038/s41524-026-02093-y.
3. Paulson, Muthyala and Peng, "Toward multimodal AI copilots for self-driving electrochemical labs", *Joule*, 2026, **10**, 102277 (preview commentary). DOI: 10.1016/j.joule.2025.102277. Author initials were not recorded in the project files.
4. PaulsonLab, BEACON source code, https://github.com/PaulsonLab/BEACON, commit `df4578f2518cc1da0d5eda627b26b96439d5b9af`, MIT license. Used unmodified; the separately archived release was not checked.
5. Open Electrolyte Database, https://oedb.jp. Data version, license and download source as reported by the researcher; not independently verified.

Software: PyTorch 2.15.0+cpu, BoTorch 0.18.1, GPyTorch 1.15.2, linear_operator 0.6.1, SciPy 1.18.1 (L-BFGS-B), NumPy 2.5.5, pandas 3.1.2. Bibliographic references for these packages were not added because they were not verified within the project.

### 13.2 Project evidence

| Document | Content used here |
|---|---|
| [benchmark_protocol.md](benchmark_protocol.md), `configs/benchmark.json` | frozen questions, design, metrics and statistics |
| [benchmark_results.md](benchmark_results.md) | benchmark values, diagnostics and figure captions |
| [data_audit.md](data_audit.md) | data provenance, pool selection, correlations and grids |
| [literature_review.md](literature_review.md) | definitions and statements from the BEACON, OEDB and Joule papers |
| [beacon_deviations.md](beacon_deviations.md) | official-code audit, deviations, Phase 1 verification and Gate 2 |
| [fitting_study.md](fitting_study.md) | early-termination study, bounded restart policy and its validation |
| [virtual_sdl.md](virtual_sdl.md) | architecture, states, faults, retries and development-seed verification |
| [RESEARCH_PLAN.md](../RESEARCH_PLAN.md) | research plan, formulation and research-question correspondence |
| [agentic_log.md](agentic_log.md) | decisions, corrections and failures during development and review |
| `results/phase4/` (not tracked) | campaign histories, analysis tables, verification and test logs (including `final_verify.log` and `closure_diagnostics.log`), figures |
| `results/audit/oedb_audit.json` (not tracked) | Phase 0 audit values, including the analytic expected uniform coverage |
| `results/phase5/reviews/` (not tracked) | AI-assisted review records and researcher assessments |
