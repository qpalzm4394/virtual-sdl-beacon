# Third-Party Notices and License Scope

This file states which material is covered by this repository's MIT License and which third-party material keeps its own terms. The information on external licenses was supplied by the researcher after inspecting the official public sources named below. No network access was made while this snapshot was prepared, and the statements were not independently re-verified here.

## 1. Scope of the MIT License

The MIT License in `LICENSE` applies only to material for which the researcher has the authority to grant it: the researcher-developed code (`virtual_sdl/`, `scripts/`, `tests/`), configuration and environment files, and the researcher-written documentation and analysis text. The researcher confirmed this authority subject to existing third-party rights and any applicable institutional obligations. No institutional affiliation, funding or contractual position is asserted by this repository.

The license does not extend to the third-party code, data or papers listed below, and it does not change their terms.

## 2. Open Electrolyte Database (OEDB)

| Item | Statement |
|---|---|
| Database | Open Electrolyte Database, https://oedb.jp |
| Database license | Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/, as stated on the OEDB website (https://oedb.jp/about): sharing and adaptation with appropriate attribution |
| Paper | K. Nakamura, N. Takenaka, M. Hanai, Y. Oikawa, R. Tamura, K. Tsuda, M. Nakayama, J. Shiomi and A. Yamada, "Open electrolyte database generated via an automated molecular dynamics simulation framework", *npj Computational Materials* 2026, **12**, 215. DOI: https://doi.org/10.1038/s41524-026-02093-y |
| Article license | CC BY-NC-ND 4.0. This is a separate license for the article. It is not the database license and must not be conflated with it. The article is not included here. |

The OEDB values are molecular dynamics computations, not experimental measurements.

**Not redistributed.** The raw OEDB CSV, the processed LiFSI candidate and reference files, and candidate-level campaign records are not included. Obtain the data from OEDB ([docs/data_acquisition.md](docs/data_acquisition.md)).

**Derived material that is included, with attribution to OEDB.** All of it is derived from OEDB values and was produced by the researcher, who made changes to the original data (selection, transformation, aggregation, plotting):

- `results/phase4/figures/figure4_property_space.png` is a derived visualization of OEDB conductivity and viscosity values for the 208-candidate LiFSI pool and the candidates accepted in one illustrative campaign seed. It was not regenerated for this snapshot.
- `results/audit/oedb_audit.json` holds aggregate audit statistics of the OEDB file (counts, quantiles, correlations, grid summaries). Its structure was inspected and it does not contain row-level or candidate-level records.
- The tables, logs and figures under `results/` and the numbers in `docs/` are aggregates of benchmark runs on OEDB values.

**Version of the data.** The OEDB website displayed data version v2026-05-11 when the researcher checked it. The researcher reports downloading the CSV directly from OEDB; the download date was not recorded. Whether the local CSV is exactly that public version has not been established. The record is in `docs/data_audit.md`, Section 1.

## 3. BEACON (official code)

| Item | Statement |
|---|---|
| Repository | https://github.com/PaulsonLab/BEACON, MIT-licensed according to the information supplied by the researcher |
| Commit used | `df4578f2518cc1da0d5eda627b26b96439d5b9af` |
| Paper | W.-T. Tang, A. Chakrabarty and J. A. Paulson, "BEACON: a Bayesian optimization inspired strategy for efficient novelty search", *Digital Discovery* 2026, **5**, 3116-3127. DOI: https://doi.org/10.1039/D6DD00123H |
| Archive named in the paper | https://doi.org/10.5281/zenodo.20435036. Its contents, and whether they correspond to the commit used here, have **not** been verified. |

The official source is **not included** in this repository. It is imported unmodified at run time from `third_party/BEACON/`, which must be obtained separately at the commit above. It keeps its own license and copyright notices. `scripts/phase1/electrolyte_gp.py` subclasses and imports the official classes and does not contain the official source files. No separate line-by-line audit for copied official code was performed when preparing this snapshot.

## 4. Python packages

PyTorch, BoTorch, GPyTorch, linear_operator, NumPy, pandas, SciPy, scikit-learn, Matplotlib, pytest and their dependencies are not redistributed. They are installed from their own distributions under their own licenses (versions in `environment.yml` and `requirements-phase1.lock.txt`). Their licenses were not audited for this snapshot. `docs/data_audit.md` notes that license metadata for Jinja2 and pyre-extensions was not checked.

## 5. Papers and other references

The BEACON and OEDB papers, the Joule commentary cited in the technical report, and any extracted paper text are not included. They are cited by DOI in `docs/technical_report.md`, Section 13.

## 6. AI assistants

Code and text were produced with AI assistance under researcher direction ([AI_WORKFLOW.md](AI_WORKFLOW.md)). No third-party material from the assistants' providers is included.
