# API and R Function Contract

This document has two layers. The **HTTP API** is what the frontend calls on the Flask backend. The **R function contract** is what the backend calls in `r_engine/`.

## HTTP API (Flask, `/api`)

Contract between the frontend (`api.js`) and the Flask routes. The JSON below is **fixtures to build against**; all numbers are placeholders, not real results. Change this doc first if a shape has to change. Result column names are **proposed** and need confirming by M3, M8 and M5.

### Conventions

- JSON (UTF-8), except file upload (`multipart/form-data`) and report download. Ids are integers, timestamps ISO 8601 UTC.
- Success: `{"data": ...}`, lists add `"meta": {"count", "limit", "offset"}`. `204` has no body.
- Error: `{"error": {"code", "message", "details"?}}`. Failures are never returned as empty or success-shaped results.
- R data frame → array of row objects. Named list → object. `NaN`/`Inf` → `null`.
- Fitted R models never leave the server; they are referred to by `model_id`.
- Analysis and prediction calls are synchronous, under `R_TIMEOUT_SECONDS`.

| HTTP | `code` | When |
|---|---|---|
| 400 | `bad_request` | Malformed JSON, missing or wrong-typed field |
| 404 | `not_found` | Unknown route or id |
| 405 | `method_not_allowed` | Wrong method |
| 409 | `conflict` | Not allowed on this resource (e.g. deleting a raw dataset) |
| 413 | `payload_too_large` | Upload over `MAX_UPLOAD_MB` |
| 415 | `unsupported_media_type` | Upload is not a `.csv` |
| 422 | `validation_error` | Valid JSON, bad values. `details.fields` lists each problem |
| 500 | `internal_error` | Unexpected, nothing leaked |
| 502 | `r_engine_error` | R script failed |
| 504 | `r_timeout` | R exceeded the timeout |

```json
{"error": {"code": "validation_error", "message": "Request has invalid fields.", "details": {"fields": {"n_rows": "must be between 30 and 100000"}}}}
```

### Shared objects

**Dataset** (`kind`: `raw` or `processed`; `source`: `simulated` or `uploaded`; raw is immutable; `simulation` is `null` for uploads)

```json
{"id": 1, "name": "sim_seed42_n1000", "kind": "raw", "source": "simulated", "parent_id": null, "rows": 1000,
 "columns": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage", "Response_Time", "Traffic_Level"],
 "simulation": {"seed": 42, "generator_version": "0.1.0", "scenario_mix": {"normal": 0.6, "elevated": 0.25, "ddos_like": 0.15}},
 "created_at": "2026-12-06T19:55:00Z"}
```

**Run** (`status`: `completed` or `failed`; a failed run also carries an `error` object)

```json
{"id": 7, "type": "multiple-regression", "dataset_id": 1, "params": {"response": "Response_Time", "predictors": ["Packet_Rate", "Bandwidth"]},
 "status": "completed", "duration_ms": 842, "created_at": "2026-12-06T19:55:00Z"}
```

**Model** (`predictable` is `false` for e.g. ANOVA models)

```json
{"id": 3, "run_id": 7, "dataset_id": 1, "type": "multiple-regression", "label": "Response_Time ~ Packet_Rate + Bandwidth",
 "response": "Response_Time", "predictors": ["Packet_Rate", "Bandwidth"], "predictable": true, "created_at": "2026-12-06T19:55:00Z"}
```

---

### Health

`GET /api/health` → `{"data": {"status": "ok", "env": "development", "routes": {"simulation": "registered", "datasets": "pending", ...}}}` (`pending` = route module not implemented yet).

### Simulation (`routes/simulation.py`)

**`GET /api/simulation/scenarios`**: options for the Simulation Lab (scenarios from `scenarios.json`, defaults and limits from `config.py`).

