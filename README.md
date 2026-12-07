# Virtual SDL: Behavior-Space Exploration and Operational Reliability for Electrolyte Discovery

A software-level virtual self-driving laboratory (SDL) for liquid electrolytes. It compares three exploration methods, Random Search, a maximum-variance baseline (MaxVar) and BEACON, with and without injected measurement faults. This is a research portfolio snapshot. It has not been peer reviewed or independently validated, and it is neither a journal submission nor production software.

**Author:** Hyungjun Kim, who directed the project and is responsible for its scientific content and conclusions.

**Repository:** https://github.com/qpalzm4394/virtual-sdl-beacon

## 1. Overview

**Question.** SDLs need decision methods that learn which combinations of properties are attainable, not only which candidate is best, and software that keeps working when measurements fail. BEACON frames the first need as novelty search over an outcome ("behavior") space, scored by *reachability*, the fraction of outcome regions reached within a budget.

**Data.** The laboratory is a lookup of values from the Open Electrolyte Database (OEDB), which holds molecular dynamics (MD) computations at 298 K. The candidate pool is 208 LiFSI electrolytes: 26 solvents at 8 molalities (0.5 to 4.0 mol/kg). The two outcomes are ionic conductivity and viscosity, analysed as log10 values. **These are MD computations, not experimental measurements.** Planners see only the candidate inputs (solvent and molality) and the outcomes of accepted observations. The hidden reference outcomes are read only by the virtual laboratory and the evaluator. This separation is an application-level design in one Python process, not a security boundary.

**Scope.** This is official-code verification and adaptation, a numerical study of Gaussian process (GP) fitting, a virtual SDL with detectable injected faults, and a frozen benchmark. It does not propose a new BEACON algorithm, controls no physical laboratory, does not discover or validate electrolytes, and does not reproduce the published BEACON benchmarks.

## 2. Virtual SDL Framework

A planner proposes one candidate. The orchestrator requests it from the virtual laboratory, optionally through a fault-injection layer. A quality-control (QC) step accepts or rejects the result, the history records everything, and an evaluator computes reachability after the campaign.

**Methods.**

- *Random Search* chooses uniformly among eligible candidates.
- *MaxVar* (a project baseline) chooses the candidate with the largest summed GP posterior variance of the two outcomes.
- *BEACON* draws one joint posterior sample and maximizes a distance-based novelty score against the posterior means at accepted inputs, with k = 10. Acquisition and novelty scoring use the official BEACON source at commit `df4578f`, which is not modified.

The GP configuration is project-specific. MaxVar and BEACON share the same GP model, with independent outputs on one-hot solvent plus normalized molality. Its kernel is set in a project-side subclass of the official BEACON class: an isotropic Matern 5/2 kernel with one length scale per output GP. The official Matern option instead uses automatic relevance determination with one length scale per input dimension. The behavior space is fixed in advance as log10 conductivity and log10 viscosity, and novelty distances are Euclidean in these units. These choices and the other deviations from the paper and the official defaults are documented in [docs/beacon_deviations.md](docs/beacon_deviations.md). The representation and kernel were not varied in the benchmark. The GP is fitted with a bounded-restart policy, a practical reliability rule that guarantees neither stationarity nor local or global optimality.

**Operational fault handling.** Every attempt, including a failed one, consumes one unit of a 40-attempt budget. In the fault scenario each attempt is normal (80%), a response failure with no value (10%) or an invalid observation such as NaN, a missing value or a non-positive value (10%). These rates are assumed. QC rejects invalid values, so they never reach a planner. An unsuccessful attempt is retried immediately without calling the planner (no model fit), up to two attempts per candidate. A twice-unsuccessful candidate is exhausted and never proposed again. Numerical failures stop a campaign with an explicit status, and there is no fallback to random selection.

**Paired benchmark.** Three methods x two scenarios (fault-free, fault-injected) x 20 seeds gives 120 campaigns of 40 attempts, frozen before any benchmark seed ran. Within a seed all methods share the same 10 initial candidates, and the methods share the fault schedule. The primary endpoint is reachability R(40) on an 8x8 log10 outcome grid, the fraction of the 29 pool-occupied cells reached by accepted candidates. The 5x5 and 10x10 grids and the area under the reachability curve (AURC) are secondary. Intervals are percentile bootstrap 95% intervals over seeds, unadjusted for multiplicity.

## 3. Key Findings

