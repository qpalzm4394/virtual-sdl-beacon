# Source Snapshot and Traceability

This file records where the public snapshot comes from, which files it contains, how they relate to the internal research repository, and what was left out. It was written on 2026-12-07, revised the same day after a publication-readiness review, and is part of the public-only material.

## 1. Internal source

| Item | Value |
|---|---|
| Internal repository | `C:/Project_AI/Virtual_SDL` (not published) |
| Internal HEAD | `81b28329c37e17febf9930f5dc62ff192c7da66f` ("Finalize Phase 5 scientific documentation and technical report") |
| Working tree | tracked tree clean; the untracked `.claude/` directory holds agent settings and skills |
| Aggregate SHA-256 of all files (`.git` excluded) | `da141b004f9c4c0981427b3091aa04c1262da28caa11c13ca7107ef779b17e0e` |
| File and directory count (`.git` excluded) | 6,188 files and 2,371 directories (including the root) |

The aggregate hash is the established procedure, run from the internal root with `./`-prefixed paths: `find . -path ./.git -prune -o -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum`. It matched the expected value and the counts before this snapshot was prepared. The internal repository was only read from. The check was repeated once after the copied files and the Public Snapshot Notes were prepared: HEAD was still `81b28329c37e17febf9930f5dc62ff192c7da66f`, the aggregate SHA-256 was `da141b004f9c4c0981427b3091aa04c1262da28caa11c13ca7107ef779b17e0e` (command exit status 0), the counts were 6,188 files and 2,371 directories, and the Git status was unchanged (only the untracked `.claude/` directory). This result is recorded here as observed then; it was not recomputed for this revision.

When this file was written (2026-12-07), no Git repository had been initialized in the public directory, and nothing had been staged, committed or tagged. No tag was created in the internal repository.

## 2. How the public files relate to the internal files

Every included file keeps its **internal relative path**; the public path is the same path. Files were copied byte for byte with a file copy and not regenerated, and no test, analysis or figure generation was run for this snapshot. Scientific content is frozen: no claim, value, table, equation, figure caption or interpretation was changed.

The only changes to copied files are the seven Public Snapshot Notes in Section 4. All other copied files are byte-identical to their internal originals, which the table in Section 3 records through equal hashes.

Checks that tie the snapshot to the original benchmark (hash comparisons of the copied files, no research code executed):

| Item | Recorded by the original benchmark (`docs/benchmark_results.md`, Section 1) | Snapshot file |
|---|---|---|
| `configs/benchmark.json` SHA-256 (`protocol_sha256`) | `c7dee88303284d6193981f0e1c9ba48fe3677fe783868a1853aef475c857576f` | equal |
| Source hash (`source_sha256` of `virtual_sdl/*.py` and `scripts/phase1/*.py`) | `4b2fb33c765962d5b1045ebf2b29e92e4021ba1c27e8f561a0c21e3908119a74` | equal when the algorithm of `virtual_sdl/environment.py` is applied to the snapshot files with a stand-alone hash script |
| Internal `docs/benchmark_protocol.md` SHA-256 | `cca0f8e8a6ebc879388b978d1665cb27210206637f32e1b695ff2a437c5cc4af` | equal for the internal original. The public copy has a note inserted, so its own hash differs. |

The source-hash match says the code files equal those that ran the benchmark. It is not a re-run, and it does not verify that the code runs in another environment.

## 3. Included files and hashes

Columns: the path (identical in both repositories), the SHA-256 of the internal original, and the SHA-256 of the public copy (`identical` when the bytes are equal). Each row was computed when the snapshot was prepared.

**Line endings.** These hashes refer to the bytes of the prepared working-tree files on Windows, several of which use CRLF line endings. Git may normalize line endings when the files are committed or checked out, depending on the Git configuration and `.gitattributes`. A text file checked out from the Git repository can therefore have a different byte hash from the value listed here even though its text is unchanged. Binary files (the PNG figures) are not affected. The source hash in Section 2 normalizes CRLF to LF and is therefore independent of this.

