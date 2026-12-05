
## M2 [Remas] — Research Co-Lead & Impact Predictor
 
**Primary ownership:** Research content and the main interface of the system, the Impact Predictor.
 
### Responsibilities
 
- Define the research problem and research questions.
- Formulate the statistical hypotheses (H1–H4).
- Define every variable: unit, realistic range, expected direction and expected nonlinearity. M1 [Rayan] builds the simulator from these definitions.
- Write the methodology: model equations and model selection criteria.
- Coordinate statistical requirements with the R team.
- Keep `RESULTS_LOG.md` up to date from M3, M1, and M9 [Omar Tarek] outputs and interpret the results for the paper.
- Build the Impact Predictor page: input form, predicted response time with interval, load level, and the packet rate versus response time chart.
### Assigned files
 
```text
docs/research/
├── RESEARCH_PROPOSAL.md
├── HYPOTHESES.md
├── VARIABLE_DICTIONARY.md
├── METHODOLOGY.md
└── RESULTS_LOG.md
 
frontend/
├── pages/
│   └── predictor.html
└── js/
    └── predictor.js
```
 
Member 2 owns the research content. Member 1 integrates it into the project-level documentation.
 
### Depends on
 
- **M1 [Rayan]:** the dataset and ground truth, to judge whether the results make sense.
- **M3 [Basouny]:** the prediction output and the final model choice (`model_comparison.R`).
- **M1 [Rayan], M5 [Haneen]:** the prediction endpoint; M8 [Tamim] owns diagnostics (`diagnostics.R`) with M1 assisting.
- **M7 [Nabila]:** `charts.js` for the Plotly chart.
### Provides to
 
- **M1 [Rayan]:** variable definitions and relationships for the simulator.
- **M3 [Basouny]:** hypotheses, equations, selection criteria.
- **M1 [Rayan]:** research content for documentation and the paper.
### Timeline
 
| Phase | Task |
|---|---|
| 1. Research design & contracts | Research question, hypotheses, variable dictionary, methodology; hand definitions to M1 [Rayan] and equations/criteria to M3 |
| 2. Foundations | Predictor page layout and form using M1's design system |
| 3. Core build | Connect the predictor to the prediction endpoint; add load level display |
| 4. Integration | Add the packet rate versus response time chart; test with the final model |
| 5. Testing & validation | Check results against hypotheses; update `RESULTS_LOG.md` |
| 6. Final report & presentation | Write the research sections of the paper; prepare the demo |
 
---