![Reachability against attempts](results/phase4/figures/figure1_reachability_attempts.png)

*Figure 1. Mean reachability (8x8 grid) against attempts; bands are the 25th to 75th percentiles across 20 seeds. Without faults (left) and with injected faults (right).*

**Paired differences in R(40), 8x8 grid** (mean and bootstrap 95% interval, 20 seeds):

| Comparison | Fault-free | Fault-injected |
|---|---|---|
| BEACON minus Random | +0.057 [0.026, 0.086] | +0.022 [-0.012, 0.053] |
| BEACON minus MaxVar | -0.026 [-0.052, 0.000] | -0.055 [-0.086, -0.024] |

The fault-free MaxVar interval ends at zero (a floating-point residue; see the technical report, Section 8.2).

**Favorable to BEACON.** Without faults BEACON reached more cells than Random Search. That is 5.7 percentage points of the 29 reachable cells, about 1.7 cells.

**Unfavorable or inconclusive.** With faults the BEACON advantage over Random Search was smaller and its interval included zero. BEACON had lower mean reachability than MaxVar on the primary endpoint in both conditions. The gap was largest on the coarsest grid, with no clear difference on 10x10. That does not show equivalence. The result does not show that BEACON is inferior in general: it depends on this pool, this one-hot representation and kernel, and this budget.

**Faults.** All three methods lost mean reachability under faults (R(40) loss: Random +0.064, MaxVar +0.069, BEACON +0.098). No comparison of losses between methods is claimed. Faults also reduce the valid observations available within the fixed budget, so the loss cannot be attributed to search behavior alone.

**Software behavior.** All 120 campaigns completed their budget. There were no budget violations, reselections of accepted candidates, selections of exhausted candidates, retry-rule violations, or computational or software failures. In each method's 20 fault campaigns, 653 of 800 attempts were accepted and 86 of 115 retries succeeded. The three methods share the same fault schedules, so these are 20 schedules applied to three methods, not 60 independent samples. These results concern software robustness under the specified, detectable faults, not a benefit of retrying (there was no no-retry control).

![Final reachability and paired differences](results/phase4/figures/figure2_final_aurc_paired.png)

*Figure 2. Final reachability R(40) and AURC per seed (top) and paired differences with bootstrap intervals (bottom).*

**Numerical reliability.** During development the default GP fitting procedure sometimes reported success while a restart still raised the objective, by about 0.05 in four fits. A bounded-restart policy was adopted. In the benchmark, restarts raised the objective by at least 0.01 in 12 of 4,340 fit records after the default fit had reported success, and by up to 0.078. In 19 kept states the largest projected gradient exceeded 1e-3, and in one it was 0.0196. Whether these states are stationary, and whether they affected any decision, is unresolved. No exploration benefit of restarts is claimed. In the official-code tests, two synthetic tests for identical inputs fail. Jitter in the official sampler is a documented contributing factor, and the complete cause was not established. The test and its tolerance were left unchanged.

All results are conditional on one computational pool, one input representation, an assumed fault model and 20 seeds.

## 4. Getting Started

**Verified internally:** the code was run on Windows 11 with Python 3.12.16 in a conda environment, with the package versions in `environment.yml`. **Not verified:** a clean external installation, installation on other operating systems, and running these commands from this public copy.

**Windows-specific dependencies.** `environment.yml` and `requirements-phase1.lock.txt` pin a Windows CPU wheel of torch 2.15.0 (`cp312`, `win_amd64`) by URL. As written, they will not install on other operating systems. Only the 17 packages added during the project are hash-pinned; the other listed packages are pinned by version only, and base conda packages are not pinned.

**Git repository required.** By static inspection, the campaign and benchmark commands record `git rev-parse HEAD` and `git status --porcelain` of the project. Clone this repository with Git rather than downloading an archive, so that the working directory is a Git repository with at least one commit. For benchmark seeds, the runner also refuses to start unless the project tree and the BEACON clone are both clean.

The data and the official code are not included:

1. Obtain the official BEACON code at commit `df4578f2518cc1da0d5eda627b26b96439d5b9af` into `third_party/BEACON/`, as a Git checkout. By static inspection, even Random Search cannot be run without this clone.
2. Download the OEDB computational dataset from https://oedb.jp to `data/raw/OEDB Computational Dataset.csv`. The audited file has SHA-256 `bd3377b5b1d68d03246414cca72564ebf10bb27d89261b0c47cfaf3559dce780`. If a new download differs, the original benchmark cannot be claimed to have been reproduced exactly, and the file should not be accepted automatically.
3. The processed LiFSI files are generated by the code when a campaign or benchmark starts.