```json
{"data": {"scenarios": [{"key": "normal", "label": "Normal traffic", "description": "Baseline load."},
                        {"key": "elevated", "label": "Elevated traffic", "description": "Heavy legitimate load."},
                        {"key": "ddos_like", "label": "DDoS-like traffic", "description": "Sustained abnormal surge."}],
          "defaults": {"n_rows": 1000, "seed": 42, "scenario_mix": {"normal": 0.6, "elevated": 0.25, "ddos_like": 0.15}},
          "limits": {"min_rows": 30, "max_rows": 100000}}}
```

**`POST /api/simulation/generate`**: seeded, reproducible, stored as an immutable raw dataset. `scenario_mix`, `seed`, `name` optional; shares sum to 1.

```json
{"n_rows": 1000, "scenario_mix": {"normal": 0.6, "elevated": 0.25, "ddos_like": 0.15}, "seed": 42, "name": "my_run"}
```

→ `201` `{"data": {"dataset": {<Dataset>}, "preview": {"columns": [...], "rows": [{"Packet_Rate": 1200, "Bandwidth": 35.2, "Active_Connections": 410, "CPU_Usage": 28.4, "Response_Time": 95.1, "Traffic_Level": "Normal"}], "total_rows": 1000}}}`. Errors: `422`.

### Datasets (`routes/datasets.py`)

| Endpoint | Purpose |
|---|---|
| `GET /api/datasets` | List. Query: `kind`, `source`, `limit`, `offset` → `{"data": [<Dataset>], "meta": {...}}` |
| `POST /api/datasets` | Upload CSV (`file`, optional `name`) → `201` + Dataset |
| `GET /api/datasets/{id}` | One Dataset |
| `GET /api/datasets/{id}/preview` | Query: `limit` (default 20, max 200), `offset` → `{"data": {"columns": [...], "rows": [...], "total_rows": 1000}}` |
| `GET /api/datasets/{id}/summary` | Column types and missing values (below) |
| `DELETE /api/datasets/{id}` | Processed datasets only → `204`. Raw, or in use by runs → `409` |

Upload: `.csv`, UTF-8, header row, up to `MAX_UPLOAD_MB`, stored under a generated name. The 5 variables (`Packet_Rate`, `Bandwidth`, `Active_Connections`, `CPU_Usage`, `Response_Time`) must be present and numeric; `Traffic_Level` is optional. Errors: `413`, `415`, `422` with `details: {"missing_columns": [...], "non_numeric_columns": [...]}`.

```json
{"data": {"rows": 1000, "columns": [
  {"name": "Packet_Rate", "type": "numeric", "missing_count": 0, "missing_pct": 0.0},
  {"name": "Traffic_Level", "type": "categorical", "missing_count": 0, "missing_pct": 0.0, "levels": ["Normal", "Elevated", "DDoS-like"]}]}}
```

### Analysis (`routes/analysis.py`)

**`POST /api/analysis/{type}`** with `{"dataset_id": 1, "params": {...}}`. `type` is whitelisted (table below, mirrored in `ANALYSIS_TYPES`); unknown → `404`. Param names must be dataset columns, else `422`. Model-based types take their data from the model, so omit `dataset_id`; `validation` is the exception (`dataset_id` = reference data, required).

| `type` | R function | `params` (optional in brackets) | `result` keys |
|---|---|---|---|
| `descriptive` | `descriptive_statistics` | [`columns`] | `statistics` |
| `correlation` | `correlation_analysis` | [`columns`] | `correlations`, `p_values` |
| `simple-regression` | `fit_simple_regression` | `response`, `predictor` | `coefficients`, `fit` + `model_id` |
| `multiple-regression` | `fit_multiple_regression` | `response`, `predictors` | `coefficients`, `fit` + `model_id` |
| `polynomial-regression` | `fit_polynomial_regression` | `response`, `predictor`, [`degree`=2, `additional_predictors`] | `coefficients`, `fit`, `terms` + `model_id` |
| `regression-plot` | `regression_plot_data` | `model_id`, `predictor`, `response`, [`points`=100] | `plot_data` |
| `anova` | `one_way_anova` | `response`, `group` | `anova`, `group_summary` + `model_id` |
| `posthoc` | `tukey_posthoc` | `model_id` (anova), [`confidence_level`=0.95] | `comparisons` |
| `diagnostics` | `regression_diagnostics` | `model_id` | `residuals`, `tests`, `influence` |
| `model-comparison` | `compare_models` | `model_ids` (2+, same dataset), `response`, `seed`, [`folds`=5] | `comparison` |
| `validation` | `validate_model` | `model_id`, `truth`, `tolerance` | `checks`, `passed` |

