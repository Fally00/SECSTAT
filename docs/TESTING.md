# SECSTAT Testing, Validation & QA Report

**Owner / Contributor:** M9 [Omar Tarek] (Quality Assurance, Validation & Reproducibility), maintained with M1 [Rayan].

This document specifies SECSTAT's automated test suite, R statistical validation methodology, ground-truth recovery results against `data/processed/MasterDataset.CSV`, statistical modeling feedback for the research and simulation teams, and the QA bug log.

---

## 1. How to Run the Test & Validation Suites

All commands are run from the repository root (`SECSTAT/`). Every Python test isolates its database, uploaded/simulated CSVs, `.rds` models, and generated reports inside a temporary directory, so running the suite never modifies `instance/secstat.db` or checked-in datasets.

### Full Automated Python + R Integration Suite (`pytest`)

```powershell
python -m pytest -v
```

Or with Python's built-in `unittest` runner (zero extra plugins required):

```powershell
python -m unittest discover -s tests -v
```

> **Note on R availability:** Tests that invoke `Rscript` check `backend.r_engine.r_runner.check_r()` at collection time. When `Rscript` and `jsonlite` are available, all 30 tests execute end-to-end; on environments without R/`jsonlite`, pure-Python API, configuration, and simulator tests still run while R-backed tests skip cleanly with an explicit reason.

### Standalone R Validation Suite

```powershell
Rscript r_engine/validation_tests.R
```

On Windows, if `Rscript.exe` is not on `PATH`, either pass the full path (e.g. `& "C:\Program Files\R\R-4.6.2\bin\Rscript.exe" r_engine/validation_tests.R`) or set `$env:SECSTAT_RSCRIPT` before running `pytest`.

---

## 2. Test Suite Inventory

| File | Scope | Key Verifications |
|---|---|---|
| [tests/test_reproducibility.py](../tests/test_reproducibility.py) | Simulator determinism, API reproducibility, E2E flow | Same-seed byte-identical CSVs & provenance; different-seed divergence; `valid_ranges` & label checks; invalid simulator config rejection; checked-in `MasterDataset.CSV` & disjoint `D01.CSV`–`D04.CSV` audit; HTTP Simulation API SHA-256 matching & `409` immutability; deterministic R analyses & seeded CV-RMSE; full `simulate → analyze → predict → report` pipeline |
| [tests/test_analysis.py](../tests/test_analysis.py) | Statistical engine & HTTP API validation | HTTP `400`/`404`/`409`/`415`/`422` validation across datasets, analyses, and reports; all 11 R analysis endpoints; exact agreement with analytical reference values (`descriptive`, `correlation`, `anova`, `posthoc`); linear & centered polynomial ground-truth recovery; `diagnostics` (Shapiro-Wilk, Breusch-Pagan, VIF); `model-comparison` (AIC/BIC/nested F/CV-RMSE); `validation` endpoint pass & fail cases; CLI execution of `r_engine/validation_tests.R` |
| [tests/test_prediction.py](../tests/test_prediction.py) | Impact Predictor & prediction service | `GET /api/prediction/load-levels` & exact boundary classification (`low`, `moderate`, `high`, `critical`); known-input/known-output analytical verification across all 4 bands; monotonic interval widening (`0.80 < 0.95 < 0.99`); raw uncentered prediction on centered polynomial models; extrapolation warnings without input clamping; strict rejection of missing/extra/out-of-range inputs & non-predictable ANOVA models; `POST /api/prediction/curve` defaults, custom `fixed`, and bounds |
| [tests/test_backend_configuration.py](../tests/test_backend_configuration.py) | App configuration & security | Shared config paths, managed directory creation, R script function presence check, path-traversal rejection, route contract smoke tests |
| [tests/test_generate_dataset.py](../tests/test_generate_dataset.py) | Generator unit helpers | Largest-remainder rounding, type-7 quantile helper, small-fixture generation & disjoint split lineage |
| [r_engine/validation_tests.R](../r_engine/validation_tests.R) | R validation engine | `validate_model()` (contract + `r_runner.py` `data` alias), `validate_reference_calculations()`, `validate_simulator_ground_truth()`, and standalone `run_validation_suite()` |

