# SECSTAT Testing, Validation & QA Report

**Maintained by:** M1 [Rayan] with M9 [Omar Tarek] (QA, Validation & Reproducibility)

This document summarizes the automated test suite, ground-truth validation against `simulation/SIMULATION_MODEL.md`, empirical feedback for the modeling and simulation teams, cross-machine verification results, and the active QA bug log.

All datasets evaluated here are synthetic (`MasterDataset.CSV` combines measured SDN flow features with simulated `CPU_Usage` and `Response_Time`). Validation results describe the simulated system only and are not empirical measurements of real servers or DDoS incidents.

---

## 1. Running the Test Suite

From the repository root, using the project virtual environment described in [GETTING_STARTED.md](GETTING_STARTED.md):

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

To run only M9's QA test modules:

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/test_reproducibility.py tests/test_analysis.py tests/test_prediction.py
```

### Live R Validation (Requires `Rscript` + `jsonlite`)

Tests that invoke `Rscript` directly run automatically when `Rscript` and the R `jsonlite` package are available (and skip cleanly with an explicit reason when R is not installed on the test machine). You can also run standalone ground-truth validation directly in R:

```powershell
Rscript -e "source('r_engine/validation_tests.R'); d <- read.csv('data/processed/MasterDataset.CSV'); print(validate_simulator_recovery(d, tolerance = 0.10))"
```

---

## 2. Test Coverage Matrix

| Test File | Scope | Key Checks |
| --- | --- | --- |
| `tests/test_generate_dataset.py` | Simulator core (M1) | Rounding/quantile helpers, six-column schema, stratified counts, split provenance |
| `tests/test_backend_configuration.py` | Backend wiring (M1) | Config loading, R script function declarations, path traversal rejection, route smoke checks |
| `tests/test_reproducibility.py` | Reproducibility & E2E (M9) | Simulator valid ranges, byte-identical seeded output, invalid simulator configs, checked-in `MasterDataset.CSV` & `D01.CSV`–`D04.CSV` provenance, ground-truth recovery, API simulation reproducibility (`raw_sha256`), and full `simulate → analyze → predict → report` chain |
| `tests/test_analysis.py` | API & Analysis QA (M9) | `validators.py` unit tests, dataset upload/query validation (`400`/`404`/`409`/`415`/`422`), all 11 `/api/analysis/<type>` endpoints and parameter guards, runs/models listing & `predictable=true` filtering, `502`/`504` error handling, `NaN`/`Inf` → `null` sanitization, R whitelist check, and live-R vs Python reference verification |
| `tests/test_prediction.py` | Impact Predictor QA (M9) | `GET /api/prediction/load-levels`, exact band boundaries (`low`/`moderate`/`high`/`critical`), known-equation point predictions, prediction intervals, extrapolation warnings, `POST /api/prediction/curve` defaults/overrides/deterministic sampling, input validation (`400`/`404`/`422`), and live-R widening interval checks |
| `r_engine/validation_tests.R` | R Ground-Truth Validation (M9) | `validate_model()` (variable presence, complete observations, finite reference predictions, coefficient recovery within relative/absolute tolerance), `compare_reference_predictions()`, and `validate_simulator_recovery()` |

---

## 3. Ground-Truth Validation Results (`MasterDataset.CSV`)

Reference dataset: `data/processed/MasterDataset.CSV` (`n = 5,000`, `seed = 42`, `generator_version = 1.0.0`, `Normal = 3,000`, `Elevated = 1,250`, `DDoS-like = 750`).
Stated validation tolerance: **10% relative error** (`tolerance = 0.10`) for coefficient recovery against `simulation/SIMULATION_MODEL.md`.

### 3.1 Exact Structural Equation Recovery

Using the documented `Load_Index` (`L`) scales from `data/processed/GenerationReport.json` (`Packet_Rate = 600.0`, `Bandwidth = 3.980780406132651`, `Active_Connections = 14.0`) and saturation term `S(L) = max(0, (L - 0.7) / 0.3)^3`:

| Model & Term | True Value | Estimated | Relative Error | Within 10% |
| --- | ---: | ---: | ---: | :---: |
| `CPU_Usage` — `(Intercept)` | `12.0000` | `11.9806` | `0.16%` | Pass |
| `CPU_Usage` — `Packet_Rate` (`75 / (3 * 600)`) | `0.0417` | `0.0417` | `0.10%` | Pass |
| `CPU_Usage` — `Bandwidth` (`75 / (3 * 3.9808)`) | `6.2802` | `6.2767` | `0.06%` | Pass |
| `CPU_Usage` — `Active_Connections` (`75 / (3 * 14)`) | `1.7857` | `1.7858` | `0.00%` | Pass |
| `Response_Time` — `(Intercept)` | `25.0000` | `24.9910` | `0.04%` | Pass |
| `Response_Time` — `Load_Index` (`L`) | `100.0000` | `104.1669` | `4.17%` | Pass |
| `Response_Time` — `CPU_Usage / 100` | `450.0000` | `445.2370` | `1.06%` | Pass |
| `Response_Time` — `S(L)` | `3500.0000` | `3523.7601` | `0.68%` | Pass |

- Structural `Response_Time` fit: `R² = 0.9531`, `RMSE = 25.39 ms` (matches configured `ε_RT ~ N(0, 25²)`).
- On the unsaturated, unclipped subset (`L <= 0.7` and all predictors below their 99th-percentile caps, `n = 4,572`), standard linear OLS `Response_Time ~ Packet_Rate + Bandwidth + Active_Connections + CPU_Usage` also recovers all five true parameters within **8.52%**:
  - `(Intercept)`: `24.10` vs `25.00` (`3.62%`)
  - `Packet_Rate`: `0.0586` vs `0.0556` (`5.50%`)
  - `Bandwidth`: `8.4744` vs `8.3736` (`1.20%`)
  - `Active_Connections`: `2.5838` vs `2.3810` (`8.52%`)
  - `CPU_Usage`: `4.4643` vs `4.5000` (`0.79%`)

### 3.2 Modeling Feedback for M1 [Rayan], M2 [Remas], and M3 [Basouny]

QA analysis of `MasterDataset.CSV` surfaced three statistical properties that affect model interpretation and hypotheses **H1–H4**:

1. **Severe Multicollinearity (High VIF):**
   Because `CPU_Usage = 12 + 75L + N(0, 3²)` is nearly a linear function of the three network features, Variance Inflation Factors in the 4-predictor multiple regression are:
   - `CPU_Usage`: **VIF = 30.88** (`R² = 0.9676` against the other predictors)
   - `Bandwidth`: **VIF = 14.84** (`R² = 0.9326`)
   - `Packet_Rate`: **VIF = 9.80** (`R² = 0.8980`)
   - `Active_Connections`: **VIF = 4.26** (`R² = 0.7652`)
   *Recommendation:* Report VIFs prominently in `diagnostics.R` output and consider noting collinearity between `CPU_Usage` and the network predictors when interpreting partial slopes.

2. **Minimal Nonlinearity Captured by `Packet_Rate²` Alone (H3):**
   Only **327 of 5,000 rows (6.54%)** exceed the saturation threshold `τ = 0.7` (max `L = 0.8415`). Adding a centered quadratic term for `Packet_Rate` to the 4-predictor linear model changes `R²` from `0.86677` to `0.86678` (`RMSE` `42.782` → `42.780`), because the cubic saturation term depends on the composite `Load_Index`, not `Packet_Rate` alone.
   *Recommendation:* Either document this empirically under H3 (a valid research finding about the composite load mechanism) or adjust `simulation/scenarios.json` (`saturation.threshold` or high-load coverage) with a simulator version bump if stronger univariate curvature in `Packet_Rate` is desired.

3. **`Traffic_Level` Group Mean Ordering (H4):**
   Mean `Response_Time` by `Traffic_Level` in `MasterDataset.CSV` is:
   - `Normal` (`n = 3,000`): `173.29 ms` (`SD = 57.97`)
   - `Elevated` (`n = 1,250`): `396.85 ms` (`SD = 95.43`)
   - `DDoS-like` (`n = 750`): `255.22 ms` (`SD = 62.95`)
   `DDoS-like` has a **lower** mean response time than `Elevated` because SDN attack label `1` takes precedence regardless of load, whereas `Elevated` selects the highest-load benign rows (top 29.4%). One-way ANOVA still finds significant group differences (H4), but the ordering must be explained accurately in the paper.

---

## 4. QA Bug & Findings Log

| ID | Severity | Area / File | Summary & Reproduction | Owner | Status |
| --- | --- | --- | --- | --- | --- |
| **QA-01** | High | `backend/r_engine/r_runner.py` (L65–67) & `r_engine/validation_tests.R` | `r_runner.py` passes the dataset CSV to every R function under the argument name `data`, whereas `validate_model` originally accepted only `reference_data`. Calling `POST /api/analysis/validation` failed in R with `unused argument (data = ...)`. | M9 / M5 | **Mitigated in `validation_tests.R`** (`validate_model` now accepts both `reference_data` and `data` alias). |
| **QA-02** | High | `backend/services/analysis_service.py` (L341–360) | Per `API_CONTRACT.md`, `POST /api/analysis/validation` accepts a reference `dataset_id` that may differ from the model's training dataset. However, `_get_model()` rejects any `dataset_id != model["dataset_id"]` with `422`. | M5 [Haneen] | **Open** (documented; requires M5 coordination). |
| **QA-03** | Medium | `backend/services/prediction_service.py` (L356–375) | `_get_load_level(value)` raises `PredictionServiceError` (`422`) whenever a linear model predicts a negative `Response_Time` (e.g., OLS on `MasterDataset.CSV` has intercept `-4.74 ms`, so valid plausible inputs `(0, 0, 0, 0)` return `422` instead of `"low"`). | M5 [Haneen] | **Open** (reproduced in `tests/test_prediction.py`). |
| **QA-04** | Medium | `tests/test_backend_configuration.py` (L212) & `data/raw/.gitignore` | On a fresh clone (second machine), `data/raw/dataset_sdn.csv/dataset_sdn.csv` is gitignored and absent. `POST /api/simulation/generate` returns `503 simulation_unavailable`, causing `test_simulation_routes_return_defaults_and_generate_dataset` to fail unless a local SDN CSV is placed in `data/raw/`. | M1 [Rayan] | **Open** (M9's tests use a self-contained SDN fixture so they pass on any machine; documented in `REPRODUCIBILITY.md`). |
| **QA-05** | Medium | `simulation/SIMULATION_MODEL.md` vs `docs/research/VARIABLE_DICTIONARY.md` & `backend/config.py` | `Bandwidth` in `MasterDataset.CSV` is measured in **Mbps** (capped at 100 Mbps), whereas `VARIABLE_DICTIONARY.md`, `README.md`, and UI labels still treat `Bandwidth` as a **percentage (0–100%)**. | M1 / M2 | **Open** (already flagged in `DATA_DICTIONARY.md`). |
| **QA-06** | Low | `backend/services/analysis_service.py` (L290, L323–328) | `descriptive` does not reject non-numeric `columns` (e.g. `Traffic_Level`) before calling R (returns `502` instead of `422`); `validation` does not verify that `truth` is a non-empty JSON object of finite numbers before invoking R. | M5 [Haneen] | **Open**. |

---

## 5. Second-Machine Verification

Verified on a clean Windows environment (Python `3.14.5`, fresh `.venv` with `Flask 3.1.3`, `pandas 3.1.2`, `pytest 9.2.0`, plus **R `4.6.2`** and **`jsonlite 2.0.0`**):

- **Fresh setup works** via `docs/GETTING_STARTED.md` (`python -m venv .venv` + `pip install Flask pandas pytest`).
- **Full M9 test suite** (`tests/test_reproducibility.py`, `tests/test_analysis.py`, `tests/test_prediction.py`): **23 passed, 0 skipped, 49 subtests passed** in ~9s, including all 4 live-R integration and ground-truth recovery tests.
- **Standalone R validation** (`validate_simulator_recovery(d, tolerance = 0.10)` on `data/processed/MasterDataset.CSV`): **PASSED** (`CPU_Usage` `R² = 0.9683`, `RMSE = 3.02%`; `Response_Time` `R² = 0.9531`, `RMSE = 25.39 ms`).
- **Prerequisites for full live runtime on a new machine:**
  1. Install **R** (`Rscript` on `PATH`, auto-detected under `C:\Program Files\R\R-*\bin\Rscript.exe`, or set via `SECSTAT_RSCRIPT`) and run `install.packages("jsonlite", repos = "https://cloud.r-project.org")`.
  2. Supply `data/raw/dataset_sdn.csv/dataset_sdn.csv` locally if running `simulation/generate_dataset.py` or `POST /api/simulation/generate` with the default `simulation/scenarios.json`. Otherwise, upload `data/processed/MasterDataset.CSV` or `data/test_split/D01.CSV`–`D04.CSV` directly via **Datasets → Import CSV**.
