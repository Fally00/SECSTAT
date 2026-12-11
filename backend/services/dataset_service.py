# Business logic for dataset ingestion, preprocessing, metadata extraction, and storage.
"""
Upload, column validation, previews and processed copies.
Storage layout
    data/raw/uploads/<uuid>.csv     original upload, never modified (read-only)
    data/raw/simulated/<uuid>.csv   simulator output, never modified (read-only)
    data/processed/dataset_<uuid>.csv   cleaned copy that every analysis reads

The processed copy keeps only the project columns (required + Traffic_Level),
in canonical order and with canonical names, and drops invalid rows (including
rows whose Traffic_Level is not one of M5's ALLOWED_TRAFFIC_LEVELS; spelling
variants such as "ddos_like" are normalized to "DDoS-like"). What was
renamed, ignored or rejected is recorded in `dataset["summary"]`.
"""

from __future__ import annotations

import csv
import logging
import math
import os
import re
import tempfile
from collections import Counter
from itertools import islice
from pathlib import Path
from typing import Any
from uuid import uuid4
from flask import current_app
from backend import database as db
from backend.app import ApiError

try:
    from backend.utils.helpers import resolve_storage_path, safe_filename, save_uploaded_file
except ImportError:  # helpers.py sits directly in backend/
    from backend.helpers import resolve_storage_path, safe_filename, save_uploaded_file

try:  # keep upload validation identical to what M5's analyses will accept
    from backend.utils.validators import ALLOWED_TRAFFIC_LEVELS
except ImportError:
    ALLOWED_TRAFFIC_LEVELS = {"Normal", "Elevated", "DDoS-like"}

log = logging.getLogger("secstat.datasets")

RAW_SUBDIRS = {"upload": "uploads", "simulation": "simulated"}
DEFAULT_MIN_ROWS = 10        # override with app.config["DATASET_MIN_ROWS"]
MAX_PREVIEW_ROWS = 1000
MAX_EXAMPLES = 5
MAX_GROUP_LEVELS = 50
_INTERNAL_FIELDS = ("raw_filename", "processed_filename")


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def _cfg(key: str) -> Any:
    return current_app.config[key]


def _as_id(value: Any, name: str = "dataset_id") -> int:
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ApiError("validation_error", f"{name} must be a positive integer.", 422)
    return value


def _page(limit: Any, offset: Any) -> tuple[int, int]:
    for label, value in (("limit", limit), ("offset", offset)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ApiError("validation_error", f"{label} must be a non-negative integer.", 422)
    return limit, offset


def _public(record: dict[str, Any]) -> dict[str, Any]:
    """Hide server-side storage names from API responses."""
    return {key: value for key, value in record.items() if key not in _INTERNAL_FIELDS}


def to_api_dataset(record: dict[str, Any]) -> dict[str, Any]:
    """Convert a stored dataset row to the public dataset contract."""
    source = {"upload": "uploaded", "simulation": "simulated"}.get(record["source"])
    simulation_run = db.get_simulation_run_for_dataset(record["id"]) if source == "simulated" else None
    simulation = None
    if simulation_run is not None:
        simulation = {
            "seed": simulation_run["seed"],
            "generator_version": simulation_run["generator_version"],
            "scenario_mix": simulation_run["scenario_mix"],
        }
    return {
        "id": record["id"],
        "name": record["name"],
        "kind": "raw",
        "source": source,
        "parent_id": None,
        "rows": record["n_rows"],
        "columns": record["column_names"],
        "simulation": simulation,
        "created_at": record["created_at"],
    }


def _require(dataset_id: Any) -> dict[str, Any]:
    record = db.get_dataset(_as_id(dataset_id))
    if record is None:
        raise ApiError("not_found", f"Dataset {dataset_id} not found.", 404)
    return record


def raw_directory(source: str) -> Path:
    return Path(_cfg("DATA_RAW_DIR")) / RAW_SUBDIRS[source]


def _remove(path: Path | str | None) -> None:
    """Delete a stored file; raw files are read-only so relax that first."""
    if path is None:
        return
    target = Path(path)
    try:
        os.chmod(target, 0o666)
    except OSError:
        pass
    try:
        target.unlink(missing_ok=True)
    except OSError:
        log.warning("could not delete %s", target)


def _clean_name(name: Any, fallback: str) -> str:
    if name is not None and not isinstance(name, str):
        raise ApiError("validation_error", "name must be a string.", 422)
    candidate = name if name and name.strip() else fallback
    candidate = " ".join(candidate.split())[:120]
    return candidate or "dataset"


def _norm_header(text: str) -> str:
    return re.sub(r"[\s\-]+", "_", text.strip()).lower()


def _group_key(text: str) -> str:
    """'ddos_like', 'DDoS-like', 'DDOS LIKE' -> 'ddoslike' (for label matching)."""
    return re.sub(r"[\s_\-]+", "", text).lower()


def _fmt_number(value: float) -> str:
    if value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value)