| Path | SHA-256 of the internal original | Public copy |
|---|---|---|
| `.gitattributes` | `6f416457d4441ebab0f69ce7165728f63fb4f46b8bb6c0e4109cdabf2ff732d2` | identical |
| `configs/benchmark.json` | `c7dee88303284d6193981f0e1c9ba48fe3677fe783868a1853aef475c857576f` | identical |
| `docs/beacon_deviations.md` | `d03aac348445be847c1cf8f1c7f8d761c61b21b690ce1cfa3aa8c363cf32ebd7` | `49edd256b258e450abafa9cf935e889ebeb45728fc6f1d311140f35b88bfe65f` (note inserted) |
| `docs/benchmark_protocol.md` | `cca0f8e8a6ebc879388b978d1665cb27210206637f32e1b695ff2a437c5cc4af` | `7b9253c28f126556f67a984a9045129e98c197ef1662de37dd0db5128482f828` (note inserted) |
| `docs/benchmark_results.md` | `db9a3d02e3842ae24479fe83fc49cb9307e93bcadb0cd9ceed3c80b645e2c91c` | `fc494264af9c9a981d7bb195bf1962b7eb1e93bd24a5e772aeb4a5892bc1bef9` (note inserted) |
| `docs/data_audit.md` | `e47ed5de5a2a6f30076ce47ea4ada8765f6f2acecfeaa4b3c8b4813e9d54935d` | `8d33faa348be00c8d5f3b90e593b20a8b5bc7131e89d9a9ff5a0b9d8a8b683f2` (note inserted) |
| `docs/fitting_study.md` | `22b996520264d05ba7f64b15d1d94a383e8603841805cc0fdb8c417721af21d2` | `3a0bd60ab64392f7a7168b2215b59e79ee15e847ce9a17014ac6ec546538445e` (note inserted) |
| `docs/technical_report.md` | `ba920dc3798513dc05fc232d98f7e5ab766558752bea672e659d13d166265574` | `7e1b37edbe6e14a0ee2e6d4496315c281f8d243e4e5920e77ff155fcfcdbb9f5` (note inserted) |
| `docs/virtual_sdl.md` | `426659ebba252974c20d1e572c987d8284c3f04a64b9ebada6f42e99f54dec27` | `bed4c775538939dcbb2039b6cf6fbd930fec6e78c7c8f6595abda61511012b16` (note inserted) |
| `environment.yml` | `03dd78bd97708fc340352169a1ef66855b9760c99a04985084bb85770b8cd71a` | identical |
| `pytest.ini` | `9babfa9e32164201021fabca4cc01291d6e238b89fa614400051eb4962abff3f` | identical |
| `requirements-phase1.lock.txt` | `ebd95299f84bfd2936e8e9dfbc39413a457e950470be5bb4891ae41fc97afd1c` | identical |
| `results/audit/oedb_audit.json` | `15ce16929ef40c2b148e051478922200d1af9a3dac814684ff401251eb4b5c33` | identical |
| `results/phase3/fitting_study_run2.log` | `64e62bd5724d6f06fbe77fa57e56b057fdff02458459cec4d634f48b9618f9c8` | identical |
| `results/phase3/restart_check.log` | `4342dafcb7925afa4e3be0896c18f1e332589c57bd8c65dd30e7f799b20ffdee` | identical |
| `results/phase3/trace_stall_run2.log` | `760fa90bfdfcc5f7c56f43732e8e4cc8391ce06d340779b5500441004c1932de` | identical |
| `results/phase3/validate_restart_run1.log` | `ef3bd94b8edc04d371c4d6ccad13ccacbacbfdd039e32e83e89d2903a71e5501` | identical |
| `results/phase4/analysis/bounds.csv` | `5a1f80e1e63a4402c66a78afc74d557fd88ef326ab2a8047a377c976de215844` | identical |
| `results/phase4/analysis/diagnostics.csv` | `f07e5d62fffd5749156a56df6b5f0518281509bb71ed42623defcdd522882700` | identical |
| `results/phase4/analysis/operational.csv` | `db2bbfe76ae37a7f10a807c0f5843c51d07b51de571473312939d51b298b67b7` | identical |
| `results/phase4/analysis/overview.json` | `8199e8223393d2e82a9a08607724ac76e22713e45c98931f02b5d6ef10dd9d5a` | identical |
| `results/phase4/analysis/paired.csv` | `50d845515fbae0b8d107da32f40e3366604de8c9893227edcf15923c13963c22` | identical |
| `results/phase4/analysis/summary.csv` | `4615e8cc8ddb3dd8ad9515521fd18e545d1863a2ea6c434dcd91d470d21f9a42` | identical |
| `results/phase4/closure_diagnostics.log` | `24066c12d780f09ce2c95bf011d0d1f9dcbfcb2cdb213f2dcfc0660b66fde148` | identical |
| `results/phase4/figures/figure1_reachability_attempts.png` | `cdd86f784d375f7ba92c0c3fb55149b7c6d825482e79647a289d62ab60b1ba69` | identical |
| `results/phase4/figures/figure2_final_aurc_paired.png` | `6c31c25c16b4a23390b2eb8f7e82479332410e322da76e23b93a6c23c38bcb1c` | identical |
| `results/phase4/figures/figure3_operations.png` | `7bfcd6807c5e25371e40e2dcd92ffcbc4f8e17523c969f9aee76230499943c92` | identical |
| `results/phase4/figures/figure4_property_space.png` | `a3b7087d590a8f6cc6be5a6afccd235c813aa9cc8e9e97a5aca933429356d933` | identical |
| `results/phase4/figures/figureS1_reachability_10x10.png` | `eeba900b2ff6448ea03a55eec1f700fff1396aadb500ba9a8cb1dc4c7b29723c` | identical |
| `results/phase4/figures/figureS1_reachability_5x5.png` | `d883c44c72f8b0a98a89feb7b047dcebc66f815bce664a4ab4ffa2fb3f0bf5af` | identical |
| `results/phase4/figures/figureS2_accepted_count.png` | `c0bf12c5cbccaf4405b2683b9aef31d86c2d59b94ae4e77981831f161a968d6d` | identical |
| `results/phase4/final_verify.log` | `d0c202d2408b9c3663816eede17b8860fd8523ea8d046e9c13bfaa4914a7b05e` | identical |
| `results/phase4/pytest_all.log` | `86ef51c105941fe9d7013dc350066c9cf965b601e7f5dcc9da709644cc9f7d1d` | identical |
| `scripts/audit/audit_env.py` | `4ed1a304f31da2ed6e22044e9a6b7bd064debc4fc75280e1582928d86aab0a7b` | identical |
| `scripts/audit/audit_oedb.py` | `db5821224c74cbfc81b97e9360f9831f15ac8e179e1e82313bf16788f6edb0a6` | identical |
| `scripts/audit/check_oedb_figure4.py` | `4956d9419502d0f483f066b7e0d56577d96fe6a52fef0f4244cbd1c379ea87dd` | identical |
| `scripts/audit/inspect_outliers.py` | `e6489289a2c20c13340de7d44a973c2685ca759f8ec9c143ddf5272c82264c1c` | identical |
| `scripts/phase1/diagnose_duplicate_inputs.py` | `8a2c8a2374f48005669d5ddaf6febee420c7cc099eb7f4b86ebdb1804057a8a7` | identical |
| `scripts/phase1/electrolyte_gp.py` | `fba41492ae6a9d1fe2543c5858dde4484b7d5fd4a60c4fe4f939dc3f6267cbeb` | identical |
| `scripts/phase1/lifsi_smoke.py` | `6b59f73a0a434b2671e95d3faa21b893faf9d55263ca35103d37ea96b3f18028` | identical |
| `scripts/phase1/official_beacon.py` | `f7e06d657081a0ae57ff596cb73f29a4ba236263c7f634f67f94ca484a090b5e` | identical |
| `scripts/phase3/fitting_study.py` | `44d1bdbd7f9672920c174c7232b0c64d14783cf6a101cf5246b0456872881796` | identical |
| `scripts/phase3/restart_check.py` | `dd4acc46bdd583ff422a96335885b05e0aa9699bbf56b1a4b8572d997a47a40b` | identical |
| `scripts/phase3/validate_restart.py` | `28461fd4adc48e38e26c6858aa7d25f4af4b89e5be019325a225fbef060220c2` | identical |
| `scripts/phase4/make_figures.py` | `1bac974a592ba0b490c20f2dc6e48b8d0a72b0c17d11349ff1fdfc485040d968` | identical |
| `scripts/phase4/verify_benchmark.py` | `04fc51cebea7339c1e3a42affaafe0966c32c42771bd056cfe19c9af5b33ad5c` | identical |
| `tests/audit/test_audit_oedb.py` | `744fb5a2bc5e5368aacd4f38a14c832782e9a965c90f76442b751b4bd073cacc` | identical |
| `tests/phase1/conftest.py` | `01dd020f71c8cc47f40a33a14926b5e6992fae1ec14c0b500d108d9b5716f1df` | identical |
| `tests/phase1/gp_reference.py` | `f71ad86dbec8cad0e5195665b5ef617a7ae44893a9a0cd8717e1e4e73c9de596` | identical |
| `tests/phase1/test_beacon_synthetic.py` | `c1c9301118bd2f693d4a188a6e051e7cb94a4ec85b8040df734e687535e9eb84` | identical |
| `tests/phase1/test_lifsi_smoke.py` | `49bda7549813d563e02354ce50ef817ba473973c5ee67c321e185a61535f5833` | identical |
| `tests/phase2/sdl_fixtures.py` | `5cc397ee87134fd4bd44159867382014fe09249eb95b186402de5286fff35bbf` | identical |
| `tests/phase2/test_evaluation_and_cli.py` | `848ee8e488fe5b229489be87c25eda514bf01de6e4345033b3f05f225ca71ed2` | identical |
| `tests/phase2/test_orchestrator.py` | `f6c21486e9ce709ad158c26b4e4fb1ecd6dc3798fdf1e1affe94a59ea6d2edaf` | identical |
| `tests/phase2/test_planners.py` | `7575f60bb6d89f25324e7e97fe8a81dc02a6f28fc7bfab7ad16c2968977061e2` | identical |
| `tests/phase2/test_pool_laboratory_quality.py` | `ec6ac4648d49b775a40cd357fa349cf6ad8fb3bc4f03517fcd1f89cd17cbb67d` | identical |
| `tests/phase3/test_fault_handling.py` | `1cf6f496539d94fd04b2bee530c4eff9067fc3b91c13bb13e9703ae2bf35399d` | identical |
| `tests/phase3/test_fitting_policy.py` | `b9e8aeaeae68885e98d441cd5a9abede37632f70b16618197bfb7ab388f5c461` | identical |
| `tests/phase4/test_benchmark_analysis.py` | `2c011bd2f7a30a2f83dea5eea3e91aceddadd910c1328dda54fa16601ac18154` | identical |
| `tests/phase4/test_benchmark_runner.py` | `bd1e3a7d1fb9d531d1194d6f34fca7b929f2d43ae5e2e576cbcb3ac7c6c2b2bd` | identical |
| `virtual_sdl/__init__.py` | `d27b5fee15daadcea733c9ec38657ca90d8d6ec453005d73272b7c7bf131db2d` | identical |
| `virtual_sdl/__main__.py` | `4ff58ee4967d01962fbee1b797170252d0de18b15fdf05992a73449121c0e4b2` | identical |
| `virtual_sdl/analysis.py` | `a813965bb043d42c54b609a10a536816c6fd044701ea7535b21da06152931bcb` | identical |
| `virtual_sdl/benchmark.py` | `c9bb466532a41c7e88553b597c3c0083cdc30d9ed0ea7c1c017bb6e3f41570f8` | identical |
| `virtual_sdl/campaigns.py` | `97ffbdee8e9d7c4fa8bd98031eea59bd27de45390ff90b05f01d5d60e80a68c8` | identical |
| `virtual_sdl/cli.py` | `b80c07db85be1151d0ea427faa35bb1c797b5e0a226ada63efdbe53519fb90df` | identical |
| `virtual_sdl/environment.py` | `6019565a805b2485942377c19c1f29b416969d9e5c6508960faedcdb58ae9bfa` | identical |
| `virtual_sdl/evaluation.py` | `7c9761ebac6136bd076e1ae2fd9c4a741c8506b07eebfb68e37895b827d4c109` | identical |
| `virtual_sdl/faults.py` | `aada1054a7d9283a4df3051396299348a4c70484b5a2fd67bbe9c5298a608918` | identical |
| `virtual_sdl/history.py` | `07dcc4b4858d68b3b3d1d91b2c5a6b21db626b22ecb54014c792b0c58f75920d` | identical |
| `virtual_sdl/laboratory.py` | `60f4a83afca6190f6636c08dd6785f1b458bc0faebbd0fc5df01d1239d05140e` | identical |
| `virtual_sdl/numerics.py` | `7082578c06877146a64f8e40d264deb76aa962a1faad4bdc073770cd59853d9d` | identical |
| `virtual_sdl/orchestrator.py` | `205d44d43657e75ec465ec5eccd379a8b3b437966594b06081e2aa2a21580fd6` | identical |
| `virtual_sdl/planners.py` | `b0f8b74d5362884fba3dfe9fa507a09159839932fea0d95b9106b9c317e3fed3` | identical |
| `virtual_sdl/pool.py` | `8c411d75cbabd8d2b01bbb970446dc3cd6eea6940893e55f86d0110426898bfc` | identical |
| `virtual_sdl/quality.py` | `8ece0a9882df5397f9e85b5e8e3f1a1e0d816ffe9c439bddd7c57e6a0ae5f44d` | identical |
| `virtual_sdl/records.py` | `a5e117f9cbf3e64cbff874fbf12ebdc4fb70599bfbdd9ac4120f15495c59feb5` | identical |
| `virtual_sdl/stats.py` | `9750433510fecd77ecfc6e9d48fdf749869e1c5d71782c8ece59ade9ef112b5a` | identical |

