# API route handlers for configuring and triggering seeded synthetic traffic dataset simulations.
"""Simulation routes, mounted at /api/simulation.

    GET  /scenarios   options, defaults and limits for the Simulation Lab
    POST /generate    seeded dataset, stored as an immutable raw dataset

Service interface expected from backend/services/simulation_service.py (M4):

    get_scenarios() -> list[dict]                  # {"key", "label", "description"}
    generate(n_rows, scenario_mix, seed, name)     # -> {"dataset": {...}, "preview": {...}}

Until a service function exists, non-production environments answer with the
fixtures from docs/API_CONTRACT.md and add the header "X-SECSTAT-Mock: 1".
In production a missing service gives 501 not_implemented.
"""

import importlib
import math
import re
from datetime import datetime, timezone

from flask import Blueprint, current_app, make_response, request

from backend.app import ApiError, ok

bp = Blueprint("simulation", __name__)

MAX_SEED = 2**32 - 1
_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9 _.-]{0,99}$")
_BODY_FIELDS = {"n_rows", "scenario_mix", "seed", "name"}


# --------------------------------------------------------------------------
# Plumbing: call the service, fall back to fixtures outside production
# --------------------------------------------------------------------------

def _service(func_name):
    try:
        module = importlib.import_module("backend.services.simulation_service")
    except ImportError:
        return None
    return getattr(module, func_name, None)


def _run(func_name, mock, **kwargs):
    """Return (result, is_mock)."""
    func = _service(func_name)
    if func is not None:
        return func(**kwargs), False
    if current_app.config["ENV"] == "production":
        raise ApiError("not_implemented", f"simulation_service.{func_name} is not implemented.", 501)
    return mock(), True


def _send(data, mocked, status=200, meta=None):
    response = make_response(*ok(data, status, meta))
    if mocked:
        response.headers["X-SECSTAT-Mock"] = "1"
    return response


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _invalid(fields):
    return ApiError("validation_error", "Request has invalid fields.", 422, {"fields": fields})


def _json_body():
    body = request.get_json()  # 400 on malformed JSON, 415 on wrong content type
    if not isinstance(body, dict):
        raise ApiError("bad_request", "Request body must be a JSON object.", 400)
    return body


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

def _check_mix(mix, scenarios):
    """Return (clean_mix, error_message). Missing scenarios count as 0."""
    if not isinstance(mix, dict):
        return None, "must be an object"
    unknown = sorted(set(mix) - set(scenarios))