def _parse_cell(text: str) -> int | float | str:
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


# --------------------------------------------------------------------------
# CSV validation + processed copy
# --------------------------------------------------------------------------

def _process_csv(raw_path: Path, processed_dir: Path) -> tuple[Path, dict[str, Any], list[str]]:
    """Validate `raw_path` and write the processed copy.

    Returns `(processed_path, summary, output_columns)` or raises ApiError.
    """
    required = tuple(_cfg("REQUIRED_COLUMNS"))
    optional = tuple(_cfg("OPTIONAL_COLUMNS"))
    ranges = _cfg("PLAUSIBLE_RANGES")
    group_col = _cfg("GROUP")
    min_rows = int(current_app.config.get("DATASET_MIN_ROWS", DEFAULT_MIN_ROWS))
    canonical = required + optional
    by_norm = {_norm_header(column): column for column in canonical}
    group_lookup = {_group_key(level): level for level in ALLOWED_TRAFFIC_LEVELS}

    processed_dir.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with raw_path.open("r", encoding="utf-8-sig", newline="") as source, \
                tempfile.NamedTemporaryFile(
                    "w", encoding="utf-8", newline="", dir=processed_dir,
                    prefix=".tmp-", suffix=".csv", delete=False) as target:
            tmp_path = Path(target.name)

            first_line = source.readline()
            if not first_line.strip():
                raise ApiError("validation_error", "The file is empty.", 422)
            source.seek(0)
            delimiter = max((",", ";", "\t"), key=first_line.count)
            reader = csv.reader(source, delimiter=delimiter)
            header = next(reader, None)
            if not header:
                raise ApiError("validation_error", "The file has no header row.", 422)

            # ---- column mapping (case/space-insensitive, extras ignored) ----
            index_of: dict[str, int] = {}
            renamed: dict[str, str] = {}
            ignored: list[str] = []
            for position, original in enumerate(header):
                column = by_norm.get(_norm_header(original))
                if column is None:
                    ignored.append(original.strip())
                    continue
                if column in index_of:
                    raise ApiError(
                        "validation_error",
                        f"Column {column!r} appears more than once in the header.",
                        422,
                    )
                index_of[column] = position
                if original.strip() != column:
                    renamed[original.strip()] = column
            missing = [column for column in required if column not in index_of]
            if missing:
                raise ApiError(
                    "validation_error",
                    "Missing required columns: " + ", ".join(missing) + ".",
                    422,
                    {
                        "missing_columns": missing,
                        "required_columns": list(required),
                        "found_columns": [name.strip() for name in header],
                    },
                )

            out_columns = [column for column in canonical if column in index_of]
            positions = [index_of[column] for column in out_columns]
            numeric_columns = [column for column in out_columns if column != group_col]
            stats = {column: [0, 0.0, math.inf, -math.inf] for column in numeric_columns}

            writer = csv.writer(target, lineterminator="\n")
            writer.writerow(out_columns)

            rows_read = 0
            rows_valid = 0
            rejected: Counter[str] = Counter()
            examples: list[dict[str, Any]] = []
            groups: Counter[str] = Counter()

            def reject(reason: str, line: int, column: str | None = None) -> None:
                rejected[reason] += 1
                if len(examples) < MAX_EXAMPLES:
                    example: dict[str, Any] = {"line": line, "reason": reason}
                    if column:
                        example["column"] = column
                    examples.append(example)

            for row in reader:
                if not row or all(not cell.strip() for cell in row):
                    continue  # blank line
                rows_read += 1
                line = reader.line_num
                if len(row) != len(header):
                    reject("wrong_width", line)
                    continue

                values: list[Any] = []
                problem: tuple[str, str] | None = None
                for column, position in zip(out_columns, positions):
                    cell = row[position].strip()
                    if column == group_col:
                        if not cell:
                            problem = ("missing_group", column)
                            break
                        level = group_lookup.get(_group_key(cell))
                        if level is None:
                            problem = ("invalid_group", column)
                            break
                        values.append(level)  # canonical spelling, e.g. "ddos_like" -> "DDoS-like"
                        continue
                    if not cell:
                        problem = ("missing_value", column)
                        break
                    try:
                        number = float(cell)
                    except ValueError:
                        problem = ("non_numeric", column)
                        break
                    if not math.isfinite(number):
                        problem = ("non_numeric", column)
                        break
                    low, high = ranges.get(column, (None, None))
                    if (low is not None and number < low) or (high is not None and number > high):
                        problem = ("out_of_range", column)
                        break
                    values.append(number)
                if problem:
                    reject(problem[0], line, problem[1])
                    continue

                rows_valid += 1
                output_row: list[Any] = []
                for column, value in zip(out_columns, values):
                    if column == group_col:
                        groups[value] += 1
                        output_row.append(value)
                    else:
                        entry = stats[column]
                        entry[0] += 1
                        entry[1] += value
                        entry[2] = min(entry[2], value)
                        entry[3] = max(entry[3], value)
                        output_row.append(_fmt_number(value))
                writer.writerow(output_row)

        details = {
            "rows_read": rows_read,
            "rows_valid": rows_valid,
            "min_rows": min_rows,
            "rejected_by_reason": dict(rejected),
            "rejected_examples": examples,
        }
        if rows_valid < min_rows:
            raise ApiError(
                "validation_error",
                f"Only {rows_valid} valid rows were found; at least {min_rows} are required.",
                422,
                details,
            )

        summary: dict[str, Any] = {
            "rows_read": rows_read,
            "rows_valid": rows_valid,
            "rows_rejected": rows_read - rows_valid,
            "rejected_by_reason": dict(rejected),
            "rejected_examples": examples,
            "ignored_columns": ignored,
            "renamed_columns": renamed,
            "column_stats": {
                column: {"min": entry[2], "mean": entry[1] / entry[0], "max": entry[3]}
                for column, entry in stats.items() if entry[0]
            },
        }
        if group_col in out_columns:
            summary["group_levels"] = len(groups)
            if len(groups) <= MAX_GROUP_LEVELS:
                summary["group_counts"] = dict(groups)

        final_path = processed_dir / f"dataset_{uuid4().hex}.csv"
        tmp_path.replace(final_path)
        tmp_path = None
        return final_path, summary, out_columns
    except UnicodeDecodeError:
        raise ApiError("validation_error", "The file must be UTF-8 encoded text.", 422) from None
    except csv.Error as error:
        raise ApiError("validation_error", f"The file is not a valid CSV: {error}", 422) from None
    finally:
        if tmp_path is not None:
            _remove(tmp_path)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def register_dataset_file(
    raw_path: Path | str,
    *,
    name: str | None = None,
    source: str = "upload",
    original_filename: str | None = None,
) -> dict[str, Any]:
    """Validate an already-stored raw file, create its processed copy and DB row.

    The raw file must already sit in `raw_directory(source)`. It is made
    read-only here. On failure nothing is left behind except the raw file,
    which the caller owns and should delete.
    """
    if source not in RAW_SUBDIRS:
        raise ValueError(f"source must be one of {sorted(RAW_SUBDIRS)}")
    raw_path = Path(raw_path)
    if raw_path.resolve().parent != raw_directory(source).resolve():
        raise ValueError("raw file must be stored in the managed raw directory for this source")

    fallback = Path(original_filename).stem if original_filename else raw_path.stem
    dataset_name = _clean_name(name, fallback)

    processed_path: Path | None = None
    try:
        processed_path, summary, columns = _process_csv(raw_path, Path(_cfg("DATA_PROCESSED_DIR")))
        try:
            os.chmod(raw_path, 0o444)  # raw data is immutable
        except OSError:
            pass
        record = db.create_dataset(
            name=dataset_name,
            source=source,
            original_filename=original_filename,
            raw_filename=raw_path.name,
            processed_filename=processed_path.name,
            n_rows=summary["rows_valid"],
            n_columns=len(columns),
            column_names=columns,
            has_group=_cfg("GROUP") in columns,
            summary=summary,
        )
    except Exception:
        _remove(processed_path)
        raise
    return _public(record)


