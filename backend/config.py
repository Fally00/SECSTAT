# Backend configuration settings, including file paths, database settings, R execution timeouts, and server load-level thresholds.

import os
import shutil
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # repository root


# --------------------------------------------------------------------------
# Environment helpers
# --------------------------------------------------------------------------

def _default_rscript_path():
    found = shutil.which("Rscript")
    if found:
        return found
    r_root = Path(r"C:\Program Files\R")
    if r_root.is_dir():
        candidates = sorted(r_root.glob("R-*/bin/Rscript.exe"), reverse=True)
        if candidates:
            return str(candidates[0])
    return "Rscript"


def _env_str(name, default):
    value = os.environ.get(name)
    return default if value is None or value.strip() == "" else value.strip()


def _env_int(name, default, minimum=None):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise RuntimeError(f"{name} must be an integer, got {raw!r}") from None
    if minimum is not None and value < minimum:
        raise RuntimeError(f"{name} must be >= {minimum}, got {value}")
    return value


def _env_list(name):
    raw = os.environ.get(name, "")
    return tuple(item.strip() for item in raw.split(",") if item.strip())


# --------------------------------------------------------------------------
# Project variables (must match docs/research/VARIABLE_DICTIONARY.md)
# --------------------------------------------------------------------------

PREDICTORS = ("Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage")
RESPONSE = "Response_Time"
GROUP = "Traffic_Level"

REQUIRED_COLUMNS = PREDICTORS + (RESPONSE,)
OPTIONAL_COLUMNS = (GROUP,)

# (min, max) per variable, inclusive. None = no limit on that side.
# Percentages have hard physical limits. PLACEHOLDER: upper limits for
# Packet_Rate, Active_Connections and Response_Time are pending M2 [Remas].
PLAUSIBLE_RANGES = {
    "Packet_Rate": (0, None),
    "Bandwidth": (0, 100),
    "Active_Connections": (0, None),
    "CPU_Usage": (0, 100),
    "Response_Time": (0, None),
}


# --------------------------------------------------------------------------
# Simulation
# --------------------------------------------------------------------------

SCENARIOS = ("normal", "elevated", "ddos_like")

SIM_MIN_ROWS = 30
SIM_MAX_ROWS = 100_000
SIM_DEFAULT_ROWS = 1000
SIM_DEFAULT_SEED = 42
# PLACEHOLDER defaults for the Simulation Lab controls.
SIM_DEFAULT_MIX = {"normal": 0.60, "elevated": 0.25, "ddos_like": 0.15}


# --------------------------------------------------------------------------
# Analysis: the whitelist of what the API may run
# --------------------------------------------------------------------------
# The URL segment in POST /api/analysis/<type> is looked up here and nowhere
# else. Script names and function names never come from the request.
# fits_model: the run stores a fitted model and returns a model_id.

ANALYSIS_TYPES = {
    "descriptive":           {"script": "descriptive.R",           "function": "descriptive_statistics",   "fits_model": False},
    "correlation":           {"script": "correlation.R",           "function": "correlation_analysis",     "fits_model": False},
    "simple-regression":     {"script": "simple_regression.R",     "function": "fit_simple_regression",    "fits_model": True },
    "multiple-regression":   {"script": "multiple_regression.R",   "function": "fit_multiple_regression",  "fits_model": True },
    "polynomial-regression": {"script": "polynomial_regression.R", "function": "fit_polynomial_regression", "fits_model": True},
    "regression-plot":       {"script": "regression_plots.R",      "function": "regression_plot_data",     "fits_model": False},
    "anova":                 {"script": "anova_one_way.R",         "function": "one_way_anova",            "fits_model": True },
    "posthoc":               {"script": "posthoc.R",               "function": "tukey_posthoc",            "fits_model": False},
    "diagnostics":           {"script": "diagnostics.R",           "function": "regression_diagnostics",   "fits_model": False},
    "model-comparison":      {"script": "model_comparison.R",      "function": "compare_models",           "fits_model": False},
    "validation":            {"script": "validation_tests.R",      "function": "validate_model",           "fits_model": False},
}