Groups: source code (`virtual_sdl/`, `scripts/`, `tests/`), configuration (`configs/benchmark.json`, `environment.yml`, `requirements-phase1.lock.txt`, `pytest.ini`, `.gitattributes`), seven scientific documents under `docs/`, the seven benchmark figures, six aggregate analysis tables (`summary.csv`, `paired.csv`, `bounds.csv`, `operational.csv`, `diagnostics.csv`, `overview.json`), the logs `final_verify.log`, `closure_diagnostics.log` and `pytest_all.log`, the four Phase 3 fitting logs cited by `docs/fitting_study.md`, and `results/audit/oedb_audit.json`.

Notes on the evidence files:

- `results/phase4/figures/figure4_property_space.png` and `results/audit/oedb_audit.json` are derived from OEDB values. They are included on the basis of the researcher's recorded direct download from OEDB and the OEDB data license (CC BY 4.0), with attribution (`THIRD_PARTY_NOTICES.md`). The exact public database version of the local file is unidentified. `oedb_audit.json` was inspected only for its structure; it contains aggregate statistics, not row-level data.
- The included logs and tables were screened once for credentials and email addresses (none found). Several logs contain ordinary local Windows paths of the original environment, such as paths to the conda environment, which the researcher accepted.
- Figures were not regenerated.