def upload_dataset(upload: Any, name: str | None = None) -> dict[str, Any]:
    """Store an uploaded CSV (Werkzeug FileStorage) and register it."""
    if upload is None or not getattr(upload, "filename", ""):
        raise ApiError("validation_error", "A CSV file is required (form field 'file').", 400)

    original = safe_filename(upload.filename, default="upload.csv")
    try:
        raw_path = save_uploaded_file(
            upload, raw_directory("upload"), _cfg("ALLOWED_UPLOAD_EXTENSIONS")
        )
    except ValueError as error:
        raise ApiError("unsupported_media_type", str(error), 415) from None
    except TypeError as error:
        raise ApiError("validation_error", str(error), 400) from None

    try:
        return register_dataset_file(
            raw_path, name=name, source="upload", original_filename=original
        )
    except Exception:
        _remove(raw_path)
        raise


def list_datasets(
    limit: int = 50, offset: int = 0, source: str | None = None
) -> tuple[list[dict[str, Any]], int]:
    limit, offset = _page(limit, offset)
    if source is not None and source not in RAW_SUBDIRS:
        raise ApiError("validation_error", f"source must be one of {sorted(RAW_SUBDIRS)}.", 422)
    items, total = db.list_datasets(source=source, limit=limit, offset=offset)
    return [_public(item) for item in items], total


