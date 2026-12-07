# Benchmark Protocol (frozen before any benchmark-seed campaign)

> **[Public Snapshot Note]** This document belongs to a public research snapshot of the internal research repository (see [SOURCE_SNAPSHOT.md](../SOURCE_SNAPSHOT.md)). Its scientific content is unchanged and this note is the only insertion. Paths cited in the document refer to the internal repository; artifacts not listed here as included are withheld, and the full inventory is in SOURCE_SNAPSHOT.md, Sections 3 and 5. The configuration configs/benchmark.json is included. The output directories named in this protocol (results/phase4/benchmark, verification, rehearsal and the other stage directories) are not included; only the figures, aggregate tables and logs listed in SOURCE_SNAPSHOT.md, Section 3, are. Running the commands of Section 8 into results/phase4/analysis or results/phase4/figures would write into directories that already hold published files; use new output directories (see README.md).

Configuration file: `configs/benchmark.json`. All settings below are researcher decisions unless marked **(implementation definition)**.

## 1. Questions

- RQ1: behavior-space exploration efficiency of BEACON against Random Search and MaxVar.
- RQ2: how the exploration performance of the three methods differs under the defined fault condition.
- RQ3 (software verification): does the virtual pipeline follow its operating policies under faults? This is not a study of a fault detection or recovery algorithm.

No claim is made about real equipment, experimental truth or electrolyte discovery. There is no no-retry control, so no causal effect of retrying is claimed.

## 2. Frozen configuration

| Item | Setting |
|---|---|
| Pool | LiFSI, 208 candidates including succinonitrile |
| Methods | Random, MaxVar, BEACON |
| Inputs | one-hot solvent (26) + (m - 0.5) / 3.5 |
| GP | independent-output isotropic Matern 5/2, `bounded_restart` fitting |
| Standardization | accepted observations only |
| Outcome space | log10 conductivity (mS/cm), log10 viscosity (mPa.s) |
| BEACON | denoised posterior-mean archive, exact joint latent posterior sample, k = 10 |
| MaxVar | sum of latent posterior variances; seeded uniform tie-breaking within relative 1e-9 |
| Campaign | 10 initial candidates, 40 attempts, at most 2 attempts per candidate, immediate retry |
| Scenarios | fault-free; fault-injected (80% normal, 10% response failure, 10% invalid observation) |
| Seeds | 0-19; development seeds 100-103 are excluded |
| Campaigns | 3 methods x 2 scenarios x 20 seeds = 120 |

Within a seed all methods and both scenarios use the same initial candidate list. In the fault scenario the fault type and invalid-value variant of an attempt number are shared by the methods; the candidate it applies to may differ. Fault schedule, initial design and planner randomness use separate streams.

Grid: equal-width bins on the log10 outcomes between the bounds of the whole reference pool; the denominator is the number of bins occupied by the pool. Primary 8x8, sensitivity 5x5 and 10x10, identical for all campaigns.

Nothing (kernel, representation, acquisition, fitting policy, tie tolerance, fault rates, budget, grids, seeds) is changed after benchmark results are seen.

## 3. Metrics

R(t): occupied reference cells of the candidates accepted within attempts 1..t, divided by the reachable cells. Reference (MD) outcomes of accepted candidates only.

- **Primary:** R(40), 8x8.
- AURC = (1/40) sum of R(t), t = 1..40, on attempts, including failures and retries.
- Fault loss per method and seed: R_fault-free(40) - R_fault(40), and the same for AURC. Positive means lower performance with faults.
- Accepted-observation analysis (secondary): reachability after n accepted observations; designated point n = 30. A campaign with fewer than n accepted observations is missing at n; the number of included seeds is reported.
- Operational: attempts, accepted, response failures, invalid observations, retries, successful retries, retry success rate, exhausted candidates, accepted/attempted, termination status and reason, computational failures, software failures, budget violations, selections of accepted or exhausted candidates. A ratio with zero denominator is "not applicable".
- Diagnostic: fit, planner and campaign time; restart counts and objective gains; numerical warnings and failures; MaxVar tie frequency and number of tied candidates; distinct solvents; selection of previously unobserved solvents. Initial and model-based phases are separated.

**(implementation definition)** A selection of an unobserved solvent is a first attempt in the sequential phase whose solvent has no accepted observation at that time. Distinct solvents count accepted observations. The restart gain of a fit is the final minus the initial-fit objective.

