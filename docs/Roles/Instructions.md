# SECSTAT — Team Roles & Responsibilities

## Team Structure

- **Team size:** 9 members
- **Project Leader:** Member 1
- **Structure:** 5 teams
- **Workload balance:** Member 1 owns project coordination, documentation, application foundations, shared frontend work, common helpers, and simulation/data engineering; M8 owns supporting statistics scripts with M1 assisting.

Each member has clear responsibilities and file ownership. **No team works alone:** the Impact Predictor only works if every link in the delivery chain below works, so every role lists what it needs from other members and what it hands over.

---

## Team Organization

The team has 9 members in 5 teams. The teams depend on each other through a delivery chain (research → data → statistics → services → interface → testing), described below.

| Team | Members | Responsibility |
|---|---:|---|
| Leadership & Research | 2 | Architecture, function contract, research design, hypotheses, Impact Predictor page |
| Statistical Engineering | 2 | Regression, polynomial models, prediction, diagnostics, model comparison, validation |
| Services | 2 | Database, dataset, simulation, report, analysis and prediction services, validation of inputs |
| Interface | 2 | Data pages, dashboard, statistical pages, shared charts |
| Data & QA | 2 | Simulation/data engineering (M1) plus testing and reproducibility (M9) |

---

# How the Teams Depend on Each Other

## Development Roadmap

1. Research design and function contract.
2. Foundations: environment, project skeleton, simulator v1.
3. Core build: statistics functions, services, interface modules.
4. Integration: end-to-end prediction from dataset to Impact Predictor.
5. Testing and validation.
6. Final research paper and presentation.

---

## The delivery chain

```text
M2 defines variables & hypotheses
        ↓
M1 [Rayan] simulates the dataset (+ ground truth)
        ↓
M3 / M8 write the statistics functions (`r_engine/`), with M1 assisting M8
        ↓
M4 stores datasets, runs, reports    M5 validates inputs and runs analyses
        ↓                                   ↓
M1 / M6 connect everything through the Flask backend
        ↓
M6 / M7 / M2 show it in the browser interface (`frontend/`)
        ↓
M9 [Omar Tarek] tests and validates the whole chain end to end
```

## Dependency map

| Who needs it | From | What | Where it lives |
|---|---|---|---|
| M1 [Rayan] | M2 | Variable definitions, units, ranges, expected relationships | `docs/research/VARIABLE_DICTIONARY.md` |
| M3, M1 | M2 | Model equations, hypotheses, model selection criteria | `docs/research/HYPOTHESES.md`, `docs/research/METHODOLOGY.md` |
| M3, M4, M8 | M1 [Rayan] | Generator, dataset and the true generating equation | `simulation/`, `data/raw/` |
| M5 | M3, M8 | Statistics functions and their outputs | `r_engine/`, `docs/API_CONTRACT.md` |
| M5 | M4 | Datasets to analyze | `backend/services/dataset_service.py` |
| M4, M5 | M1 | Input validation, helpers, and configuration | `backend/utils/`, `backend/config.py` |
| M8 [Tamim] | M1 [Rayan] | Datasets and true generating equation for statistical analysis | `data/raw/`, `simulation/SIMULATION_MODEL.md` |
| M4 | M5 | Analysis and prediction results to store | `backend/services/analysis_service.py`, `backend/services/prediction_service.py` |
| M2, M6, M7 | M4, M5 | Service functions behind each page | `backend/services/` |
| M2, M6, M7 | M1 | Routes and shared frontend foundation | `backend/routes/`, `frontend/` |
| M2, M6 | M7 | Shared chart helpers | `frontend/js/charts.js` |
| M7 | M6 | Selected dataset shared between pages | `frontend/js/app.js` |
| M2, M5 | M3 | Which model is the final predictor | `r_engine/model_comparison.R` |
| M9 [Omar Tarek] | M1 [Rayan] | Ground truth to check that the models recover it | `simulation/SIMULATION_MODEL.md` |
| M9 [Omar Tarek] | Everyone | Merged code, seeds, reference results | `tests/` |
| Everyone | M9 [Omar Tarek] | Bug reports and test results | `docs/TESTING.md` |

**Example:** the Impact Predictor page (M2, M7) needs a chart helper from M7, a prediction service from M5, a prediction function and model choice from M3, and a dataset from M1 [Rayan].

---

# Team Collaboration Rules

1. Every member is responsible for their assigned files and deliverables.
2. Project-level Markdown documentation is maintained by M1 [Rayan]. Research content is owned by M2 [Remas].
3. Do not modify another team's module without coordinating with its owner.
4. All code goes through Git branches and pull requests.
5. Every major feature has at least one test.
6. Statistical calculations live in `r_engine/` and are not duplicated in services or interface files. The load-level bands are fixed thresholds, not statistics.
7. **Interfaces first:** any new or changed function input or returned column is added to `docs/API_CONTRACT.md` before the code is written.
8. **Mock until real:** if you are waiting for another team, write a stub that returns sample data matching the function contract, and tell the owner and Member 1 the same day.
9. M1 [Rayan] records simulator changes in `SIMULATION_MODEL.md` with a version bump and notifies M3 [Basouny], M8 [Tamim] and M9 [Omar Tarek].
10. Raw data is never overwritten, and every dataset records its seed and simulator version.
11. Research conclusions must be supported by actual results and must state that the data is simulated.
12. Interface modules follow the shared theme.
13. Long-running R jobs use timeouts.
14. Each team documents its component well enough for others to maintain it.
15. Work on a feature branch and request review from listed owners before merging shared changes.
16. Keep the architecture and role assignments aligned; document reproducibility details and report relevant test results with each change.

---

# Final Responsibility

Every team delivers a working, documented and tested component, and every handoff in the delivery chain is part of that delivery.

The Project Leader coordinates the whole application, reviews integration, and makes sure the components work together.

**SECSTAT is one integrated prediction system, not five disconnected projects.**
