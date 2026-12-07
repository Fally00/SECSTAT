## Project architecture

```
SECSTAT/
|
|-- README.md                                    — M1 [Rayan]
|-- Roles.md                                     — M1 [Rayan]
|
|-- backend/                                     -- Python Flask API
|   |-- app.py                                   — M1 [Rayan] & M6 [Abdelrahman]
|   |-- config.py                                — M1 [Rayan]
|   |-- database.py                              — M4 [Jomana]
|   |
|   |-- routes/                                  -- API endpoints
|   |   |-- analysis.py                           — M1 [Rayan]
|   |   |-- datasets.py                           — M1 [Rayan]
|   |   |-- prediction.py                         — M1 [Rayan]
|   |   |-- reports.py                            — M1 [Rayan]
|   |   `-- simulation.py                         — M1 [Rayan]
|   |
|   |-- r_engine/
|   |   `-- r_runner.py                           — M5 [Haneen]
|   |
|   |-- services/
|   |   |-- analysis_service.py                   — M5 [Haneen]
|   |   |-- dataset_service.py                    — M4 [Jomana]
|   |   |-- prediction_service.py                 — M5 [Haneen]
|   |   |-- report_service.py                     — M4 [Jomana]
|   |   `-- simulation_service.py                 — M4 [Jomana]
|   |
|   `-- utils/
|       |-- helpers.py                            — M1 [Rayan]
|       `-- validators.py                         — M5 [Haneen]
|
|-- data/
|   |-- raw/                                      — M1 [Rayan]
|   |-- processed/                                — M1 [Rayan]
|   |-- DATA_DICTIONARY.md                        — M1 [Rayan]
|   `-- DATA_PROVENANCE.md                        — M1 [Rayan]
|
|-- docs/                                        — M1 [Rayan] (project-level docs)
|   |-- API_CONTRACT.md                           — M1 [Rayan]
|   |-- ARCHITECTURE.md                           — M1 [Rayan]
|   |-- PROJECT_PLAN.md                           — M1 [Rayan]
|   |-- REPRODUCIBILITY.md                        — M1 [Rayan] (with M9 [Omar Tarek])
|   |-- TESTING.md                                — M1 [Rayan] (with M9 [Omar Tarek])
|   |
|   |-- Roles/
|   |   |-- Instructions.md                       — M1 [Rayan]
|   |   |-- M1_Rayan.md                           — M1 [Rayan]
|   |   |-- M2_Remas.md                           — M2 [Remas]
|   |   |-- M3_Basouny.md                         — M3 [Basouny]
|   |   |-- M4_Jomana.md                          — M4 [Jomana]
|   |   |-- M5_Haneen.md                          — M5 [Haneen]
|   |   |-- M6_Abdelrahman.md                     — M6 [Abdelrahman]
|   |   |-- M7_Nabila.md                          — M7 [Nabila]
|   |   |-- M8_Tamim.md                           — M8 [Tamim]
|   |   `-- M9_Omar_Tarek.md                      — M9 [Omar Tarek]
|   |
|   `-- research/
|       |-- RESEARCH_PROPOSAL.md                  — M2 [Remas]
|       |-- RESULTS_LOG.md                        — M2 [Remas]
|       `-- VARIABLE_DICTIONARY.md                — M2 [Remas]
|
|-- frontend/                                    -- HTML, CSS and JavaScript UI
|   |-- index.html                               — M1 [Rayan]
|   |
|   |-- assets/
|   |   |-- icons/
|   |   `-- images/
|   |       `-- SECSTAT Logo.jpg                 — M7 [Nabila]
|   |
|   |-- css/
|   |   |-- layout.css                            — M7 [Nabila] & M1 [Rayan]
|   |   |-- pages.css                             — M7 [Nabila] & M1 [Rayan]
|   |   `-- style.css                             — M7 [Nabila] & M1 [Rayan]
|   |
|   |-- js/
|   |   |-- analysis.js                           — M7 [Nabila]
|   |   |-- api.js                                — M6 [Abdelrahman] & M1 [Rayan]
|   |   |-- app.js                                — M6 [Abdelrahman] & M1 [Rayan]
|   |   |-- charts.js                             — M7 [Nabila]
|   |   |-- dashboard.js                          — M6 [Abdelrahman]
|   |   |-- datasets.js                           — M6 [Abdelrahman]
|   |   |-- predictor.js                          — M2 [Remas] & M7 [Nabila]
|   |   `-- simulation.js                         — M6 [Abdelrahman]
|   |
|   `-- pages/
|       |-- datasets.html                         — M6 [Abdelrahman]
|       |-- diagnostics.html                      — M7 [Nabila]
|       |-- model_comparison.html                 — M7 [Nabila]
|       |-- predictor.html                        — M2 [Remas] & M7 [Nabila]
|       |-- regression.html                       — M7 [Nabila] & M6 [Abdelrahman]
|       |-- reports.html                          — M7 [Nabila]
|       |-- simulation.html                       — M6 [Abdelrahman]
|       `-- traffic_levels.html                    — M7 [Nabila] & M6 [Abdelrahman]
|
|-- r_engine/                                    -- R statistical functions
|   |-- anova_one_way.R                           — M8 [Tamim], with M1 [Rayan] assisting
|   |-- correlation.R                             — M8 [Tamim], with M1 [Rayan] assisting
|   |-- descriptive.R                             — M8 [Tamim], with M1 [Rayan] assisting
|   |-- diagnostics.R                             — M8 [Tamim], with M1 [Rayan] assisting
|   |-- model_comparison.R                        — M3 [Basouny]
|   |-- multiple_regression.R                     — M3 [Basouny]
|   |-- polynomial_regression.R                   — M3 [Basouny]
|   |-- posthoc.R                                 — M8 [Tamim], with M1 [Rayan] assisting
|   |-- prediction.R                              — M3 [Basouny]
|   |-- regression_plots.R                        — M3 [Basouny]
|   |-- simple_regression.R                       — M3 [Basouny]
|   `-- validation_tests.R                        — M9 [Omar Tarek]
|
|-- reports/
|   |-- figures/                                  — M7 [Nabila]
|   `-- generated/                                — M4 [Jomana]
|
|-- simulation/                                  — M1 [Rayan]
|   |-- SIMULATION_MODEL.md                       — M1 [Rayan]
|   |-- generate_dataset.py                       — M1 [Rayan]
|   `-- scenarios.json                            — M1 [Rayan]
|
`-- tests/                                       — M9 [Omar Tarek]
    |-- test_analysis.py                          — M9 [Omar Tarek]
    |-- test_prediction.py                        — M9 [Omar Tarek]
    `-- test_reproducibility.py                   — M9 [Omar Tarek]
```