---

## 3. Statistical Validation Methodology & Tolerances

`r_engine/validation_tests.R` implements three validation layers:

1. **Model Coefficient & Reference Validation (`validate_model`):**
   - Verifies that `reference_data` (or `data` when invoked by `backend/r_engine/r_runner.py`) contains every model variable, has at least one row, and yields 100% finite `predict()` outputs.
   - Compares each fitted coefficient $\hat{\beta}_j$ against its known generating value $\beta_j$:
     - When $\beta_j \neq 0$: relative error $|\hat{\beta}_j - \beta_j| \le \text{tolerance} \cdot |\beta_j|$.
     - When $\beta_j = 0$: absolute error $|\hat{\beta}_j| \le \text{tolerance}$.
   - Stated tolerances: **5% (`0.05`)** for low-noise controlled synthetic linear/polynomial validation; **10% (`0.10`)** for noisy 5,000-row simulator ground-truth recovery; **`1e-9`** for exact deterministic reference calculations.
2. **Reference Dataset Verification (`validate_reference_calculations`):**
   - Checks R summary means, standard deviations, Pearson correlations, and group means against exact analytical values.
3. **Simulator Ground-Truth Equation Recovery (`validate_simulator_ground_truth`):**
   - Reconstructs `Load_Index` ($L$) and cubic saturation $S(L) = \max(0, (L - 0.7)/0.3)^3$ using the normalization scales from `data/processed/GenerationReport.json`, fits OLS in the documented generating equations from `simulation/SIMULATION_MODEL.md`, and checks parameter and residual-SD recovery.

---

## 4. Empirical Validation Results (`MasterDataset.CSV`, Seed 42, $n = 5{,}000$)

Executed via `Rscript r_engine/validation_tests.R` on `data/processed/MasterDataset.CSV` (generator `1.0.0`, seed `42`):

### 4.1 Generating-Equation Recovery (All Checks Passed within 10% Tolerance)

| Equation / Parameter | Expected (True) | Estimated (R OLS) | Relative Error | Tolerance | Status |
|---|---:|---:|---:|---:|---|
| CPU `(Intercept)` | `12.000` | `11.988` | `0.10%` | `10%` | PASS |
| CPU `Load_Index` | `75.000` | `75.107` | `0.14%` | `10%` | PASS |
| CPU residual SD ($\sigma_{\text{CPU}}$) | `3.000` | `3.020` | `0.67%` | `10%` | PASS |
| Response Time `(Intercept)` | `25.000` | `24.991` | `0.04%` | `10%` | PASS |
| Response Time `Load_Index` | `100.000` | `104.167` | `4.17%` | `10%` | PASS |
| Response Time `CPU_Usage / 100` | `450.000` | `445.237` | `1.06%` | `10%` | PASS |
| Response Time `Saturation S(L)` | `3500.000` | `3523.760` | `0.68%` | `10%` | PASS |
| Response Time residual SD ($\sigma_{\text{RT}}$) | `25.000` | `25.399` | `1.60%` | `10%` | PASS |

- Ground-truth CPU equation fit: $R^2 = 0.9683$.
- Ground-truth Response Time equation fit: $R^2 = 0.9531$.
- Even in the raw 4-predictor multiple linear regression (`Response_Time ~ Packet_Rate + Bandwidth + Active_Connections + CPU_Usage`), the fitted partial slope on `CPU_Usage` is `4.453 ms/%`, recovering the true `4.500 ms/%` within `1.05%`.

### 4.2 Candidate Model Comparison on `MasterDataset.CSV` (5-Fold CV, Seed 42)

