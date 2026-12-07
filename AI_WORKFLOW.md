# AI-Assisted Research Workflow

This project was developed in a researcher-directed, AI-assisted workflow. This file summarizes that workflow. The complete internal development log is not published (see [SOURCE_SNAPSHOT.md](SOURCE_SNAPSHOT.md), Section 5).

## Disclosure

The project was directed by Hyungjun Kim, who is responsible for its scientific content and conclusions.

The researcher established the research objectives, evaluated and approved methodological proposals, defined the acceptance criteria through iterative discussion, and directed corrections when issues were identified.

AI tools assisted with research planning, implementation, test development, approved numerical experiments, statistical analysis, verification and documentation. Verification routines were developed within the same AI-assisted development process. The scientific critical-thinking, statistical and integrated review stages were also AI-assisted and researcher-directed.

## Tools acknowledged

- **ChatGPT** (OpenAI) was used as an additional AI assistant in the researcher-directed process, including for checking the public licensing sources used for this public snapshot.
- **Claude Code** (Anthropic), using Sonnet and Opus models, was used for implementation, test development, approved numerical runs, analysis and documentation inside the project directory.

The roles were not exclusive: several tools and several sessions contributed to planning, implementation, execution, verification, analysis and documentation, and a per-task attribution to a specific model is not claimed. The tool names are acknowledgements, not endorsements.

## Process

The work proceeded in phases, each closed by a researcher decision: data audit, official-code verification, virtual SDL implementation, fitting reliability and fault handling, a frozen benchmark, and review and documentation. The agent was expected to inspect, plan, obtain researcher review for scientific choices, test, implement, run, review the diff and log, and to stop at phase boundaries for approval.

Scientific choices were the researcher's: the candidate pool, the input representation and kernel, the evaluation metrics, the fault rates, the seeds and the fitting policy. Verification criteria were written before the runs they governed. Failed criteria were reported rather than relaxed. Examples recorded in the technical report are the two failing synthetic tests that were kept with their tolerances, the conditional pass of the official-code gate, and the fitting-tolerance study that was declared unresolved before a bounded-restart policy was adopted. The internal development log also records errors made by the AI agent and the corrections the researcher directed. The protocol and configuration were frozen in a Git commit before any benchmark seed was run.

## What this does not establish

Using more than one AI tool is not independent validation. The AI-assisted scientific review was conducted within the same researcher-directed development process. It is **not** independent human peer review and it is not external validation. The implementation, the verification scripts and the review stages share that process. The repository has not been reproduced by an external researcher or tested in a clean external environment.

AI-assisted code and analysis can contain errors that the checks in this repository did not detect. Readers should treat the results as a documented, researcher-directed investigation and should examine the tests, the frozen protocol and the limitations in [docs/technical_report.md](docs/technical_report.md) before relying on any of it.
