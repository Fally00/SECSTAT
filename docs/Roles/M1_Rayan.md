# 1. Leadership, Research & Core Application
 
**Members:** M1 (Project Leader) + M2 (Research Co-Lead)
 
## M1 [Rayan] — Project Leader
 
**Primary ownership:** Project documentation, API contract, Flask foundation, routes, shared frontend foundation, and simulation/data engineering. M1 also helps M8 with the supporting R scripts listed in M8's role.
 
### Responsibilities
 
- Lead and coordinate all five teams.
- Create and maintain all project-level Markdown documentation.
- Define the overall architecture.
- Build the Flask application foundation and organize the API routes.
- Write and maintain `docs/API_CONTRACT.md` with the R, backend and frontend teams, including mock responses so teams can build in parallel.
- Build the shared frontend layout and design system.
- Review pull requests and manage integration.
- Track milestones and make sure the project meets the course requirements.
- Build and version the simulator from M2's variable definitions, including normal, elevated, and DDoS-like scenarios; correlated predictors within physical limits; and seeded, reproducible generation with a nonlinear `Response_Time`.
- Record the true generating equation and assumptions in `SIMULATION_MODEL.md`; generate immutable raw datasets and processed copies; sanity-check the data; and provide seed, version, parameters, and variable details for the data dictionary and provenance.
- Help M8 with the supporting R scripts for descriptive statistics, correlation, one-way ANOVA, Tukey HSD, and regression diagnostics (`diagnostics.R`: residuals, normality, heteroscedasticity, multicollinearity/VIF, influential points), including review and integration against the API contract. M8 owns and maintains these scripts.
- Write `validators.py` and `helpers.py` (required columns, types, plausible ranges, agreed with M2 and M8) for M4 and M5 to use.
- Maintain the data dictionary and data provenance from the simulator settings and generated datasets.
### Assigned files
 
```text
README.md
ROLES.md
CONTRIBUTING.md
 
docs/
├── ARCHITECTURE.md
├── API_CONTRACT.md
├── PROJECT_PLAN.md
├── TESTING.md
└── REPRODUCIBILITY.md
 
backend/
├── app.py
├── config.py
└── routes/
    ├── simulation.py
    ├── datasets.py
    ├── analysis.py
    ├── prediction.py
    └── reports.py
 
frontend/
├── index.html
├── css/
│   ├── style.css
│   ├── layout.css
│   └── pages.css
├── js/
│   ├── app.js
│   └── api.js
└── assets/
    ├── images/
    └── icons/

simulation/
├── SIMULATION_MODEL.md
├── generate_dataset.py
└── scenarios.json

data/
├── raw/
├── processed/
├── DATA_DICTIONARY.md
└── DATA_PROVENANCE.md
```
 
**Supporting files**
 
```text
backend/utils/
├── validators.py          (from M5 [Haneen] )
└── helpers.py             (from M5 [Haneen] )
 
```
 
---
### Depends on
 
- **M2 [Remas]:** research scope and hypotheses for the plan and architecture; plausible variable ranges for the validators.
- **M2 [Remas]:** variable definitions and expected relationships for the simulator.
- **M3 [Basouny]:** fitted models for M8's `diagnostics.R` and the JSON structure each R script returns.
- **M4 [Jomana], M5 [Haneen]:** the services the routes call.
- **M8 [Tamim]:** R script output requirements and results for integration.
### Provides to
 
- **Everyone:** API contract, mock responses, architecture decisions.
- **M2 [Remas], M6 [Abdelrahman], M7 [Nabila]:** `api.js`, shared layout and design system.
- **M4 [Jomana], M5 [Haneen]:** `validators.py` and `helpers.py`.
- **M5 [Haneen], M7 [Nabila]:** the descriptive, correlation, ANOVA, Tukey and diagnostics R scripts owned by M8, and their results.
- **M3 [Basouny], M8 [Tamim], M9 [Omar Tarek]:** regression diagnostics results (`diagnostics.R`).
### Timeline
 
| Phase | Task |
|---|---|
| 1. Research design & contracts | Draft `API_CONTRACT.md` with mock responses; project plan and architecture |
| 2. Foundations | Flask app, config, route skeleton; shared layout and design system; simulator v1 and first dataset; `validators.py` and `helpers.py` v1; help M8 integrate `descriptive.R`, `correlation.R`, and `diagnostics.R` |
| 3. Core build | Implement routes against M4/M5 services; maintain `api.js`; add scenarios and finalize data provenance; help M8 integrate `anova_one_way.R` and `posthoc.R` |
| 4. Integration | Wire all routes to the real services; resolve contract mismatches; data provenance for the final datasets |
| 5. Testing & validation | Review PRs and bug fixes; final contract check |
| 6. Final report & presentation | Finalize documentation; coordinate paper and presentation |
 
---
