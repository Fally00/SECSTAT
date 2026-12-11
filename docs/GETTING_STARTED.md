# SECSTAT: Getting Started

This guide covers the current local application: how to find the main project files, install its runtime dependencies, start Flask, and use the frontend workflow.

## Project map

| Path | What it contains |
| --- | --- |
| `backend/app.py` | Flask application factory, API registration, static frontend hosting, and local server entry point |
| `backend/routes/` | HTTP endpoints for datasets, simulation, analysis, prediction, and reports |
| `backend/services/` | Dataset, simulation, analysis, prediction, and report operations |
| `backend/database.py` | SQLite schema and database access |
| `backend/r_engine/r_runner.py` | Runs configured R functions and exchanges JSON and files with R |
| `r_engine/` | R functions used for statistical analyses, diagnostics, model comparison, and prediction |
| `simulation/` | Reproducible synthetic dataset generator and scenario description |
| `frontend/index.html` | Dashboard and frontend entry page |
| `frontend/pages/` | Dataset, simulation, regression, comparison, diagnostics, prediction, traffic, and report pages |
| `frontend/js/` | Frontend page behavior and API requests |
| `frontend/css/` | Shared theme and layout styles, plus predictor-specific styles |
| `data/` | Dataset documentation and runtime raw/processed dataset storage |
| `instance/` | Runtime SQLite database, fitted R models, and temporary R jobs |
| `reports/` | Generated reports and report figures |
| `docs/` | API, architecture, research, testing, and team documentation |

The frontend is served by Flask from the same origin as `/api`; there is no separate frontend development server or build step.

## Install and launch on Windows

Open PowerShell in the repository root, then create a virtual environment and install the Python packages used by the app and test suite:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install Flask pandas pytest
```

Start the development server from the repository root:

```powershell
.\.venv\Scripts\python.exe -m backend.app
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The dashboard is served at `/`; the API health check is [http://127.0.0.1:5000/api/health](http://127.0.0.1:5000/api/health). Stop the server with **Ctrl+C**.

On first launch, Flask creates its managed storage folders and initializes `instance/secstat.db`. The current database schema is versioned; an unsupported existing schema causes startup to stop rather than silently change it.

## R runtime for analysis and prediction

Flask can start without R, but analysis, model diagnostics/comparison, and prediction need `Rscript` available on `PATH`. The R wrapper also needs the `jsonlite` package:

```r
install.packages("jsonlite", repos = "https://cloud.r-project.org")
```

If `Rscript.exe` is not on `PATH`, set `SECSTAT_RSCRIPT` in the same PowerShell session before launching Flask:

```powershell
$env:SECSTAT_RSCRIPT = "C:\path\to\Rscript.exe"
.\.venv\Scripts\python.exe -m backend.app
```

The backend runs R jobs in `instance/tmp` and stores fitted model files in `instance/models`; the app creates these directories on startup.

## Use the frontend

1. Open **Datasets** from the left navigation. Choose **Import CSV** to upload a file, or open **Simulation lab** and generate a dataset.
2. Open **Regression lab**, select the dataset, choose the response and predictors, then fit a linear or polynomial model.
3. Open **Model comparison** to compare linear and polynomial fits. Both model types must have been fitted on the same dataset.
4. Open **Diagnostics** to inspect the selected model's residuals and fit statistics.
5. Use **Impact predictor** or **Traffic levels** after fitting a compatible regression model.
6. Open **Reports** after a successful analysis run to create and export an HTML or Markdown report. PDF/Print uses the browser's print dialog.

Uploaded CSV files must contain the required project variables: `Packet_Rate`, `Bandwidth`, `Active_Connections`, `CPU_Usage`, and `Response_Time`. `Traffic_Level` is optional.

## Configuration

The defaults are for local development: host `127.0.0.1`, port `5000`, database `instance/secstat.db`, a 10 MB upload limit, and `Rscript` as the R executable name. Override settings with environment variables when needed:

| Variable | Purpose |
| --- | --- |
| `SECSTAT_HOST` | Flask bind address |
| `SECSTAT_PORT` | Flask port |
| `SECSTAT_DATABASE_PATH` | SQLite database location |
| `SECSTAT_RSCRIPT` | Path or command name for `Rscript` |
| `SECSTAT_R_TIMEOUT` | Maximum seconds for an R job |
| `SECSTAT_MAX_UPLOAD_MB` | Maximum uploaded CSV size in MB |
| `SECSTAT_SECRET_KEY` | Required when using the production configuration |
| `SECSTAT_ENV` | Configuration name: `development`, `testing`, or `production` |

Do not use the development server or development configuration for public deployment.

## Run tests

From the repository root, with the project environment active:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

See [TESTING.md](TESTING.md), [API_CONTRACT.md](API_CONTRACT.md), and [ARCHITECTURE.md](ARCHITECTURE.md) for more detail.