## 4. Incomplete and failed campaigns

- Budget or pool exhaustion is normal termination. Insufficient observations, numerical failure (GP fitting or acquisition) and software failure are early terminations with their own status.
- A campaign with a reliable history (strict JSON lines, start and finish records, attempt count consistent with the finish record) is evaluated over the full budget: R keeps its last value after the stop. This does not mean the remaining attempts were run; operational metrics count actual attempts only.
- A campaign without a reliable history is not reconstructed. It is reported with its cause, dropped from paired comparisons together with its partner, and bounded in a sensitivity table: lower bound = reachability of what is known (0 if nothing) carried forward, upper bound = 1 for every unknown attempt.
- No campaign is excluded because of its performance. There is no random fallback.

## 5. Statistics

The seed is the pairing unit. Per method and scenario: mean, standard deviation (ddof 1), median, quartiles. Paired differences BEACON - Random, BEACON - MaxVar (each scenario) and fault-free - fault-injected (each method): per-seed values, summary, number of positive, zero and negative seeds, and the percentile bootstrap 95% interval of the mean difference with 10,000 resamples of seeds and generator seed 20261204. Quantiles use linear interpolation. Intervals describe seed-to-seed variation on this pool only; no generalization is claimed. No significance test is required. Interpretation rests on effect size, uncertainty, consistency across seeds and grid sensitivity.

MaxVar ties follow from the symmetry of the one-hot representation with a shared length scale. MaxVar is not interpreted as plain random search.

## 6. Execution

1. A local commit holds this protocol, the configuration and the harness. Benchmark seeds run only from a clean tracked working tree and an unchanged official BEACON clone.
2. `python -m virtual_sdl benchmark --protocol configs/benchmark.json --seeds 0-4 --output results/phase4/benchmark` (stage 1: run time, output schema, termination and implementation errors only).
3. Without a core problem, `--seeds 5-19` into the same directory (stage 2). Seeds 0-4 are not rerun.
4. A core problem is: a software failure, a budget violation, a disallowed selection, a damaged or inconsistent history, or a verification mismatch. Numerical failures and insufficient observations are results.
5. If a harness bug affecting scientific results is found: record it, keep the old results, commit the fix only with approval, rerun every campaign needed for a fair comparison. Disappointing performance is never a reason to rerun or replace a seed.
6. Campaigns run sequentially in one process; each builds a new planner, laboratory and history.

## 7. Verification (after execution)

`scripts/phase4/verify_benchmark.py`: identical commit, source hash and settings; clean tree; shared initial candidates; shared fault schedule; budget; no disallowed selection; recorded terminations; metrics recomputed by an independent implementation from the raw CSV; analysis reproduced including bootstrap; seed 0 campaigns rerun through the single-campaign command line give identical decisions (a reproducibility check; the benchmark results are not replaced).

## 8. Commands

Run from the project root. Existing output directories are never overwritten by the runner or the verification.

```
conda run -n virtual_sdl python -m virtual_sdl benchmark --protocol configs/benchmark.json --seeds 0-4 --output results/phase4/benchmark
conda run -n virtual_sdl python -m virtual_sdl benchmark --protocol configs/benchmark.json --seeds 5-19 --output results/phase4/benchmark
conda run -n virtual_sdl python -m virtual_sdl analyze --protocol configs/benchmark.json --seeds 0-19 --campaigns results/phase4/benchmark --output results/phase4/analysis
conda run -n virtual_sdl python scripts/phase4/verify_benchmark.py --protocol configs/benchmark.json --campaigns results/phase4/benchmark --analysis results/phase4/analysis --seeds 0-19 --output results/phase4/verification
conda run -n virtual_sdl python scripts/phase4/make_figures.py --protocol configs/benchmark.json --analysis results/phase4/analysis --output results/phase4/figures
```

Stage 1 is analyzed and verified the same way with `--seeds 0-4` into separate output directories. Analysis tables: `campaigns`, `trajectories`, `by_accepted_count`, `attempts`, `fits`, `summary`, `paired`, `paired_per_seed`, `bounds`, `operational`, `diagnostics` (CSV) and `overview.json`.

## 9. Outputs

Under `results/phase4/` (not tracked): campaign directories, run logs, manifests, tables and figures. Figures: (1) reachability against attempts; (2) final reachability, AURC and paired differences; (3) operational outcomes; (4) property space of seed 0, fixed in advance. Summary document: `docs/benchmark_results.md`.