| Model | Adj. $R^2$ | AIC | BIC | Nested $F$-test $p$ | 5-Fold CV RMSE (ms) |
|---|---:|---:|---:|---:|---:|
| Simple (`Packet_Rate`) | `0.6194` | `57003.28` | `57022.83` | `NA` | `72.32` |
| Multiple (all 4 predictors) | `0.8667` | `51762.58` | `51801.68` | `< 1e-300` | `42.85` |
| Polynomial deg 2 (`Packet_Rate²` + covariates) | `0.8666` | `51764.01` | `51809.63` | `0.4486` | `42.85` |
| Polynomial deg 3 (`Packet_Rate³` + covariates) | `0.8668` | `51759.84` | `51811.97` | `0.0131` | `42.83` |

---

## 5. Statistical Modeling Feedback for M1 [Rayan], M2 [Remas], and M3 [Basouny]

QA validation of `MasterDataset.CSV` surfaced four important statistical properties of the current simulated dataset that should be discussed in the research report or addressed if the simulator is revised:

1. **Severe Multicollinearity (Extreme VIFs):**
   Because `CPU_Usage` is simulated directly from the composite `Load_Index` (`12 + 75·L + ε_CPU`, $\sigma = 3$), the raw 4-predictor multiple regression exhibits severe Variance Inflation Factors:
   - `VIF(CPU_Usage) = 30.88` (severe; threshold > 10)
   - `VIF(Bandwidth) = 14.84` (severe; threshold > 10)
   - `VIF(Packet_Rate) = 9.80` (borderline severe)
   - `VIF(Active_Connections) = 4.26` (moderate)
   *Recommendation:* Report these VIF diagnostics explicitly in the methodology/results discussion (noting that `CPU_Usage` mediates the network load by construction) and avoid over-interpreting individual raw collinear slopes.

2. **Weak Univariate Nonlinearity in `Packet_Rate²` (Impact on H3):**
   In `MasterDataset.CSV`, `Load_Index` spans `[0.0714, 0.8415]` and only **6.54%** of rows exceed the saturation threshold $\tau = 0.7$ (maximum `Response_Time = 870.35 ms`; **0%** of rows reach the `critical >= 1000 ms` band). Consequently, adding `Packet_Rate²` alone to the 4-predictor linear model is **not statistically significant** ($p = 0.4486$), increases AIC/BIC, and slightly worsens 5-fold CV RMSE (`42.8476 → 42.8485 ms`).
   *Recommendation:* Either (a) report honestly under H3 that univariate `Packet_Rate²` does not improve over the linear 4-predictor model on the SDN-backed master dataset because saturation depends on joint multi-metric load $L > 0.7$, or (b) adjust `scenarios.json` saturation threshold $\tau$ / focal nonlinearity in a versioned simulator bump (`1.1.0`) if stronger single-predictor curvature is desired.

3. **Non-Normal & Heteroscedastic Residuals in Raw Linear/Poly Models:**
   For the raw 4-predictor model, `Shapiro-Wilk W = 0.735` ($p = 5.27 \times 10^{-67}$) and `Breusch-Pagan = 542.68` ($p = 3.93 \times 10^{-116}$), driven by the unmodeled upper-tail saturation surge $3500 \cdot S(L)$.

4. **Inverted ANOVA Group Means (`Elevated > DDoS-like`):**
   One-way ANOVA on `Response_Time ~ Traffic_Level` is highly significant ($F(2, 4997) = 4528.69, p \approx 0$), but group means are:
   - `Normal`: `173.29 ms` (SD `57.97`, $n = 3000$)
   - `DDoS-like`: `255.22 ms` (SD `62.95`, $n = 750$)
   - `Elevated`: `396.85 ms` (SD `95.43`, $n = 1250$)
   Tukey HSD shows `Elevated - DDoS-like = +141.63 ms` ($p_{\text{adj}} \approx 0$). This occurs because `generate_dataset.py` maps *all* SDN `label == 1` records to `DDoS-like` regardless of their `Load_Index` (many attack flows have low/moderate load), whereas `Elevated` isolates the upper tail (`Load_Index > 0.618`) of benign flows. M2 should document this explicitly when interpreting H4.

