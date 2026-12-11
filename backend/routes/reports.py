"""Report creation, listing, export, and deletion endpoints."""

from io import BytesIO

from flask import Blueprint, request, send_file

from backend import database
from backend.app import ApiError, ok
from backend.services import report_service

bp = Blueprint("reports", __name__)
_BODY_FIELDS = {"title", "run_ids", "format", "dataset_id", "model_ids", "figures", "notes"}


def _query_int(name: str, default: int, minimum: int = 0) -> int:
    raw = request.args.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ApiError("validation_error", f"{name} must be an integer.", 422) from None
    if str(value) != raw.strip() or value < minimum:
        raise ApiError("validation_error", f"{name} must be at least {minimum}.", 422)
    return value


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


def _public_report(record: dict) -> dict:
    return {
        "id": record["id"],
        "title": record["title"],
        "format": record["report_format"],
        "run_ids": record.get("run_ids") or [],
        "model_ids": record.get("model_ids") or [],
        "status": "ready",
        "size_bytes": record["size_bytes"],
        "created_at": record["created_at"],
        "download_url": f"/api/reports/{record['id']}/download",
    }


@bp.get("")
def list_reports():
    limit = _query_int("limit", 50)
    offset = _query_int("offset", 0)
    dataset_id = request.args.get("dataset_id")
    items, total = report_service.list_reports(
        limit=limit,
        offset=offset,
        dataset_id=dataset_id,
    )
    reports = [_public_report(item) for item in items]
    return ok(reports, meta={"count": len(reports), "total": total, "limit": limit, "offset": offset})


@bp.post("")
def create_report():
    body = _json_object()
    run_ids = body.get("run_ids")
    if not isinstance(run_ids, list) or not run_ids:
        raise ApiError("validation_error", "At least one run_id is required.", 422, {
            "fields": {"run_ids": "must contain at least one run id"}
        })

    dataset_id = body.get("dataset_id")
    if dataset_id is None:
        try:
            first_run_id = int(run_ids[0])
        except (TypeError, ValueError):
            raise ApiError("validation_error", "run_ids must contain integer ids.", 422) from None
        run = database.get_analysis_run(first_run_id)
        if run is None:
            raise ApiError("validation_error", f"Run {first_run_id} does not exist.", 422)
        dataset_id = run["dataset_id"]

    record = report_service.create_report(
        title=body.get("title"),
        dataset_id=dataset_id,
        report_format=body.get("format", "html"),
        run_ids=run_ids,
        model_ids=body.get("model_ids"),
        figures=body.get("figures"),
        notes=body.get("notes"),
    )
    return ok(_public_report(record), status=201)


@bp.get("/<int:report_id>/download")
def download_report(report_id: int):
    report_format = request.args.get("format")
    content, mimetype, filename = report_service.export_report(report_id, report_format)
    return send_file(
        BytesIO(content),
        mimetype=mimetype,
        as_attachment=True,
        download_name=filename,
        max_age=0,
    )


@bp.get("/<int:report_id>")
def get_report(report_id: int):
    record = report_service.get_report(report_id)
    return ok(_public_report(record))


@bp.delete("/<int:report_id>")
def delete_report(report_id: int):
    report_service.delete_report(report_id)
    return ok(None, status=204)