def get_dataset(dataset_id: Any) -> dict[str, Any]:
    return _public(_require(dataset_id))


def get_dataset_path(dataset_id: Any, processed: bool = True) -> Path:
    """Absolute path of the processed (default) or raw CSV, for Rscript/downloads."""
    record = _require(dataset_id)
    if processed:
        directory, filename = Path(_cfg("DATA_PROCESSED_DIR")), record["processed_filename"]
    else:
        directory, filename = raw_directory(record["source"]), record["raw_filename"]
    path = resolve_storage_path(directory, filename)
    if not path.is_file():
        raise ApiError("dataset_file_missing", "The dataset file is missing on the server.", 404)
    return path


def get_preview(dataset_id: Any, limit: int = 10, offset: int = 0) -> dict[str, Any]:
    """Rows of the processed copy: `{columns, rows, total_rows, limit, offset}`."""
    limit, offset = _page(limit, offset)
    if limit > MAX_PREVIEW_ROWS:
        raise ApiError("validation_error", f"limit must be at most {MAX_PREVIEW_ROWS}.", 422)
    record = _require(dataset_id)
    path = get_dataset_path(record["id"], processed=True)
    group_col = _cfg("GROUP")

    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = list(reader.fieldnames or [])
        rows = []
        for row in islice(reader, offset, offset + limit):
            rows.append({
                column: (row[column] if column == group_col else _parse_cell(row[column]))
                for column in columns
            })
    return {
        "columns": columns,
        "rows": rows,
        "total_rows": record["n_rows"],
        "limit": limit,
        "offset": offset,
    }


def delete_dataset(dataset_id: Any) -> None:
    """Delete the dataset, its runs/models (cascade) and all stored files.

    Generated reports are kept: each one stores its own snapshot.
    """
    record = _require(dataset_id)
    models, _ = db.list_model_results(dataset_id=record["id"], limit=None)

    files: list[Path] = []
    try:
        files.append(resolve_storage_path(Path(_cfg("DATA_PROCESSED_DIR")), record["processed_filename"]))
        files.append(resolve_storage_path(raw_directory(record["source"]), record["raw_filename"]))
        for model in models:
            if model.get("model_filename"):
                files.append(resolve_storage_path(Path(_cfg("MODELS_DIR")), model["model_filename"]))
    except ValueError:
        log.warning("dataset %s has an invalid stored filename; skipping file cleanup", record["id"])

    db.delete_dataset(record["id"])
    for path in files:
        _remove(path)
