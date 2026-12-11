# SECSTAT

**SECSTAT** is an academic research project about how DDoS-like increases in network traffic affect a server's response time. It uses synthetic data and regression analysis to study that relationship, and lets users explore and predict response times under different traffic conditions.

## Purpose

The project asks:

> How do abnormal increases in network traffic affect server response time, and can multiple and polynomial regression models explain and predict that effect?

SECSTAT is intended as a research and learning application. It is not an intrusion detection system, a DDoS tool, or a production service, and its conclusions will describe a simulated server rather than real attack measurements.

## Analysis workflow

The study uses these variables:

| Variable | Meaning | Role |
|---|---|---|
| `Packet_Rate` | Packets per second | Predictor |
| `Bandwidth` | Bandwidth utilization (%) | Predictor |
| `Active_Connections` | Number of active connections | Predictor |
| `CPU_Usage` | CPU utilization (%) | Predictor |
| `Response_Time` | Server response time (ms) | Outcome |
| `Traffic_Level` | Group derived from packet-rate ranges | Supporting group comparison |

The workflow generates synthetic observations for normal, elevated, and DDoS-like traffic; summarizes and inspects the data; fits multiple linear and polynomial regression models; checks model assumptions and compares candidate models; and predicts response time with prediction intervals. Descriptive statistics, correlation, one-way ANOVA, and Tukey HSD support the analysis.

The research question and objectives are documented in [docs/research/RESEARCH_PROPOSAL.md](docs/research/RESEARCH_PROPOSAL.md), variable definitions in [docs/research/VARIABLE_DICTIONARY.md](docs/research/VARIABLE_DICTIONARY.md), and methods in [docs/research/METHODOLOGY.md](docs/research/METHODOLOGY.md). Application interfaces are described in [docs/API_CONTRACT.md](docs/API_CONTRACT.md). The simulator accepts a seed and documents its generating assumptions so results can be reproduced and compared with the known generating relationship.

## Current project status

The repository now contains a runnable local Flask application and browser frontend. The backend provides dataset and simulation APIs, R-backed analysis and prediction APIs, and report generation. R-based features require R and the `jsonlite` R package; without them, Flask can start but analysis and prediction requests cannot complete. The local UI is served from the same Flask origin as the API.

Use [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md) for environment setup, server launch instructions, the frontend workflow, and runtime configuration. The API and architecture documents describe the contracts and design; the getting-started guide describes how to run the current implementation.

## Repository guide

| Path | Purpose / current contents |
|---|---|
| `r_engine/` | R statistical functions called by the backend runner |
| `simulation/` | Reproducible synthetic dataset generator and scenario description |
| `data/` | Dataset dictionary, provenance documentation, and raw/processed runtime data |
| `docs/research/` | Research questions, hypotheses, methods, and results log |
| `backend/` | Flask app, API routes, services, SQLite access, validation, and R runner |
| `frontend/` | Dashboard and application pages, browser-side API calls, styles, and assets |
| `instance/` | Runtime database, fitted models, and temporary R job files |
| `tests/` | Backend and simulator tests |
| `reports/` | Generated reports and report figures |
| `docs/` | Setup, architecture, API contracts, reproducibility, testing, and team instructions |
| `Roles.md` and `docs/Roles/` | Team role index and responsibilities |

## Getting started

For Windows setup and launch commands, follow [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md). In brief, install Flask and pandas in a Python environment, then run `python -m backend.app` from the repository root. The app is available at `http://127.0.0.1:5000`; R-based analysis and prediction also require `Rscript` and R's `jsonlite` package.

## Research limitation

All planned datasets are synthetic. Any future findings must be presented as results about the simulated system and must not be generalized to real servers or real DDoS incidents without independent real-world data.