Proposed columns: `statistics` = `variable, n, mean, sd, min, q1, median, q3, max` · `correlations`/`p_values` = `variable` + one column per variable · `coefficients` = `term, estimate, std_error, t_value, p_value` · `fit` (1 row) = `n, r_squared, adj_r_squared, sigma, f_statistic, df_model, df_residual, p_value` · `terms` = `term, degree` · `plot_data` = `series` (`observed`/`fitted`), `x`, `y` · `anova` = `term, df, sum_sq, mean_sq, f_value, p_value` · `group_summary` = `group, n, mean, sd` · `comparisons` = `comparison, difference, lower, upper, adjusted_p_value` · `residuals` = `observation, fitted, residual, standardized_residual` · `tests` = `test, statistic, p_value` · `influence` = `observation, leverage, cooks_distance` · `comparison` = `model, adj_r_squared, aic, bic, nested_test_p_value, cv_rmse` · `checks` = `check, expected, actual, tolerance, passed`.

Every type returns the same envelope (`model_id` is `null` unless the type fits a model). Example, `multiple-regression`:

```json
{"data": {"run": {"id": 7, "type": "multiple-regression", "dataset_id": 1, "params": {"response": "Response_Time", "predictors": ["Packet_Rate", "Bandwidth"]}, "status": "completed", "duration_ms": 842, "created_at": "2026-12-06T19:55:00Z"},
          "model_id": 3,
          "result": {"coefficients": [{"term": "(Intercept)", "estimate": 10.0, "std_error": 2.0, "t_value": 5.0, "p_value": 0.001}],
                     "fit": [{"n": 1000, "r_squared": 0.8, "adj_r_squared": 0.79, "sigma": 25.0, "f_statistic": 500.0, "df_model": 2, "df_residual": 997, "p_value": 0.0}]}}}
```

Errors: `422`, `502`, `504`.

| Endpoint | Purpose |
|---|---|
| `GET /api/analysis/runs` | List runs, newest first. Query: `dataset_id`, `type`, `limit`, `offset` |
| `GET /api/analysis/runs/{id}` | Same shape as the run response above |
| `GET /api/analysis/models` | Fitted models for dropdowns. Query: `dataset_id`, `predictable` → `[<Model>]` |

### Prediction (`routes/prediction.py`)

**`GET /api/prediction/load-levels`**: fixed bands from `config.py` (lower inclusive, upper exclusive, `null` = open).

```json
{"data": {"metric": "Response_Time", "unit": "ms", "bands": [{"label": "low", "min": 0, "max": 200}, {"label": "moderate", "min": 200, "max": 500}, {"label": "high", "min": 500, "max": 1000}, {"label": "critical", "min": 1000, "max": null}]}}
```

**`POST /api/prediction`**: `inputs` must be exactly the model's predictors, numeric and within the plausible ranges in `config.py` (never clamped). `interval_level` optional (default 0.95). Model must be `predictable`.

```json
{"model_id": 3, "inputs": {"Packet_Rate": 5000, "Bandwidth": 55.0}, "interval_level": 0.95}
```

→ `200`. `warnings` is `[{"code", "variable", "message"}]`, e.g. `extrapolation` when an input is outside the training range; may be empty.