PREDICTION_SCRIPT = {"script": "prediction.R", "function": "predict_response"}

# Model types the predictor accepts (an ANOVA model cannot predict a response).
PREDICTABLE_MODEL_TYPES = ("simple-regression", "multiple-regression", "polynomial-regression")


# --------------------------------------------------------------------------
# Server load-level bands (fixed bands, not statistics: computed in Python)
# --------------------------------------------------------------------------
# PLACEHOLDER metric and edges, pending M1 [Rayan] / M2 [Remas].
# Each band is (label, lower_inclusive, upper_exclusive); None = open-ended.

LOAD_LEVEL_METRIC = "Response_Time"
LOAD_LEVEL_UNIT = "ms"
LOAD_LEVEL_BANDS = (
    ("low", 0, 200),
    ("moderate", 200, 500),
    ("high", 500, 1000),
    ("critical", 1000, None),
)


def _check_load_bands(bands):
    """Fail at import time if the bands are edited into an invalid shape."""
    assert bands, "LOAD_LEVEL_BANDS must not be empty"
    for (label, low, high), nxt in zip(bands, bands[1:] + (None,)):
        if nxt is None:
            assert high is None, f"last band {label!r} must be open-ended"
        else:
            assert high is not None and high > low, f"band {label!r} has an invalid range"
            assert high == nxt[1], f"bands {label!r} and {nxt[0]!r} are not contiguous"


_check_load_bands(LOAD_LEVEL_BANDS)


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

REPORT_FORMATS = ("html", "markdown")  # PLACEHOLDER: pdf later, pending M4 [Jomana]


# --------------------------------------------------------------------------
# Environment-specific settings
# --------------------------------------------------------------------------

