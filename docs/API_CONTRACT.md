# API and R Function Contract

This contract defines the planned R analysis functions in `r_engine/`. The planned Python backend invokes these scripts through `Rscript`; the runner and data serialization are not implemented yet. R functions return `data.frame` values or named `list` values as shown below. Keep names and columns aligned when implementing the scripts and backend handoff.

Input data uses the project variables `Packet_Rate`, `Bandwidth`, `Active_Connections`, `CPU_Usage`, and `Response_Time`; `Traffic_Level` is used for group comparisons. Functions that accept `data` require a data frame. The Python backend is responsible for input validation and missing-value handling before passing data to the R scripts.

## Statistical functions (`r_engine/`)

| File and function | Inputs | Returns |
|---|---|---|
| `descriptive.R` — `descriptive_statistics(data, columns = names(data))` | Data frame; optional column names | `data.frame` with one row per selected variable and descriptive measures |
| `correlation.R` — `correlation_analysis(data, columns = NULL)` | Data frame; optional numeric column names | `list(correlations = data.frame, p_values = data.frame)` |
| `simple_regression.R` — `fit_simple_regression(data, response, predictor)` | Data frame; response and predictor column names | `list(model, coefficients = data.frame, fit = data.frame)` |
| `multiple_regression.R` — `fit_multiple_regression(data, response, predictors)` | Data frame; response and predictor column names | `list(model, coefficients = data.frame, fit = data.frame)` |
| `polynomial_regression.R` — `fit_polynomial_regression(data, response, predictor, degree = 2, additional_predictors = NULL)` | Data frame; response, focal predictor, degree, optional covariates | `list(model, coefficients = data.frame, fit = data.frame, terms = data.frame)` |
| `prediction.R` — `predict_response(model, new_data, interval_level = 0.95)` | Fitted model; data frame of predictor values; interval level | `data.frame` with fitted response and lower/upper prediction limits |
| `regression_plots.R` — `regression_plot_data(data, model, predictor, response, points = 100)` | Data frame, fitted model, selected columns, grid size | `data.frame` of observed values and fitted curve coordinates |
| `anova_one_way.R` — `one_way_anova(data, response, group)` | Data frame; response and group column names | `list(anova = data.frame, group_summary = data.frame)` |
| `posthoc.R` — `tukey_posthoc(anova_model, confidence_level = 0.95)` | One-way ANOVA model; confidence level | `data.frame` of pairwise comparisons and adjusted p-values |
| `diagnostics.R` — `regression_diagnostics(model, data)` | Fitted regression model and its data frame | `list(residuals = data.frame, tests = data.frame, influence = data.frame)` |
| `model_comparison.R` — `compare_models(models, data, response, folds = 5, seed)` | Named list of fitted models; data frame; response name; fold count and seed | `data.frame` with adjusted R², AIC, BIC, nested-test result where applicable, and cross-validated RMSE |
| `validation_tests.R` — `validate_model(model, reference_data, truth, tolerance)` | Fitted model, reference data frame, generating-truth list, tolerance | `list(checks = data.frame, passed = logical)` |

`model` values are fitted R model objects, not tabular results. Model-summary tables in returned lists use data frames.

## Backend handoff

Python services live under `backend/services/`; they are not R services and are outside this R function contract. The backend runner must preserve the function inputs and result fields above when it is implemented. Keep input errors explicit; do not substitute empty or success-shaped results for failed analyses.

## Execution

The Flask backend is intended to invoke the scripts in `r_engine/` through `backend/r_engine/r_runner.py`. The runner, data exchange format, and script entry points still need implementation. There is no `R/` source tree in the current project layout.
