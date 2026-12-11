"""Simulation endpoints for configuring and generating traffic datasets."""

from flask import Blueprint, request

from backend.app import ApiError, ok
from backend.services import dataset_service, simulation_service

bp = Blueprint("simulation", __name__)

_SCENARIO_INFO = {
    "normal": ("Normal traffic", "Baseline load."),
    "elevated": ("Elevated traffic", "Heavy legitimate load."),
    "ddos_like": ("DDoS-like traffic", "Sustained abnormal surge."),
}
_BODY_FIELDS = {"n_rows", "scenario_mix", "seed", "name"}


def _json_object() -> dict:
    if not request.is_json:
        raise ApiError("bad_request", "Request body must be JSON.", 400)
    body = request.get_json(silent=False)
    if not isinstance(body, dict):
        raise ApiError("bad_request", "Request body must be a JSON object.", 400)
    unknown = set(body) - _BODY_FIELDS
    if unknown:
        raise ApiError("validation_error", "Request has invalid fields.", 422, {
            "fields": {field: "is not supported" for field in sorted(unknown)}
        })
    return body


@bp.get("/scenarios")
def get_scenarios():
    defaults = simulation_service.get_defaults()
    scenarios = [
        {
            "key": key,
            "label": _SCENARIO_INFO[key][0],
            "description": _SCENARIO_INFO[key][1],
        }
        for key in defaults["scenarios"]
        if key in _SCENARIO_INFO
    ]
    rows = defaults["rows"]
    return ok({
        "scenarios": scenarios,
        "defaults": {
            "n_rows": rows["default"],
            "seed": defaults["seed"],
            "scenario_mix": defaults["scenario_mix"],
        },
        "limits": {"min_rows": rows["min"], "max_rows": rows["max"]},
    })


@bp.post("/generate")
def generate_dataset():
    body = _json_object()
    run = simulation_service.run_simulation(
        rows=body.get("n_rows"),
        mix=body.get("scenario_mix"),
        seed=body.get("seed"),
        name=body.get("name"),
    )
    dataset = run["dataset"]
    preview = dataset_service.get_preview(dataset["id"], limit=4)
    return ok({
        "dataset": dataset_service.to_api_dataset(dataset),
        "preview": {key: preview[key] for key in ("columns", "rows", "total_rows")},
    }, status=201)