class BaseConfig:
    """Settings shared by every environment. Instantiated per app, so
    environment variables are read when the app is created."""

    ENV = "base"
    DEBUG = False
    TESTING = False

    def __init__(self):
        # Paths
        self.BASE_DIR = BASE_DIR
        self.FRONTEND_DIR = BASE_DIR / "frontend"
        self.R_SCRIPTS_DIR = BASE_DIR / "r_engine"
        self.SCENARIOS_FILE = BASE_DIR / "simulation" / "scenarios.json"
        self.INSTANCE_DIR = BASE_DIR / "instance"
        self._set_storage_paths(
            data_raw=BASE_DIR / "data" / "raw",
            data_processed=BASE_DIR / "data" / "processed",
            reports_generated=BASE_DIR / "reports" / "generated",
            reports_figures=BASE_DIR / "reports" / "figures",
            instance=self.INSTANCE_DIR,
        )
        self.DATABASE_PATH = Path(
            _env_str("SECSTAT_DATABASE_PATH", str(self.INSTANCE_DIR / "secstat.db"))
        )

        # Security
        self.SECRET_KEY = os.environ.get("SECSTAT_SECRET_KEY") or None
        self.CORS_ORIGINS = _env_list("SECSTAT_CORS_ORIGINS")

        # Server
        self.HOST = _env_str("SECSTAT_HOST", "127.0.0.1")  # loopback by default
        self.PORT = _env_int("SECSTAT_PORT", 5000, minimum=1)
        self.LOG_LEVEL = _env_str("SECSTAT_LOG_LEVEL", "INFO").upper()

        # Uploads
        self.MAX_UPLOAD_MB = _env_int("SECSTAT_MAX_UPLOAD_MB", 10, minimum=1)
        self.MAX_CONTENT_LENGTH = self.MAX_UPLOAD_MB * 1024 * 1024  # enforced by Flask (413)
        self.ALLOWED_UPLOAD_EXTENSIONS = ("csv",)

        # R execution
        self.RSCRIPT_PATH = _env_str("SECSTAT_RSCRIPT", _default_rscript_path())
        self.R_TIMEOUT_SECONDS = _env_int("SECSTAT_R_TIMEOUT", 60, minimum=1)

        # Static data (see module-level definitions above)
        self.PREDICTORS = PREDICTORS
        self.RESPONSE = RESPONSE
        self.GROUP = GROUP
        self.REQUIRED_COLUMNS = REQUIRED_COLUMNS
        self.OPTIONAL_COLUMNS = OPTIONAL_COLUMNS
        self.PLAUSIBLE_RANGES = PLAUSIBLE_RANGES
        self.SCENARIOS = SCENARIOS
        self.SIM_MIN_ROWS = SIM_MIN_ROWS
        self.SIM_MAX_ROWS = SIM_MAX_ROWS
        self.SIM_DEFAULT_ROWS = SIM_DEFAULT_ROWS
        self.SIM_DEFAULT_SEED = SIM_DEFAULT_SEED
        self.SIM_DEFAULT_MIX = SIM_DEFAULT_MIX
        self.ANALYSIS_TYPES = ANALYSIS_TYPES
        self.PREDICTION_SCRIPT = PREDICTION_SCRIPT
        self.PREDICTABLE_MODEL_TYPES = PREDICTABLE_MODEL_TYPES
        self.LOAD_LEVEL_METRIC = LOAD_LEVEL_METRIC
        self.LOAD_LEVEL_UNIT = LOAD_LEVEL_UNIT
        self.LOAD_LEVEL_BANDS = LOAD_LEVEL_BANDS
        self.REPORT_FORMATS = REPORT_FORMATS

    def _set_storage_paths(self, data_raw, data_processed, reports_generated, reports_figures, instance):
        self.DATA_RAW_DIR = data_raw
        self.DATA_PROCESSED_DIR = data_processed
        self.REPORTS_GENERATED_DIR = reports_generated
        self.REPORTS_FIGURES_DIR = reports_figures
        self.MODELS_DIR = instance / "models"  # fitted R models (.rds)
        self.R_TEMP_DIR = instance / "tmp"      # temp files exchanged with Rscript
        # create_app() creates these on start-up
        self.MANAGED_DIRECTORIES = (
            "INSTANCE_DIR", "DATA_RAW_DIR", "DATA_PROCESSED_DIR",
            "REPORTS_GENERATED_DIR", "REPORTS_FIGURES_DIR", "MODELS_DIR", "R_TEMP_DIR",
        )


class DevelopmentConfig(BaseConfig):
    ENV = "development"
    DEBUG = True

    def __init__(self):
        super().__init__()
        # Throw-away key so sessions work locally; never used in production.
        self.SECRET_KEY = self.SECRET_KEY or "dev-only-not-a-secret"


class TestingConfig(BaseConfig):
    """Everything lives in a fresh temp directory, so tests can never touch
    real raw data, the real database or real reports."""

    ENV = "testing"
    TESTING = True

    def __init__(self):
        super().__init__()
        root = Path(tempfile.mkdtemp(prefix="secstat-test-"))
        self.INSTANCE_DIR = root / "instance"
        self._set_storage_paths(
            data_raw=root / "data" / "raw",
            data_processed=root / "data" / "processed",
            reports_generated=root / "reports" / "generated",
            reports_figures=root / "reports" / "figures",
            instance=self.INSTANCE_DIR,
        )
        self.DATABASE_PATH = self.INSTANCE_DIR / "secstat.db"
        self.SECRET_KEY = "testing-key"
        self.R_TIMEOUT_SECONDS = 30
        self.CORS_ORIGINS = ()


class ProductionConfig(BaseConfig):
    ENV = "production"

    def __init__(self):
        super().__init__()
        if not self.SECRET_KEY:
            raise RuntimeError("SECSTAT_SECRET_KEY must be set in production")


_CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name=None):
    """Return a config instance for `name` (or SECSTAT_ENV, or development)."""
    name = (name or os.environ.get("SECSTAT_ENV") or "development").strip().lower()
    try:
        return _CONFIGS[name]()
    except KeyError:
        raise ValueError(f"Unknown config {name!r}; expected one of {sorted(_CONFIGS)}") from None