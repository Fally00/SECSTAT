# SECSTAT Reproducibility & Portability Guide

**Maintained by:** M1 [Rayan] with contributions from M9 [Omar Tarek].

---

## 1. Reports and Research Integrity Rules

Keep generated report output in `reports/generated/` and report figures in `reports/figures/`. For every generated output, record the dataset identifier, simulator version, and seed where applicable.

Report content must identify the data as simulated and preserve the approved research question, hypotheses, variables, and model definitions. Results describe the simulated system and should not be presented as measurements of real servers or DDoS incidents.

---

## 2. Reproducibility Controls Implemented in SECSTAT

| Layer | Mechanism | Verification |
|---|---|---|
| **Dataset Simulator (`simulation/generate_dataset.py`)** | Explicit integer `seed` (default `42` in `simulation/scenarios.json`), Python standard-library `random.Random(seed)` (no external RNG drift), versioned `generator_version` (`1.0.0`), and atomic file writes. | Running `generate_dataset.generate()` twice with the same seed and input CSV produces byte-identical `MasterDataset.CSV`, `MasterDataset.provenance.csv`, `D01.CSV`–`D04.CSV`, and `TestSplits.provenance.csv`. |
| **Provenance & Audit Trail** | `MasterDataset.provenance.csv` maps every master row back to its SDN source line, raw label, and computed `load_index`. `TestSplits.provenance.csv` maps `D01.CSV`–`D04.CSV` back to disjoint master rows. `GenerationReport.json` records cleaning counts, 99th-percentile normalization scales, benign cutoff, feature ranges, seed, generator version, and Python version. | Verified automatically in `tests/test_reproducibility.py`. |
| **Immutable Raw Storage (`backend/services/dataset_service.py`)** | Raw uploaded and simulated CSVs are saved under `data/raw/uploads/` and `data/raw/simulated/`, marked read-only (`0444`), and protected from deletion (`DELETE /api/datasets/{id}` returns `409 conflict`). | Simulation runs store a SHA-256 digest (`raw_sha256`) in SQLite; identical API simulation parameters yield identical SHA-256 digests. |
| **R Statistical Engine (`r_engine/`)** | Deterministic OLS/ANOVA/Tukey calculations in base R `stats`. K-fold cross-validation in `model_comparison.R` requires an explicit integer `seed` (`set.seed(as.integer(seed))`) so CV-RMSE is identical across reruns. | Verified in `tests/test_reproducibility.py::test_statistical_analyses_and_seeded_cv_are_deterministic`. |
| **Report Snapshots (`backend/services/report_service.py`)** | Every generated report stores a frozen JSON snapshot (`document`) in SQLite containing dataset metadata, simulation seed, generator version, `raw_sha256`, analysis parameters/results, and mandatory simulation caveats. | Re-exporting a stored report in HTML or Markdown reproduces the exact frozen results even if upstream records change. |

---

## 3. Step-by-Step Exact Reproduction Procedure

Run all commands from the repository root (`SECSTAT/`):

### 3.1 Regenerate the Checked-In Master Dataset and Test Splits

```powershell
python simulation/generate_dataset.py --config simulation/scenarios.json --seed 42
```

Expected deterministic artifacts:
- `data/processed/MasterDataset.CSV` — `5,000` rows (`3,000` Normal, `1,250` Elevated, `750` DDoS-like)
- `data/test_split/D01.CSV` through `D04.CSV` — 4 disjoint `25`-row stratified fixtures (`15` Normal, `6` Elevated, `4` DDoS-like each)
- `data/processed/GenerationReport.json` — identical numeric metadata (`seed: 42`, `generator_version: "1.0.0"`, `normalization_scales`, `feature_ranges`, `source_audit`); only `generated_at_utc` changes between runs.

### 3.2 Run the Standalone R Ground-Truth Validation

```powershell
Rscript r_engine/validation_tests.R
```

Confirms controlled linear and centered-polynomial recovery within 5% tolerance, exact reference-dataset statistics within `1e-9`, and `MasterDataset.CSV` simulator equation recovery within 10% tolerance.

### 3.3 Run the Automated Reproducibility, Analysis, and Prediction Tests

```powershell
python -m pytest -v
```

---

## 4. Clean-Machine Portability Checklist

Use this checklist when verifying SECSTAT on a second machine (Windows, macOS, or Linux):

1. **Prerequisites:**
   - Python `3.12+` (verified on Python `3.14.4`)
   - R `4.x` (verified on R `4.6.2`) with the `jsonlite` package installed:
     ```r
     install.packages("jsonlite", repos = "https://cloud.r-project.org")
     ```
2. **Isolated Python Environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install Flask pandas pytest
   ```
3. **Configure `Rscript` Path (if not on `PATH`):**
   - On Windows, `backend/config.py` automatically searches `C:\Program Files\R\R-*\bin\Rscript.exe` if `Rscript` is not on `PATH`.
   - For custom R installations, set `SECSTAT_RSCRIPT`:
     ```powershell
     $env:SECSTAT_RSCRIPT = "C:\Program Files\R\R-4.6.2\bin\Rscript.exe"
     ```
   - Verify R and `jsonlite` are visible to the current user (note: user-installed R libraries under `AppData\Local\R\win-library` must be readable by the process running Flask/pytest):
     ```powershell
     & $env:SECSTAT_RSCRIPT -e "cat(as.character(getRversion()), requireNamespace('jsonlite', quietly=TRUE), '\n')"
     ```
     Expected output: `<R version> TRUE`.
4. **Verify Source Data Presence:**
   - Confirm `data/raw/dataset_sdn.csv/dataset_sdn.csv` is present before invoking `POST /api/simulation/generate` or `simulation/generate_dataset.py` (otherwise the simulator returns HTTP `503 simulation_unavailable`).
5. **Run Verification Checks:**
   - `.\.venv\Scripts\python.exe -m pytest -v` → all tests pass with `0 failed`.
   - `Rscript r_engine/validation_tests.R` → prints `OVERALL VALIDATION SUITE PASSED: TRUE` and exits with code `0`.
   - Start the local server (`.\.venv\Scripts\python.exe -m backend.app`) and confirm `GET http://127.0.0.1:5000/api/health` returns `{"data": {"status": "ok", ...}}` with all 5 route blueprints (`simulation`, `datasets`, `analysis`, `prediction`, `reports`) registered.

---

## 5. Known Cross-Environment & Methodological Caveats

- **Python RNG stability:** `simulation/generate_dataset.py` uses Python's Mersenne Twister (`random.Random(seed)`). Reproducing exact row sampling across machines requires the same Python major/minor RNG behavior (tested on Python `3.14.4`) and identical `data/raw/dataset_sdn.csv/dataset_sdn.csv` bytes.
- **Timestamp-only variance:** `GenerationReport.json` (`generated_at_utc`) and generated HTML/Markdown reports (`generated_at`) intentionally record UTC execution timestamps and therefore differ in timestamp strings across runs while keeping all statistical and dataset values identical.
- **Simulated-data scope:** `CPU_Usage` and `Response_Time` are synthetic functions of the SDN-derived load index (`simulation/SIMULATION_MODEL.md`). Also note the open `Bandwidth` unit mismatch (Mbps in simulated CSVs vs `%` in `VARIABLE_DICTIONARY.md` and UI labels) tracked as **QA-04** in [TESTING.md](TESTING.md).
