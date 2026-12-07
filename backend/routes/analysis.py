# API route handlers for running statistical analyses (descriptive stats, correlation, regression, ANOVA, diagnostics, model comparison).
"""Dataset routes, mounted at /api/datasets.

    GET    /                    list datasets (kind, source, limit, offset)
    POST   /                    upload a CSV (multipart field "file", optional "name")
    GET    /<id>                one dataset
    GET    /<id>/preview        table rows (limit, offset)
    GET    /<id>/summary        column types and missing values
    DELETE /<id>                delete a processed dataset

Service interface expected from backend/services/dataset_service.py (M4).
"Not found" is signalled by returning None / False; business-rule failures
(missing columns, deleting a raw dataset) are raised as ApiError by the service.

    list_datasets(kind, source, limit, offset) -> (items, total)
    save_upload(file, name)       -> dataset dict
    get_dataset(dataset_id)       -> dataset dict | None
    preview(dataset_id, limit, offset) -> {"columns", "rows", "total_rows"} | None
    summary(dataset_id)           -> {"rows", "columns": [...]} | None
    delete_dataset(dataset_id)    -> True | False

Upload safety: the route only checks type, extension and name. The service
must parse the CSV itself (required columns, numeric types) and store the file
under a generated name, never under `file.filename`.

Until a service function exists, non-production environments answer with the
fixtures from docs/API_CONTRACT.md and add the header "X-SECSTAT-Mock: 1".
In production a missing service gives 501 not_implemented.
"""

import importlib
import re
from datetime import datetime, timezone

from flask import Blueprint, current_app, make_response, request
from werkzeug.utils import secure_filename

from backend.app import ApiError, ok

bp = Blueprint("datasets", __name__)

_KINDS = ("raw", "processed")
_SOURCES = ("simulated", "uploaded")
_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9 _.-]{0,99}$")
_COLUMNS = ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage", "Response_Time", "Traffic_Level"]


# --------------------------------------------------------------------------
# Plumbing
# --------------------------------------------------------------------------

def _service(func_name):
    try:
        module = importlib.import_module("backend.services.dataset_service")
    except ImportError:
        return None
    return getattr(module, func_name, None)


def _run(func_name, mock, **kwargs):
    """Return (result, is_mock)."""
    func = _service(func_name)
    if func is not None:
        return func(**kwargs), False
    if current_app.config["ENV"] == "production":
        raise ApiError("not_implemented", f"dataset_service.{func_name} is not implemented.", 501)
    return mock(), True


def _send(data, mocked, status=200, meta=None):
    response = make_response(*ok(data, status, meta))
    if mocked:
        response.headers["X-SECSTAT-Mock"] = "1"
    return response


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _invalid(fields):
    return ApiError("validation_error", "Request has invalid fields.", 422, {"fields": fields})


def _not_found():
    return ApiError("not_found", "Dataset not found.", 404)