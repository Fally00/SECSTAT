"""SQLite persistence layer for SECSTAT 

Tables: datasets, simulation_runs, analysis_runs, model_results, reports.

* `init_app(app)` is called by `backend.app.create_app`; it registers the
  connection teardown and creates the schema (idempotent).
* Every function below needs an active Flask app context (always true inside a
  request; in tests use `with app.app_context():`).
* JSON columns are stored as TEXT and come back as Python objects. Non-finite
  floats (NaN/Inf from R) are stored as null.
* Getters return `dict` or `None; list functions return `(items, total)``.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from flask import current_app, g

try:
    from backend.utils.helpers import json_safe, utc_now_iso
except ImportError:  # helpers.py sits directly in backend/
    from backend.helpers import json_safe, utc_now_iso

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    name               TEXT    NOT NULL,
    source             TEXT    NOT NULL CHECK (source IN ('upload', 'simulation')),
    original_filename  TEXT,
    raw_filename       TEXT    NOT NULL,
    processed_filename TEXT    NOT NULL,
    n_rows             INTEGER NOT NULL DEFAULT 0,
    n_columns          INTEGER NOT NULL DEFAULT 0,
    column_names       TEXT    NOT NULL DEFAULT '[]',
    has_group          INTEGER NOT NULL DEFAULT 0,
    summary            TEXT,
    created_at         TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS simulation_runs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id        INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    seed              INTEGER NOT NULL,
    generator_version TEXT    NOT NULL,
    n_rows            INTEGER NOT NULL,
    scenario_mix      TEXT    NOT NULL,
    scenario_counts   TEXT,
    report            TEXT,
    raw_sha256        TEXT,
    created_at        TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_simulation_runs_dataset ON simulation_runs(dataset_id);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id    INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    analysis_type TEXT    NOT NULL,
    parameters    TEXT,
    status        TEXT    NOT NULL DEFAULT 'running'
                  CHECK (status IN ('running', 'succeeded', 'failed')),
    result        TEXT,
    error         TEXT,
    duration_ms   INTEGER,
    created_at    TEXT    NOT NULL,
    finished_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_dataset ON analysis_runs(dataset_id);

CREATE TABLE IF NOT EXISTS model_results (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id     INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    run_id         INTEGER REFERENCES analysis_runs(id) ON DELETE SET NULL,
    model_type     TEXT    NOT NULL,
    response       TEXT,
    predictors     TEXT,
    model_filename TEXT,
    metrics        TEXT,
    summary        TEXT,
    created_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_model_results_dataset ON model_results(dataset_id);

CREATE TABLE IF NOT EXISTS reports (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL,
    report_format TEXT    NOT NULL,
    dataset_id    INTEGER REFERENCES datasets(id) ON DELETE SET NULL,
    run_ids       TEXT,
    model_ids     TEXT,
    figures       TEXT,
    document      TEXT,
    filename      TEXT    NOT NULL,
    size_bytes    INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reports_dataset ON reports(dataset_id);
"""

# Whitelist of writable columns per table. Table and column names are only ever
# taken from here, never from callers, so the f-string SQL below is safe.
_TABLES: dict[str, dict[str, tuple[str, ...]]] = {
    "datasets": {
        "fields": (
            "name", "source", "original_filename", "raw_filename",
            "processed_filename", "n_rows", "n_columns", "column_names",
            "has_group", "summary",
        ),
        "json": ("column_names", "summary"),
        "bool": ("has_group",),
    },
    "simulation_runs": {
        "fields": (
            "dataset_id", "seed", "generator_version", "n_rows",
            "scenario_mix", "scenario_counts", "report", "raw_sha256",
        ),
        "json": ("scenario_mix", "scenario_counts", "report"),
        "bool": (),
    },
    "analysis_runs": {
        "fields": (
            "dataset_id", "analysis_type", "parameters", "status", "result",
            "error", "duration_ms", "finished_at",
        ),
        "json": ("parameters", "result"),
        "bool": (),
    },
    "model_results": {
        "fields": (
            "dataset_id", "run_id", "model_type", "response", "predictors",
            "model_filename", "metrics", "summary",
        ),
        "json": ("predictors", "metrics", "summary"),
        "bool": (),
    },
    "reports": {
        "fields": (
            "title", "report_format", "dataset_id", "run_ids", "model_ids",
            "figures", "document", "filename", "size_bytes",
        ),
        "json": ("run_ids", "model_ids", "figures", "document"),
        "bool": (),
    },
}