A single campaign, written to a new output directory, follows the form used in the original environment:

```
conda run -n virtual_sdl python -m virtual_sdl run --method beacon --seed 100 --initial 10 --budget 40 --output results/reproduction/beacon-s100
conda run -n virtual_sdl python -m virtual_sdl evaluate --campaign results/reproduction/beacon-s100
```

The benchmark, analysis, verification and test commands, the two known test failures and a table of what is verified and what is not are in [docs/data_acquisition.md](docs/data_acquisition.md). In the original environment the operational acceptance tests gave 193 passed, and the full suite gave 219 passed and 2 failed (the two known synthetic failures).

## 5. Research Documentation

| Document | Content |
|---|---|
| [docs/technical_report.md](docs/technical_report.md) | full methods, results, statistics, discussion and limitations |
| [docs/benchmark_protocol.md](docs/benchmark_protocol.md) | frozen benchmark design |
| [docs/benchmark_results.md](docs/benchmark_results.md) | benchmark values, diagnostics and figure captions |
| [docs/fitting_study.md](docs/fitting_study.md) | GP fitting reliability study and restart policy |
| [docs/virtual_sdl.md](docs/virtual_sdl.md) | architecture, states, faults and retries |
| [docs/beacon_deviations.md](docs/beacon_deviations.md) | official-code audit and deviations |
| [docs/data_audit.md](docs/data_audit.md) | OEDB audit, pool selection and environment |
| [docs/data_acquisition.md](docs/data_acquisition.md) | data acquisition and reproduction instructions |
| [SOURCE_SNAPSHOT.md](SOURCE_SNAPSHOT.md) | source traceability, included and withheld material |

Selected aggregate tables, logs and figures are under `results/`. Campaign histories and candidate-level records are not included. Each included document begins with a Public Snapshot Note stating which of the artifacts it cites are not part of this snapshot.

## 6. Limitations, Attribution and AI Workflow

**Limitations.** The values are MD computations without uncertainty estimates. The pool is one salt at one temperature, chosen with full-pool audit statistics. One-hot inputs carry no chemical similarity. The fault model has two detectable fault types with assumed rates, and QC applies no physical range filter. The intervals describe variation over seeds on one pool and are unadjusted for multiplicity. The local OEDB file's exact public version is unidentified, and an unresolved discrepancy remains with the OEDB paper's LiFSI correlation (-0.21 here, -0.42 in the paper). See [docs/technical_report.md](docs/technical_report.md), Section 10.

**Attribution and licenses.** The researcher-developed code and documentation are released under the MIT License ([LICENSE](LICENSE)). That license applies only to material the researcher has authority to license. The data come from the Open Electrolyte Database (https://oedb.jp), licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Figure 4 of the report and `results/audit/oedb_audit.json` are derived from OEDB values and are included with attribution; the raw and processed data are not redistributed. BEACON (https://github.com/PaulsonLab/BEACON, MIT) is used as unmodified official code and is not included. The OEDB article has a separate CC BY-NC-ND 4.0 license that does not apply to the database. Details are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

**AI workflow.** The project was directed by Hyungjun Kim, who is responsible for its scientific content and conclusions, and was AI-assisted (ChatGPT, and Claude Code with Sonnet and Opus models). The researcher set the objectives and scientific choices and approved each phase. AI tools assisted with planning, implementation, execution, verification, statistical analysis and documentation, and the verification and review stages were part of the same process. Using several AI tools is not independent validation, and the AI-assisted review is not independent human peer review. See [AI_WORKFLOW.md](AI_WORKFLOW.md).

## References

1. W.-T. Tang, A. Chakrabarty and J. A. Paulson, "BEACON: a Bayesian optimization inspired strategy for efficient novelty search", *Digital Discovery* 2026, 5, 3116-3127. https://doi.org/10.1039/D6DD00123H
2. K. Nakamura et al., "Open electrolyte database generated via an automated molecular dynamics simulation framework", *npj Computational Materials* 2026, 12, 215. https://doi.org/10.1038/s41524-026-02093-y
3. Open Electrolyte Database, https://oedb.jp
4. BEACON source code, https://github.com/PaulsonLab/BEACON, commit `df4578f2518cc1da0d5eda627b26b96439d5b9af`
