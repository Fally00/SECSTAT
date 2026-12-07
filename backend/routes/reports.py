# API route handlers for generating, listing, and downloading statistical research reports.
"""Report routes, mounted at /api/reports.

    GET    /                   list reports (limit, offset)
    POST   /                   generate a report from stored runs
    GET    /<id>               one report
    GET    /<id>/download      the report file, as an attachment
    DELETE /<id>               delete a report

Service interface expected from backend/services/report_service.py (M4).
"Not found" is signalled by returning None / False; unknown run ids are raised
by the service as ApiError 422.

    list_reports(limit, offset)             -> (items, total)
    create_report(title, run_ids, report_format) -> report dict
    get_report(report_id)                   -> report dict | None
    get_report_file(report_id)              -> (path, report_format, title) | None
    delete_report(report_id)                -> True | False

Download safety: the file is looked up by report id only. The service returns
a path, and this route refuses to serve it unless it resolves inside
config.REPORTS_GENERATED_DIR. The download filename is built from the title,
never taken from the request. HTML reports include user-supplied titles, so
report_service must escape them when rendering.

Until a service function exists, non-production environments answer with
fixtures from docs/API_CONTRACT.md and add the header "X-SECSTAT-Mock: 1".
In production a missing service gives 501 not_implemented.
"""

import importlib
import logging
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, Response, current_app, make_response, request, send_file
from werkzeug.utils import secure_filename

from backend.app import ApiError, ok

bp = Blueprint("reports", __name__)
log = logging.getLogger("secstat")

_BODY_FIELDS = {"title", "run_ids", "format"}
_MIME = {"html": "text/html", "markdown": "text/markdown"}
_EXT = {"html": ".html", "markdown": ".md"}


# --------------------------------------------------------------------------
# Plumbing
# --------------------------------------------------------------------------

def _service(func_name):
    try:
        module = importlib.import_module("backend.services.report_service")
    except ImportError:
        return None
    return getattr(module, func_name, None)


def _run(func_name, mock, **kwargs):
    """Return (result, is_mock)."""
    func = _service(func_name)
    if func is not None:
        return func(**kwargs), False
    if current_app.config["ENV"] == "production":
        raise ApiError("not_implemented", f"report_service.{func_name} is not implemented.", 501)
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


def _invalid(fields):
    return ApiError("validation_error", "Request has invalid fields.", 422, {"fields": fields})


def _not_found():
    return ApiError("not_found", "Report not found.", 404)