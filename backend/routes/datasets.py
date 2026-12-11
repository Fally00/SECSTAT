"""Dataset upload and read endpoints."""

from flask import Blueprint, request

from backend.app import ApiError, ok
from backend.services import dataset_service

bp = Blueprint("datasets", __name__)
_SOURCES = {"uploaded": "upload", "simulated": "simulation"}
_MAX_PAGE_SIZE = 200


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


@bp.get("")
def list_datasets():
    kind = request.args.get("kind")
    if kind not in (None, "raw", "processed"):
        raise ApiError("validation_error", "kind must be 'raw' or 'processed'.", 422)
    source = request.args.get("source")
    if source is not None and source not in _SOURCES:
        raise ApiError("validation_error", "source must be 'uploaded' or 'simulated'.", 422)
    limit = _query_int("limit", 50)
    offset = _query_int("offset", 0)
    if limit > _MAX_PAGE_SIZE:
        raise ApiError("validation_error", f"limit cannot exceed {_MAX_PAGE_SIZE}.", 422)

    if kind == "processed":
        items, total = [], 0
    else:
        records, total = dataset_service.list_datasets(
            limit=limit,
            offset=offset,
            source=_SOURCES.get(source) if source else None,
        )
        items = [dataset_service.to_api_dataset(item) for item in records]
    return ok(items, meta={"count": len(items), "total": total, "limit": limit, "offset": offset})


@bp.post("")
def upload_dataset():
    uploaded = request.files.get("file")
    name = request.form.get("name")
    record = dataset_service.upload_dataset(uploaded, name=name)
    return ok(dataset_service.to_api_dataset(record), status=201)


@bp.get("/<int:dataset_id>/preview")
def preview_dataset(dataset_id: int):
    limit = _query_int("limit", 20)
    offset = _query_int("offset", 0)
    if limit > _MAX_PAGE_SIZE:
        raise ApiError("validation_error", f"limit cannot exceed {_MAX_PAGE_SIZE}.", 422)
    preview = dataset_service.get_preview(dataset_id, limit=limit, offset=offset)
    return ok({key: preview[key] for key in ("columns", "rows", "total_rows")})


@bp.get("/<int:dataset_id>/summary")
def dataset_summary(dataset_id: int):
    record = dataset_service.get_dataset(dataset_id)
    stats = record.get("summary") or {}
    column_stats = stats.get("column_stats") or {}
    group_counts = stats.get("group_counts") or {}
    group_column = "Traffic_Level"
    columns = []
    for name in record.get("column_names") or []:
        item = {
            "name": name,
            "type": "categorical" if name == group_column else "numeric",
            "missing_count": 0,
            "missing_pct": 0.0,
        }
        if name == group_column:
            item["levels"] = list(group_counts)
        elif name in column_stats:
            item.update(column_stats[name])
        columns.append(item)
    return ok({"rows": record["n_rows"], "columns": columns})


@bp.get("/<int:dataset_id>")
def get_dataset(dataset_id: int):
    record = dataset_service.get_dataset(dataset_id)
    return ok(dataset_service.to_api_dataset(record))


@bp.delete("/<int:dataset_id>")
def delete_dataset(dataset_id: int):
    record = dataset_service.get_dataset(dataset_id)
    if record:
        # Current records represent immutable raw datasets; the processed CSV
        # is an internal analysis copy, not a separately deletable dataset.
        raise ApiError("conflict", "Raw datasets cannot be deleted.", 409)
    raise ApiError("not_found", f"Dataset {dataset_id} was not found.", 404)