ANALYSIS_STATUSES = ("running", "succeeded", "failed")


# --------------------------------------------------------------------------
# Connection management
# --------------------------------------------------------------------------

def get_db() -> sqlite3.Connection:
    """Return this request's connection (opened on first use)."""
    if "db" not in g:
        path = Path(current_app.config["DATABASE_PATH"])
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(path), timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        g.db = connection
    return g.db


def close_db(exception: BaseException | None = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db() -> None:
    """Create the schema for a fresh database; reject unsupported versions."""
    connection = get_db()

    current_version = connection.execute("PRAGMA user_version").fetchone()[0]
    if current_version not in (0, SCHEMA_VERSION):
        raise RuntimeError(f"Unsupported database schema version: {current_version}")

    connection.executescript(SCHEMA)
    if current_version == 0:
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        connection.commit()


def init_app(app) -> None:
    """Hook called by `backend.app.create_app`."""
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()


# --------------------------------------------------------------------------
# Generic helpers
# --------------------------------------------------------------------------

def _encode(spec: dict, field: str, value: Any) -> Any:
    if field in spec["json"]:
        if value is None:
            return None
        return json.dumps(json_safe(value), allow_nan=False, default=str)
    if field in spec["bool"]:
        return None if value is None else int(bool(value))
    return value


def _decode(spec: dict, row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    record = dict(row)
    for field in spec["json"]:
        raw = record.get(field)
        if isinstance(raw, str):
            try:
                record[field] = json.loads(raw)
            except ValueError:
                record[field] = None
    for field in spec["bool"]:
        record[field] = bool(record.get(field))
    return record


def _check_page(limit: int | None, offset: int) -> None:
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 0):
        raise ValueError("limit must be a non-negative integer or None")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")


def _get(table: str, record_id: int) -> dict[str, Any] | None:
    spec = _TABLES[table]
    row = get_db().execute(f"SELECT * FROM {table} WHERE id = ?", (record_id,)).fetchone()
    return _decode(spec, row)


def _insert(table: str, values: dict[str, Any]) -> dict[str, Any]:
    spec = _TABLES[table]
    unknown = set(values) - set(spec["fields"])
    if unknown:
        raise ValueError(f"unknown columns for {table}: {sorted(unknown)}")
    data = {field: _encode(spec, field, value) for field, value in values.items()}
    data["created_at"] = utc_now_iso()
    columns = list(data)
    placeholders = ", ".join("?" for _ in columns)
    connection = get_db()
    cursor = connection.execute(
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
        [data[column] for column in columns],
    )
    connection.commit()
    return _get(table, cursor.lastrowid)  # type: ignore[return-value]


def _update(table: str, record_id: int, values: dict[str, Any]) -> dict[str, Any] | None:
    spec = _TABLES[table]
    unknown = set(values) - set(spec["fields"])
    if unknown:
        raise ValueError(f"unknown columns for {table}: {sorted(unknown)}")
    if not values:
        return _get(table, record_id)
    assignments = ", ".join(f"{field} = ?" for field in values)
    params = [_encode(spec, field, value) for field, value in values.items()]
    connection = get_db()
    cursor = connection.execute(
        f"UPDATE {table} SET {assignments} WHERE id = ?", params + [record_id]
    )
    connection.commit()
    if cursor.rowcount == 0:
        return None
    return _get(table, record_id)


def _delete(table: str, record_id: int) -> bool:
    connection = get_db()
    cursor = connection.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))
    connection.commit()
    return cursor.rowcount > 0


