
# 2. Statistical Engineering — R Development
 
**Member:** M8 [Tamim]
 
**Primary ownership:** Supporting statistical R development for descriptive analysis, hypothesis testing, and regression diagnostics.
 
## M8 [Tamim] — R Developer
 
### Responsibilities
 
- Own and maintain the supporting R scripts for descriptive statistics, correlation, one-way ANOVA, Tukey HSD, and regression diagnostics (`diagnostics.R`: residuals, normality, heteroscedasticity, multicollinearity/VIF, influential points), returning JSON as defined in the API contract.
- Develop and maintain these scripts in `r_engine/`, following the agreed API contract and returning its defined JSON structure.
- Work with M1 [Rayan], who helps review, integrate, and validate the scripts; use fitted models supplied by M3 [Basouny] for `diagnostics.R`.
### Assigned files
 
```text
r_engine/
├── descriptive.R
├── correlation.R
├── anova_one_way.R
├── posthoc.R
└── diagnostics.R
```
 
### Depends on
 
- **M1 [Rayan]:** datasets and the simulation model; help reviewing and integrating the R scripts.
- **M3 [Basouny]:** fitted models for regression diagnostics and agreed model output structure.
- **M5 [Haneen]:** the R input and output contract for analysis integration.
### Provides to
 
- **M1 [Rayan], M5 [Haneen], M7 [Nabila]:** supporting R scripts and their results.
- **M3 [Basouny]:** regression diagnostics results and feedback on model assumptions.
- **M9 [Omar Tarek]:** R output and diagnostics for ground-truth validation.
### Timeline
 
| Phase | Task |
|---|---|
| 1. Research design & contracts | Agree the R input/output structure and statistical requirements with M1, M2, and M3 |
| 2. Foundations | Build descriptive and correlation scripts and align their JSON with the API contract |
| 3. Core build | Implement one-way ANOVA, Tukey HSD, and regression diagnostics |
| 4. Integration | Integrate and validate the supporting R scripts with M1 and M5 |
| 5. Testing & validation | Resolve diagnostics and output issues with M1, M3, and M9 [Omar Tarek] |
| 6. Final report & presentation | Provide reproducible statistical results for the final report |
