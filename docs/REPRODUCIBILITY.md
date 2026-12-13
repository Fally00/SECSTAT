# Reproducibility and reports

Keep generated report output in `reports/generated/` and report figures in `reports/figures/`. For every generated output, record the dataset identifier, simulator version, and seed where applicable.

Report content must identify the data as simulated and preserve the approved research question, hypotheses, variables, and model definitions. Results describe the simulated system and should not be presented as measurements of real servers or DDoS incidents.

---

## Environment Requirements

To reproduce the dataset pipeline, backend API, and R statistical engine on another machine:

1. **Python (3.11+ recommended; verified on Python 3.14.4 / 3.14.5):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install Flask pandas pytest
   ```
2. **R and `jsonlite` (required for R analysis, diagnostics, validation, and prediction):**
   - Install R so `Rscript` is available on `PATH` (or set `$env:SECSTAT_RSCRIPT = "C:\Program Files\R\R-x.y.z\bin\Rscript.exe"`).
   - Install `jsonlite`:
     ```r
     install.packages("jsonlite", repos = "https://cloud.r-project.org")
     ```

---

## Deterministic Seeds & Configuration

Every stochastic step in SECSTAT uses an explicit seed and recorded configuration:

| Component | Seed / Determinism Control | Recorded Metadata |
| --- | --- | --- |
| Dataset generator (`simulation/generate_dataset.py`) | `seed = 42` in `simulation/scenarios.json` (`test_splits.seed_offset = 1`) | `data/processed/GenerationReport.json` (`generator_version`, `seed`, `python_version`, `normalization_scales`, `source_audit`) |
| Simulation API (`POST /api/simulation/generate`) | Request `seed` (default `42`), `n_rows`, `scenario_mix` | SQLite `simulation_runs` table (`seed`, `generator_version`, `raw_sha256`, `report`) |
| Model comparison (`r_engine/model_comparison.R`) | Required `seed` parameter passed to `set.seed(as.integer(seed))` before k-fold assignment | SQLite `analysis_runs.parameters` |
| Prediction curve observed sample (`backend/services/prediction_service.py`) | Fixed `random_state = 42` in `DataFrame.sample()` sorted by `x` | Deterministic per dataset and `observed_limit` |

---

## Data Provenance & Second-Machine Notes

- **Raw data is immutable:** Raw uploads (`data/raw/uploads/`) and simulated outputs (`data/raw/simulated/`) are stored read-only and cannot be deleted via `DELETE /api/datasets/<id>` (`409 conflict`).
- **Gitignored raw source file:** `data/raw/dataset_sdn.csv/dataset_sdn.csv` is excluded from Git by `data/raw/.gitignore` due to file size.
  - To regenerate `MasterDataset.CSV` from scratch via `python simulation/generate_dataset.py --seed 42` or run `POST /api/simulation/generate` with the default config, place the SDN DDoS source CSV at `data/raw/dataset_sdn.csv/dataset_sdn.csv`.
  - Without the raw source file, you can still reproduce all statistical analyses, predictions, and reports using the checked-in reference datasets: `data/processed/MasterDataset.CSV` (5,000 rows, seed 42) and `data/test_split/D01.CSV`–`D04.CSV` (four disjoint 25-row stratified fixtures).
- **Same inputs yield identical datasets:** Running `simulation/generate_dataset.py` with the same source CSV, `scenarios.json`, seed, and Python runtime produces byte-identical `MasterDataset.CSV`, `MasterDataset.provenance.csv`, `D01.CSV`–`D04.CSV`, and `TestSplits.provenance.csv` (only `generated_at_utc` in `GenerationReport.json` changes).

---

## Reproducibility Verification Checklist

Before finalizing results or submitting a report:

1. Run the automated suite:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -v tests/test_reproducibility.py tests/test_analysis.py tests/test_prediction.py tests/test_generate_dataset.py
   ```
2. Confirm `data/processed/MasterDataset.CSV` matches `data/processed/GenerationReport.json` (`master_rows = 5000`, `seed = 42`, `generator_version = 1.0.0`).
3. Confirm every generated report in `reports/generated/` includes the dataset identifier, simulator version, seed (when simulated), analysis parameters, and simulated-data limitations.
4. Confirm `r_engine/validation_tests.R` passes ground-truth recovery within the stated tolerance (`0.10`) when R is installed.