def _list(
    table: str,
    filters: dict[str, Any],
    limit: int | None,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    spec = _TABLES[table]
    _check_page(limit, offset)
    clauses: list[str] = []
    params: list[Any] = []
    for field, value in filters.items():
        if field not in spec["fields"]:
            raise ValueError(f"cannot filter {table} by {field!r}")
        if value is None:
            continue
        clauses.append(f"{field} = ?")
        params.append(_encode(spec, field, value))
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""

    connection = get_db()
    total = connection.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]

    sql = f"SELECT * FROM {table}{where} ORDER BY id DESC"
    page_params = list(params)
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        page_params += [limit, offset]
    elif offset:
        sql += " LIMIT -1 OFFSET ?"
        page_params.append(offset)
    rows = connection.execute(sql, page_params).fetchall()
    return [_decode(spec, row) for row in rows], total  # type: ignore[misc]


# --------------------------------------------------------------------------
# datasets
# --------------------------------------------------------------------------

def create_dataset(
    *,
    name: str,
    source: str,
    raw_filename: str,
    processed_filename: str,
    n_rows: int,
    n_columns: int,
    column_names: list[str],
    has_group: bool = False,
    original_filename: str | None = None,
    summary: dict | None = None,
) -> dict[str, Any]:
    return _insert("datasets", {
        "name": name,
        "source": source,
        "original_filename": original_filename,
        "raw_filename": raw_filename,
        "processed_filename": processed_filename,
        "n_rows": n_rows,
        "n_columns": n_columns,
        "column_names": column_names,
        "has_group": has_group,
        "summary": summary,
    })


def get_dataset(dataset_id: int) -> dict[str, Any] | None:
    return _get("datasets", dataset_id)


def list_datasets(
    source: str | None = None, limit: int | None = 50, offset: int = 0
) -> tuple[list[dict[str, Any]], int]:
    return _list("datasets", {"source": source}, limit, offset)


def update_dataset(dataset_id: int, **values: Any) -> dict[str, Any] | None:
    return _update("datasets", dataset_id, values)


def delete_dataset(dataset_id: int) -> bool:
    """Delete the row; dependent runs/models are removed by ON DELETE CASCADE."""
    return _delete("datasets", dataset_id)


# --------------------------------------------------------------------------
# simulation_runs
# --------------------------------------------------------------------------

def create_simulation_run(
    *,
    dataset_id: int,
    seed: int,
    generator_version: str,
    n_rows: int,
    scenario_mix: dict,
    scenario_counts: dict | None = None,
    report: dict | None = None,
    raw_sha256: str | None = None,
) -> dict[str, Any]:
    return _insert("simulation_runs", {
        "dataset_id": dataset_id,
        "seed": seed,
        "generator_version": generator_version,
        "n_rows": n_rows,
        "scenario_mix": scenario_mix,
        "scenario_counts": scenario_counts,
        "report": report,
        "raw_sha256": raw_sha256,
    })


def get_simulation_run(run_id: int) -> dict[str, Any] | None:
    return _get("simulation_runs", run_id)


def get_simulation_run_for_dataset(dataset_id: int) -> dict[str, Any] | None:
    items, _ = _list("simulation_runs", {"dataset_id": dataset_id}, 1, 0)
    return items[0] if items else None


def list_simulation_runs(
    limit: int | None = 50, offset: int = 0
) -> tuple[list[dict[str, Any]], int]:
    return _list("simulation_runs", {}, limit, offset)


# --------------------------------------------------------------------------
# analysis_runs  (used by M5's analysis_service / prediction_service)
# --------------------------------------------------------------------------

def create_analysis_run(
    dataset_id: int, analysis_type: str, parameters: dict | None = None
) -> dict[str, Any]:
    """Register a run with status 'running'; finish it with finish_analysis_run."""
    return _insert("analysis_runs", {
        "dataset_id": dataset_id,
        "analysis_type": analysis_type,
        "parameters": parameters if parameters is not None else {},
        "status": "running",
    })