---

## 6. QA Bug Log & Verification Status

| ID | Severity | Location / Owner | Description & Reproduction | Status |
|---|---|---|---|---|
| **QA-01** | **Critical** | `r_engine/validation_tests.R` (M9) & `backend/r_engine/r_runner.py` (M5) | `r_runner.py` always passes the CSV dataset to R functions as `data = read.csv(...)`, while `validate_model` previously only accepted `reference_data`. Calling `POST /api/analysis/validation` failed with HTTP `502 r_engine_error: unused argument (data = ...)`. | **FIXED & VERIFIED** in `r_engine/validation_tests.R` (`validate_model` now accepts both `reference_data` and `data = NULL`, preserving the R contract and backend runner handoff; verified by `test_analysis.py` and `test_reproducibility.py`). |
| **QA-02** | **High** | `backend/services/analysis_service.py:341` (M5) | `_get_model()` enforces `model["dataset_id"] == dataset_id` for `validation` as well as other model analyses. This prevents `POST /api/analysis/validation` from validating a fitted model against a *separate* holdout/reference dataset (`dataset_id` ≠ training dataset), even though `docs/API_CONTRACT.md` defines `dataset_id` as the reference dataset for `validation`. | **OPEN** — reported to M5 [Haneen]. Suggested fix: skip the same-dataset check in `_get_model()` when `analysis_type == "validation"`. |
| **QA-03** | **Medium** | `backend/services/prediction_service.py:356` (M5) | `_get_load_level(value)` raises `PredictionServiceError` (HTTP `422`) whenever a linear model predicts a negative `Response_Time` (`< 0 ms`), because the lowest band starts at `0` (`("low", 0, 200)`). On `MasterDataset.CSV`, the 4-predictor OLS intercept is `-4.74 ms`, so predicting at all-zero inputs (`0, 0, 0, 0`) triggers an error instead of returning `"low"` (or a clamped/warning response). | **OPEN** — reported to M5 [Haneen] & M1 [Rayan]. Suggested fix: either make the `"low"` band lower-open (`min: None`) or clamp negative response predictions to `0` with an explicit warning. |
| **QA-04** | **Medium** | `simulation/scenarios.json` vs `backend/config.py`, `docs/research/VARIABLE_DICTIONARY.md`, `frontend/` (M1, M2, M6) | Unit mismatch for `Bandwidth`: the simulator produces **Mbps** (`0–100 Mbps`, master range `0.00–5.07 Mbps`), while `VARIABLE_DICTIONARY.md`, `config.py`, and UI labels treat `Bandwidth` as **percentage (`0–100%`)**. | **OPEN (Known)** — already noted in `SIMULATION_MODEL.md` & `DATA_DICTIONARY.md`; must be aligned across UI/docs before final presentation. |
| **QA-05** | **Low** | `backend/services/dataset_service.py:413` (M4) | Missing `file` on `POST /api/datasets` returns HTTP `400` with error code `"validation_error"`, whereas `docs/API_CONTRACT.md` maps HTTP `400` to `"bad_request"`. | **OPEN** — reported to M4 [Jomana]. |

---

## 7. Latest Verification Run Summary

- **Environment:** Windows 11, Python `3.14.4`, `Flask 3.1.3`, `pandas 3.1.0`, `pytest 9.2.0`, `R 4.6.2` (`jsonlite` installed).
- **Automated Test Suite:** `30 passed, 0 failed, 0 skipped` (including all R-backed analysis, prediction, reproducibility, and end-to-end tests).
- **Standalone R Validation (`Rscript r_engine/validation_tests.R`):** `OVERALL VALIDATION SUITE PASSED: TRUE` (4/4 sections: `synthetic_linear`, `synthetic_polynomial`, `reference_calculations`, `master_ground_truth`).