## 4. Public-only additions

**New files** (not in the internal repository): `README.md`, `LICENSE`, `THIRD_PARTY_NOTICES.md`, `SOURCE_SNAPSHOT.md`, `AI_WORKFLOW.md`, `CITATION.cff`, `docs/data_acquisition.md` and `.gitignore`. The public `.gitignore` is written for this snapshot and differs from the internal one. `.gitattributes` is the internal file, unchanged. `CITATION.cff` gives only the title, the author (Hyungjun Kim), the license and the repository URL; it has no version, release date or identifier, because none had been assigned when it was written. The public snapshot therefore has 86 files: 78 copied files and 8 new files.

**Readiness-review revision (2026-12-07).** After a publication-readiness review, only these new public-facing files were revised: `README.md`, `LICENSE`, `THIRD_PARTY_NOTICES.md`, `SOURCE_SNAPSHOT.md` and `AI_WORKFLOW.md`, and `CITATION.cff` was added. The changes were: the copyright holder; the CC BY 4.0 license link; README paragraph spacing and wording; a clarification of the project-specific GP configuration; the Windows-specific dependencies and the Git requirement; the author and responsibility statement; and this file's time-qualified and line-ending statements. No copied file was changed in this revision.

**Repository metadata (2026-12-07).** After the initial commit, the GitHub repository URL (https://github.com/qpalzm4394/virtual-sdl-beacon) was added to `README.md` and `CITATION.cff`, and this file was updated to record it. No other file was changed.

**Public Snapshot Notes inserted in seven copied documents.** One note was inserted immediately after the title line of each of `docs/technical_report.md`, `docs/benchmark_results.md`, `docs/benchmark_protocol.md`, `docs/fitting_study.md`, `docs/virtual_sdl.md`, `docs/beacon_deviations.md` and `docs/data_audit.md`. Each note states that the content is unchanged, that cited paths refer to the internal repository, and which of the artifacts the document cites are included or withheld. The inserted bytes use the newline convention of the document's title line. Removing the note reconstructs the internal original byte for byte; this was verified by reading each public file back after writing it. No existing sentence, table row, equation, figure caption or link of those documents was modified.

- `technical_report.md` and `benchmark_results.md` also carry the data-source attribution for Figure 4 inside the note: a derived visualization of OEDB values, the data and article licenses stated separately, the researcher's reported direct download, and the unidentified exact version.
- The links in `technical_report.md` to `RESEARCH_PLAN.md`, `literature_review.md` and `agentic_log.md` are intentionally left as written. They do not resolve in this snapshot, and the note says so.

## 5. Excluded material and reasons

| Excluded | Reason |
|---|---|
| Internal `.git` directory and history | internal development history is not published; no copy of Git metadata |
| `RESEARCH_PLAN.md`, `docs/literature_review.md` | internal planning and literature notes; paper-derived text |
| `docs/agentic_log.md` (complete AI development log) | replaced by the summary in `AI_WORKFLOW.md` |
| `CLAUDE.md`, `.claude/` (skills, local settings) | agent configuration; third-party skill files |
| Internal `README.md` | internal file; replaced by the public `README.md` |
| `results/phase5/` (AI-assisted scientific review records, researcher assessments) | internal process records |
| `data/raw/`, `data/processed/` | OEDB data are not redistributed (`docs/data_acquisition.md`); the processed reference file holds every candidate outcome |
| Campaign histories and manifests (`results/phase4/benchmark/`, stage and rehearsal directories) and the per-attempt, per-fit, per-campaign, per-seed, trajectory and accepted-count tables (`attempts.csv`, `fits.csv`, `campaigns.csv`, `paired_per_seed.csv`, `trajectories.csv`, `by_accepted_count.csv`) | candidate-level or per-run records, not needed for the aggregate claims |
| Other Phase 4 files: `pytest_operating.log`, `closure_gradients.log`, helper and edit scripts, test temporary directories | not on the approved evidence list. The 193-test result is cited from an internal log that is not included. |
| `results/phase1/`, `results/phase2/`, other `results/phase3/` files, `results/audit/` other than `oedb_audit.json` (including `excluded_candidates.csv`, plots and the Figure 4 check) | internal development outputs; candidate-level rows or uncertain content, excluded rather than investigated |
| `third_party/` (official BEACON clone, scientific-agent-skills) | third-party code, obtained separately |
| `references/` (paper PDFs and extracted text) | third-party publications |
| Caches (`__pycache__`) and temporary files | unrelated to the research record |

Documents in this snapshot cite several of these items. Each document's note lists what is withheld, and `docs/technical_report.md` Section 13.2 names them as internal.

## 6. Internal research record and public research snapshot

The **internal research repository** is the complete record: its Git history, the full development log with the errors and corrections of the AI agent, the research plan, literature notes, the AI-assisted review records, all campaign histories and the data. It is retained unchanged and is not published.

The **public research snapshot** is a selected, frozen copy of the scientific source, the scientific documents and the evidence needed to read the claims, with public-facing documentation added. It was prepared to be read as a research portfolio. It is not an independent reproduction. The code was run only in the original research environment, the public copy itself has not been installed or run anywhere, and the records that would let a reader check every number (campaign histories, per-attempt tables) are not part of it. The aggregate tables, logs and figures are the unchanged outputs of the original runs.
