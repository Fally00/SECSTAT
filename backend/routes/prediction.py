"""Prediction endpoints used by the Impact Predictor page."""

from flask import Blueprint, request

from backend.app import ApiError, ok
from backend.services import prediction_service
from backend.services.prediction_service import PredictionServiceError
from backend.utils.validators import ValidationError

bp = Blueprint("prediction", __name__)


def _invalid(message: str, field: str = "request") -> ApiError:
    return ApiError(
        "validation_error",
        "Request has invalid fields.",
        422,
        {"fields": {field: message}},
    )


def _json_object() -> dict:
    if not request.is_json:
        raise ApiError("bad_request", "Request body must be JSON.", 400)
    body = request.get_json(silent=False)
    if not isinstance(body, dict):
        raise _invalid("Request body must be a JSON object.")
    return body


def _handle_service_error(error: Exception):
    message = str(error)
    if "not found" in message.lower():
        raise ApiError("not_found", message, 404) from None
    raise _invalid(message) from None


@bp.get("/load-levels")
def load_levels():
    return ok(prediction_service.get_load_levels())


@bp.post("")
def create_prediction():
    body = _json_object()
    unknown = set(body) - {"model_id", "inputs", "interval_level"}
    if unknown:
        raise _invalid(f"Unsupported request fields: {', '.join(sorted(unknown))}.")
    try:
        result = prediction_service.predict(
            body.get("model_id"),
            body.get("inputs"),
            body.get("interval_level", prediction_service.DEFAULT_INTERVAL_LEVEL),
        )
    except ValidationError as exc:
        raise _invalid(str(exc)) from None
    except PredictionServiceError as exc:
        _handle_service_error(exc)
    return ok(result)


@bp.post("/curve")
def create_prediction_curve():
    body = _json_object()
    unknown = set(body) - {
        "model_id", "predictor", "points", "fixed", "interval_level", "observed_limit"
    }
    if unknown:
        raise _invalid(f"Unsupported request fields: {', '.join(sorted(unknown))}.")
    try:
        result = prediction_service.predict_curve(
            model_id=body.get("model_id"),
            predictor=body.get("predictor", "Packet_Rate"),
            points=body.get("points", prediction_service.DEFAULT_CURVE_POINTS),
            fixed=body.get("fixed"),
            interval_level=body.get("interval_level", prediction_service.DEFAULT_INTERVAL_LEVEL),
            observed_limit=body.get("observed_limit", prediction_service.DEFAULT_OBSERVED_LIMIT),
        )
    except ValidationError as exc:
        raise _invalid(str(exc)) from None
    except PredictionServiceError as exc:
        _handle_service_error(exc)
    return ok(result)
