"""Analysis endpoints, backed by the analysis service and database."""

from __future__ import annotations

from collections.abc import Mapping

from flask import Blueprint, current_app, request

from backend import database
from backend.app import ApiError, ok
from backend.services import analysis_service
from backend.services.analysis_service import AnalysisServiceError
from backend.utils.validators import ValidationError

bp = Blueprint("analysis", __name__)


def _invalid(message: str, field: str = "request") -> ApiError:
    return ApiError("validation_error", "Request has invalid fields.", 422, {"fields": {field: message}})


def _not_found(message: str) -> ApiError:
    return ApiError("not_found", message, 404)


def _integer(value, name: str, *, minimum: int = 1, optional: bool = False):
    if value is None and optional:
        return None
    if isinstance(value, bool):
        raise _invalid(f"{name} must be an integer.", name)
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise _invalid(f"{name} must be an integer.", name) from None
    if str(value).strip() != str(parsed) or parsed < minimum:
        raise _invalid(f"{name} must be an integer greater than or equal to {minimum}.", name)
    return parsed


def _json_object() -> dict:
    if not request.is_json:
        raise ApiError("bad_request", "Request body must be JSON.", 400)
    body = request.get_json(silent=False)
    if not isinstance(body, dict):
        raise _invalid("Request body must be a JSON object.")
    return body


def _resolve_dataset_id(analysis_type: str, parameters: Mapping, supplied_id):
    if supplied_id is not None:
        return _integer(supplied_id, "dataset_id")
    if analysis_type == "validation":
        raise _invalid("dataset_id is required for validation.", "dataset_id")

    model_ids = parameters.get("model_ids")
    if analysis_type == "model-comparison" and isinstance(model_ids, Mapping):
        ids = list(model_ids.values())
    elif analysis_type == "model-comparison" and isinstance(model_ids, (list, tuple)):
        ids = list(model_ids)
    elif analysis_type in {"regression-plot", "posthoc", "diagnostics"}:
        ids = [parameters.get("model_id")]
    else:
        raise _invalid("dataset_id is required.", "dataset_id")

    if not ids or any(value is None for value in ids):
        raise _invalid("Model IDs are required to determine the dataset.", "params.model_id")
    models = []
    for value in ids:
        model_id = _integer(value, "model_id")
        model = database.get_model_result(model_id)
        if model is None:
            raise _not_found(f"Model with ID {model_id} was not found.")
        models.append(model)
    dataset_ids = {model["dataset_id"] for model in models}
    if len(dataset_ids) != 1:
        raise _invalid("All selected models must belong to the same dataset.", "params.model_ids")
    return dataset_ids.pop()


def _run_payload(run: Mapping) -> dict:
    status = "completed" if run.get("status") == "succeeded" else run.get("status")
    payload = {
        "id": run.get("id"),
        "type": run.get("analysis_type"),
        "dataset_id": run.get("dataset_id"),
        "params": run.get("parameters") or {},
        "status": status,
        "duration_ms": run.get("duration_ms"),
        "created_at": run.get("created_at"),
    }
    if run.get("error"):
        payload["error"] = {"code": "analysis_failed", "message": run["error"]}
    return payload


def _model_payload(model: Mapping) -> dict:
    model_type = model.get("model_type")
    predictors = model.get("predictors") or []
    response = model.get("response")
    label = f"{response} ~ {' + '.join(predictors)}" if response and predictors else model_type
    predictable = model_type in current_app.config["PREDICTABLE_MODEL_TYPES"] and bool(model.get("model_filename"))
    return {
        "id": model["id"],
        "run_id": model.get("run_id"),
        "dataset_id": model["dataset_id"],
        "type": model_type,
        "label": label,
        "response": response,
        "predictors": predictors,
        "predictable": predictable,
        "created_at": model.get("created_at"),
    }


def _query_bool(name: str, default: bool = False) -> bool:
    value = request.args.get(name)
    if value is None:
        return default
    if value.lower() in {"true", "1", "yes"}:
        return True
    if value.lower() in {"false", "0", "no"}:
        return False
    raise _invalid(f"{name} must be true or false.", name)


@bp.post("/<analysis_type>")
def create_analysis(analysis_type: str):
    if analysis_type not in current_app.config["ANALYSIS_TYPES"]:
        raise _not_found(f"Unknown analysis type '{analysis_type}'.")
    body = _json_object()
    unknown = set(body) - {"dataset_id", "params"}
    if unknown:
        raise _invalid(f"Unsupported request fields: {', '.join(sorted(unknown))}.")
    parameters = body.get("params", {})
    if not isinstance(parameters, dict):
        raise _invalid("params must be a JSON object.", "params")
    if analysis_type == "model-comparison" and isinstance(parameters.get("model_ids"), (list, tuple)):
        parameters = dict(parameters)
        parameters["model_ids"] = {
            f"model_{index + 1}": model_id
            for index, model_id in enumerate(parameters["model_ids"])
        }

    dataset_id = _resolve_dataset_id(analysis_type, parameters, body.get("dataset_id"))
    try:
        result = analysis_service.run_analysis(dataset_id, analysis_type, parameters)
    except ValidationError as exc:
        raise _invalid(str(exc)) from None
    except AnalysisServiceError as exc:
        if "not found" in str(exc).lower():
            raise _not_found(str(exc)) from None
        raise ApiError("analysis_error", str(exc), 422) from None

    return ok({
        "run": _run_payload(result.get("run") or {}),
        "model_id": result.get("model_id"),
        "result": result.get("result", {}),
    })


@bp.get("/runs")
def list_runs():
    dataset_id = _integer(request.args.get("dataset_id"), "dataset_id", optional=True)
    analysis_type = request.args.get("type") or None
    limit = _integer(request.args.get("limit", "50"), "limit", minimum=0)
    offset = _integer(request.args.get("offset", "0"), "offset", minimum=0)
    runs, total = database.list_analysis_runs(
        dataset_id=dataset_id, analysis_type=analysis_type, limit=limit, offset=offset
    )
    return ok(
        [_run_payload(run) for run in runs],
        meta={"count": len(runs), "total": total, "limit": limit, "offset": offset},
    )


@bp.get("/runs/<int:run_id>")
def get_run(run_id: int):
    run = database.get_analysis_run(run_id)
    if run is None:
        raise _not_found(f"Analysis run {run_id} was not found.")
    models, _total = database.list_model_results(run_id=run_id, limit=None)
    return ok({
        "run": _run_payload(run),
        "model_id": models[0]["id"] if models else None,
        "result": run.get("result") or {},
    })


@bp.get("/models")
def list_models():
    dataset_id = _integer(request.args.get("dataset_id"), "dataset_id", optional=True)
    predictable = _query_bool("predictable")
    models, _total = database.list_model_results(dataset_id=dataset_id, limit=None)
    payload = [_model_payload(model) for model in models]
    if predictable:
        payload = [model for model in payload if model["predictable"]]
    return ok(payload)
