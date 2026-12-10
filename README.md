# SECSTAT

**SECSTAT** is an academic research project about how DDoS-like increases in network traffic affect a server's response time. It uses synthetic data and regression analysis to study that relationship and, once implemented, let users explore and predict response times under different traffic conditions.

## Purpose

The project asks:

> How do abnormal increases in network traffic affect server response time, and can multiple and polynomial regression models explain and predict that effect?

SECSTAT is intended as a research and learning application. It is not an intrusion detection system, a DDoS tool, or a production service, and its conclusions will describe a simulated server rather than real attack measurements.

## Planned analysis

The study uses these variables:

| Variable | Meaning | Role |
|---|---|---|
| `Packet_Rate` | Packets per second | Predictor |
| `Bandwidth` | Bandwidth utilization (%) | Predictor |
| `Active_Connections` | Number of active connections | Predictor |
| `CPU_Usage` | CPU utilization (%) | Predictor |
| `Response_Time` | Server response time (ms) | Outcome |
| `Traffic_Level` | Group derived from packet-rate ranges | Supporting group comparison |

The planned workflow is to generate synthetic observations for normal, elevated, and DDoS-like traffic; summarize and inspect the data; fit multiple linear and polynomial regression models; check model assumptions and compare candidate models; and predict response time with prediction intervals. Descriptive statistics, correlation, one-way ANOVA, and Tukey HSD support the analysis.

The research question and objectives are documented in [docs/research/RESEARCH_PROPOSAL.md](docs/research/RESEARCH_PROPOSAL.md), variable definitions in [docs/research/VARIABLE_DICTIONARY.md](docs/research/VARIABLE_DICTIONARY.md), and methods in [docs/research/METHODOLOGY.md](docs/research/METHODOLOGY.md). Application interfaces are described in [docs/API_CONTRACT.md](docs/API_CONTRACT.md). The simulator is intended to be seeded and its generating assumptions documented so results can be reproduced and compared with the known generating relationship.

## Current project status

The repository is currently a **project scaffold, not a runnable application**. The planned architecture is a Python/Flask backend, browser-based frontend, and R statistical scripts in `r_engine/`. The backend and R files are placeholders, and the simulator files are not implemented. The frontend described in the architecture has not yet been added to the repository.

There is no working UI, simulator, analysis pipeline, or prediction flow to launch yet. The role docs and contracts describe planned responsibilities and behavior; they should not be read as evidence that those features are already implemented. As implementation progresses, update this status and add setup and launch instructions here.

## Repository guide

| Path | Purpose / current contents |
|---|---|
| `r_engine/` | The 12 planned R statistical scripts listed in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); currently placeholders |
| `simulation/` | Planned simulator and model description; implementation is not yet available |
| `data/` | Dataset dictionary and provenance documentation; no generated dataset is currently provided |
| `docs/research/` | Research questions, hypotheses, methods, and results log |
| `backend/` | Python/Flask scaffold for routes, services, and R script execution; files are currently placeholders |
| `tests/` | Planned test location; test implementations are incomplete |
| `frontend/assets/` | Static image and icon assets, including the project logo |
| `reports/` | Report template and locations for generated reports and figures |
| `docs/` | Architecture, API/function contracts, reproducibility, testing, and team instructions |
| `Roles.md` and `docs/Roles/` | Team role index and responsibilities |

## Getting started

There is no run command yet because the backend, frontend, simulator, and R scripts have not been implemented. The planned architecture and function interfaces are described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/API_CONTRACT.md](docs/API_CONTRACT.md). See [docs/Roles/Instructions.md](docs/Roles/Instructions.md) for the team workflow.

## Research limitation

All planned datasets are synthetic. Any future findings must be presented as results about the simulated system and must not be generalized to real servers or real DDoS incidents without independent real-world data.