def finish_analysis_run(
    run_id: int,
    *,
    status: str = "succeeded",
    result: Any = None,
    error: str | None = None,
    duration_ms: int | None = None,
) -> dict[str, Any] | None:
    if status not in ("succeeded", "failed"):
        raise ValueError("status must be 'succeeded' or 'failed'")
    return _update("analysis_runs", run_id, {
        "status": status,
        "result": result,
        "error": error,
        "duration_ms": duration_ms,
        "finished_at": utc_now_iso(),
    })


def get_analysis_run(run_id: int) -> dict[str, Any] | None:
    return _get("analysis_runs", run_id)


def list_analysis_runs(
    dataset_id: int | None = None,
    analysis_type: str | None = None,
    status: str | None = None,
    limit: int | None = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    return _list(
        "analysis_runs",
        {"dataset_id": dataset_id, "analysis_type": analysis_type, "status": status},
        limit,
        offset,
    )


def delete_analysis_run(run_id: int) -> bool:
    return _delete("analysis_runs", run_id)


# --------------------------------------------------------------------------
# model_results  (fitted models; the .rds file itself lives in MODELS_DIR)
# --------------------------------------------------------------------------

def create_model_result(
    *,
    dataset_id: int,
    model_type: str,
    run_id: int | None = None,
    response: str | None = None,
    predictors: list[str] | None = None,
    model_filename: str | None = None,
    metrics: dict | None = None,
    summary: Any = None,
) -> dict[str, Any]:
    if run_id is not None:
        run = get_analysis_run(run_id)
        if run is None:
            raise ValueError(f"analysis run {run_id} does not exist")
        if run["dataset_id"] != dataset_id:
            raise ValueError(
                f"analysis run {run_id} belongs to dataset {run['dataset_id']}, "
                f"not dataset {dataset_id}"
            )

    return _insert("model_results", {
        "dataset_id": dataset_id,
        "run_id": run_id,
        "model_type": model_type,
        "response": response,
        "predictors": predictors,
        "model_filename": model_filename,
        "metrics": metrics,
        "summary": summary,
    })


def get_model_result(model_id: int) -> dict[str, Any] | None:
    return _get("model_results", model_id)


def update_model_result(model_id: int, **values: Any) -> dict[str, Any] | None:
    return _update("model_results", model_id, values)


def list_model_results(
    dataset_id: int | None = None,
    run_id: int | None = None,
    model_type: str | None = None,
    limit: int | None = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    return _list(
        "model_results",
        {"dataset_id": dataset_id, "run_id": run_id, "model_type": model_type},
        limit,
        offset,
    )


def delete_model_result(model_id: int) -> bool:
    return _delete("model_results", model_id)


# --------------------------------------------------------------------------
# reports
# --------------------------------------------------------------------------

def create_report(
    *,
    title: str,
    report_format: str,
    filename: str,
    size_bytes: int,
    dataset_id: int | None = None,
    run_ids: list[int] | None = None,
    model_ids: list[int] | None = None,
    figures: list[str] | None = None,
    document: dict | None = None,
) -> dict[str, Any]:
    return _insert("reports", {
        "title": title,
        "report_format": report_format,
        "dataset_id": dataset_id,
        "run_ids": run_ids,
        "model_ids": model_ids,
        "figures": figures,
        "document": document,
        "filename": filename,
        "size_bytes": size_bytes,
    })


def get_report(report_id: int) -> dict[str, Any] | None:
    return _get("reports", report_id)


def list_reports(
    dataset_id: int | None = None, limit: int | None = 50, offset: int = 0
) -> tuple[list[dict[str, Any]], int]:
    return _list("reports", {"dataset_id": dataset_id}, limit, offset)


def delete_report(report_id: int) -> bool:
    return _delete("reports", report_id)
