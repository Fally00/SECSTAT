"""
Calls M8 [Tamim]'s generator (`simulation/generate_dataset.py`), stores the
output as immutable raw data together with its seed and generator version,
and registers it as a dataset through `dataset_service`.

The generator itself only knows the checked-in `scenarios.json` and always
writes the 5,000-row master to fixed paths. To honour the Simulation Lab
controls (rows / seed / scenario mix) without overwriting that master, every
run gets a private temporary copy of the config in which only `seed`,
`target_rows, ``scenario_proportions, ``test_splits` (reduced to a
1-row fixture, which the app does not use) and `output_paths` (a temp
folder) are changed. The generator code and the model equations stay untouched.
"""

from __future__ import annotations
import hashlib
import importlib.util
import json
import logging
import math
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4
from flask import current_app
from backend import database as db
from backend.app import ApiError
from backend.services import dataset_service

log = logging.getLogger("secstat.simulation")

# API scenario keys (backend/config.py) -> labels used by the generator.
SCENARIO_LABELS = {"normal": "Normal", "elevated": "Elevated", "ddos_like": "DDoS-like"}
MAX_SEED = 2**32 - 1
_REPORT_KEYS = (
    "generator_version", "generated_at_utc", "seed", "master_rows",
    "master_scenario_counts", "available_scenario_pool_sizes",
    "requested_scenario_counts", "feature_ranges", "normalization_scales",
    "benign_load_threshold", "benign_load_threshold_quantile", "source_audit",
)
_generator_cache: dict[str, Any] = {}


# --------------------------------------------------------------------------
# Input validation
# --------------------------------------------------------------------------

def _validate_rows(rows: Any) -> int:
    cfg = current_app.config
    if rows is None:
        return int(cfg["SIM_DEFAULT_ROWS"])
    if isinstance(rows, float) and rows.is_integer():
        rows = int(rows)
    if isinstance(rows, bool) or not isinstance(rows, int):
        raise ApiError("validation_error", "rows must be an integer.", 422)
    low, high = int(cfg["SIM_MIN_ROWS"]), int(cfg["SIM_MAX_ROWS"])
    if not low <= rows <= high:
        raise ApiError(
            "validation_error", f"rows must be between {low} and {high}.", 422,
            {"min": low, "max": high},
        )
    return rows


def _validate_seed(seed: Any) -> int:
    if seed is None:
        return int(current_app.config["SIM_DEFAULT_SEED"])
    if isinstance(seed, float) and seed.is_integer():
        seed = int(seed)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MAX_SEED:
        raise ApiError(
            "validation_error", f"seed must be an integer between 0 and {MAX_SEED}.", 422
        )
    return seed