```json
{"data": {"model_id": 3, "inputs": {"Packet_Rate": 5000, "Bandwidth": 55.0}, "predicted_response_time_ms": 412.7,
          "interval": {"level": 0.95, "lower": 350.2, "upper": 475.2},
          "load_level": {"label": "moderate", "metric": "Response_Time", "value": 412.7}, "warnings": []}}
```

**`POST /api/prediction/curve`**: data for the packet rate vs response time chart. Other predictors default to their training means (echoed back in `fixed`); `points` default 100 (max 500); `observed_limit` default 500 (0 = none, deterministic sample).

```json
{"model_id": 3, "predictor": "Packet_Rate", "points": 100, "fixed": {"Bandwidth": 55.0}, "interval_level": 0.95, "observed_limit": 500}
```

→ `200` (arrays abbreviated):

```json
{"data": {"model_id": 3, "predictor": "Packet_Rate", "response": "Response_Time", "fixed": {"Bandwidth": 55.0},
          "curve": [{"x": 500, "fitted": 60.0, "lower": 40.0, "upper": 80.0}], "observed": [{"x": 1200, "y": 95.1}]}}
```

Errors (both POSTs): `404` unknown model, `422`, `502`, `504`.

### Reports (`routes/reports.py`)

| Endpoint | Purpose |
|---|---|
| `GET /api/reports` | List. Query: `limit`, `offset` |
| `POST /api/reports` | Generate from stored runs → `201` + Report |
| `GET /api/reports/{id}` | One Report |
| `GET /api/reports/{id}/download` | The file, as an attachment. Looked up by id, never by a path from the request |
| `DELETE /api/reports/{id}` | `204` |

`POST` body: `{"title": "DDoS impact on response time", "run_ids": [7, 9], "format": "html"}` (`format`: `html` or `markdown`; at least one existing run, else `422`).

```json
{"id": 4, "title": "DDoS impact on response time", "format": "html", "run_ids": [7, 9], "status": "ready", "size_bytes": 48213, "created_at": "2026-12-06T20:05:00Z", "download_url": "/api/reports/4/download"}
```

### Open points

Placeholders in `config.py` until someone confirms:

1. **Load-level metric and band edges.** Bands on predicted `Response_Time` (assumed) or `CPU_Usage`? Owner: M1, M2.
2. **`Traffic_Level` on upload:** required, optional (assumed) or derived from `Packet_Rate`? Owner: M2, M4.
3. **Deletable datasets:** processed only (assumed). Owner: M4.
4. **Report formats:** `html` + `markdown` for v1, PDF later. Owner: M4.
5. **Model storage:** runner saves fitted models (e.g. `.rds`) and returns `model_id`. Owner: M5, M4.
6. **Result column names** above. Owner: M3, M8, M5.
7. **Plausible upper ranges** for `Packet_Rate`, `Active_Connections`, `Response_Time`. Owner: M2.

---

## R function contract

This contract defines the planned R analysis functions in `r_engine/`. The planned Python backend invokes these scripts through `Rscript`; the runner and data serialization are not implemented yet. R functions return `data.frame` values or named `list` values as shown below. Keep names and columns aligned when implementing the scripts and backend handoff.

Input data uses the project variables `Packet_Rate`, `Bandwidth`, `Active_Connections`, `CPU_Usage`, and `Response_Time`; `Traffic_Level` is used for group comparisons. Functions that accept `data` require a data frame. The Python backend is responsible for input validation and missing-value handling before passing data to the R scripts.

### Statistical functions (`r_engine/`)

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

### Backend handoff

Python services live under `backend/services/`; they are not R services and are outside this R function contract. The backend runner must preserve the function inputs and result fields above when it is implemented. Keep input errors explicit; do not substitute empty or success-shaped results for failed analyses.

### Execution

The Flask backend is intended to invoke the scripts in `r_engine/` through `backend/r_engine/r_runner.py`. The runner, data exchange format, and script entry points still need implementation. There is no `R/` source tree in the current project layout.