def _validate_mix(mix: Any) -> dict[str, float]:
    scenarios = tuple(current_app.config["SCENARIOS"])
    if mix is None:
        mix = dict(current_app.config["SIM_DEFAULT_MIX"])
    if not isinstance(mix, dict) or set(mix) != set(scenarios):
        raise ApiError(
            "validation_error",
            "scenario_mix must be an object with exactly these keys: " + ", ".join(scenarios) + ".",
            422,
            {"expected_keys": list(scenarios)},
        )
    cleaned: dict[str, float] = {}
    for key in scenarios:
        value = mix[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
                or not 0 <= value <= 1:
            raise ApiError(
                "validation_error", f"scenario_mix.{key} must be a number between 0 and 1.", 422
            )
        cleaned[key] = float(value)
    total = sum(cleaned.values())
    if abs(total - 1.0) > 1e-6:
        raise ApiError(
            "validation_error",
            f"scenario_mix must sum to 1 (got {total:g}). Use fractions, not percentages.",
            422,
        )
    return {key: value / total for key, value in cleaned.items()}  # exact sum of 1


# --------------------------------------------------------------------------
# Generator access
# --------------------------------------------------------------------------

def _read_scenarios() -> dict[str, Any]:
    path = Path(current_app.config["SCENARIOS_FILE"])
    try:
        with path.open("r", encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, ValueError) as error:
        log.error("cannot read %s: %s", path, error)
        raise ApiError(
            "simulation_unavailable", "The simulation configuration could not be read.", 503
        ) from None
    if not isinstance(data, dict):
        raise ApiError(
            "simulation_unavailable", "The simulation configuration is invalid.", 503
        )
    return data


def _load_generator():
    """Import simulation/generate_dataset.py by path (simulation/ is not a package)."""
    path = Path(current_app.config["BASE_DIR"]) / "simulation" / "generate_dataset.py"
    key = str(path)
    if key in _generator_cache:
        return _generator_cache[key]
    if not path.is_file():
        raise ApiError("simulation_unavailable", "The simulator script was not found.", 503)
    spec = importlib.util.spec_from_file_location("secstat_generate_dataset", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        log.exception("failed to import %s", path)
        raise ApiError("simulation_unavailable", "The simulator could not be loaded.", 503) from None
    if not callable(getattr(module, "generate", None)):
        raise ApiError("simulation_unavailable", "The simulator has no generate() function.", 503)
    _generator_cache[key] = module
    return module


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def get_defaults() -> dict[str, Any]:
    """Defaults and limits for the Simulation Lab controls."""
    cfg = current_app.config
    generator_version = None
    model = None
    try:
        scenarios = _read_scenarios()
        generator_version = scenarios.get("generator_version")
        model = scenarios.get("simulation_model")
    except ApiError:
        pass
    return {
        "rows": {
            "default": cfg["SIM_DEFAULT_ROWS"],
            "min": cfg["SIM_MIN_ROWS"],
            "max": cfg["SIM_MAX_ROWS"],
        },
        "seed": cfg["SIM_DEFAULT_SEED"],
        "scenarios": list(cfg["SCENARIOS"]),
        "scenario_mix": dict(cfg["SIM_DEFAULT_MIX"]),
        "generator_version": generator_version,
        "model": model,
    }


def run_simulation(
    rows: Any = None, seed: Any = None, mix: Any = None, name: str | None = None
) -> dict[str, Any]:
    """Generate a dataset and register it.

    Returns the simulation-run record with the registered `dataset` nested.
    `mix` uses the API keys (normal / elevated / ddos_like) as fractions.
    """
    cfg = current_app.config
    rows = _validate_rows(rows)
    seed = _validate_seed(seed)
    mix = _validate_mix(mix)
    if name is not None and not isinstance(name, str):
        raise ApiError("validation_error", "name must be a string.", 422)

    base = _read_scenarios()
    generator = _load_generator()

    with tempfile.TemporaryDirectory(prefix="secstat-sim-") as tmp:
        tmp_dir = Path(tmp)
        run_config = dict(base)
        run_config["seed"] = seed
        run_config["target_rows"] = rows
        run_config["scenario_proportions"] = {SCENARIO_LABELS[k]: v for k, v in mix.items()}
        run_config["test_splits"] = {
            "count": 1, "rows_per_split": 1, "seed_offset": 1,
            "sampling": "Unused by the application (kept only to satisfy the generator).",
        }
        run_config["output_paths"] = {
            "master": str(tmp_dir / "master.csv"),
            "master_provenance": str(tmp_dir / "master.provenance.csv"),
            "generation_report": str(tmp_dir / "report.json"),
            "test_directory": str(tmp_dir / "splits"),
            "test_provenance": str(tmp_dir / "splits.provenance.csv"),
        }
        config_path = tmp_dir / "scenarios.run.json"
        config_path.write_text(json.dumps(run_config), encoding="utf-8")

        try:
            report = generator.generate(config_path, seed)
        except FileNotFoundError as error:
            log.error("simulation source missing: %s", error)
            raise ApiError(
                "simulation_unavailable",
                "The source data needed by the simulator was not found on the server.",
                503,
            ) from None
        except ValueError as error:
            raise ApiError("simulation_failed", f"The simulator rejected the request: {error}", 422) from None
        except (OSError, KeyError, TypeError):
            log.exception("simulation failed")
            raise ApiError("simulation_failed", "The simulation failed.", 500) from None

        master = tmp_dir / "master.csv"
        if not master.is_file():
            raise ApiError("simulation_failed", "The simulator produced no output.", 500)

        raw_dir = dataset_service.raw_directory("simulation")
        raw_dir.mkdir(parents=True, exist_ok=True)
        raw_path = raw_dir / f"sim_{uuid4().hex}.csv"
        shutil.copyfile(master, raw_path)
        checksum = _sha256(raw_path)

    stored_report = {key: report[key] for key in _REPORT_KEYS if key in report}
    stored_report["model"] = {
        "simulation_model": base.get("simulation_model"),
        "valid_ranges": base.get("valid_ranges"),
        "load_index": base.get("load_index"),
    }

    dataset: dict[str, Any] | None = None
    try:
        dataset = dataset_service.register_dataset_file(
            raw_path,
            name=name or f"Simulation - {rows} rows, seed {seed}",
            source="simulation",
        )
        run = db.create_simulation_run(
            dataset_id=dataset["id"],
            seed=seed,
            generator_version=str(report.get("generator_version", base.get("generator_version", "unknown"))),
            n_rows=int(report.get("master_rows", rows)),
            scenario_mix=mix,
            scenario_counts=report.get("master_scenario_counts"),
            report=stored_report,
            raw_sha256=checksum,
        )
    except Exception:
        if dataset is not None:
            try:
                dataset_service.delete_dataset(dataset["id"])  # also removes the raw file
            except Exception:
                log.exception("cleanup after failed simulation registration failed")
        else:
            dataset_service._remove(raw_path)
        raise
    return {**run, "dataset": dataset}


def get_simulation_run(run_id: Any) -> dict[str, Any]:
    run_id = dataset_service._as_id(run_id, "run_id")
    run = db.get_simulation_run(run_id)
    if run is None:
        raise ApiError("not_found", f"Simulation run {run_id} not found.", 404)
    return {**run, "dataset": dataset_service.get_dataset(run["dataset_id"])}


def list_simulation_runs(limit: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
    limit, offset = dataset_service._page(limit, offset)
    return db.list_simulation_runs(limit=limit, offset=offset)
