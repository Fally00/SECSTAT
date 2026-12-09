"""Small, dependency-light helpers shared by backend services and routes.

Domain validation belongs in :mod:`backend.utils.validators`; this module
contains reusable formatting, pagination, and safe file-storage operations.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timezone
from pathlib import Path, PureWindowsPath
import math
import shutil
from typing import Any, BinaryIO, Iterable
from uuid import uuid4

from werkzeug.utils import secure_filename as _werkzeug_secure_filename


def utc_now_iso() -> str:
    """Return the current UTC time in the API's second-precision ISO format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def json_safe(value: Any) -> Any:
    """Convert nested values to JSON-safe equivalents.

    Non-finite floats become ``None`` (JSON ``null``), matching the API
    contract. Mappings and sequences are converted recursively; dates and
    paths become strings. Other values are returned unchanged for Flask's JSON
    provider to handle or reject.
    """
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return value


def paginate(items: Iterable[Any], limit: int, offset: int) -> tuple[list[Any], int]:
    """Return ``(page, total_count)`` for a sequence or other iterable.

    ``limit`` and ``offset`` must be non-negative integers; booleans are
    rejected even though Python treats them as integers.
    """
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise ValueError("limit must be a non-negative integer")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")

    materialized = list(items)
    return materialized[offset:offset + limit], len(materialized)


def safe_filename(filename: str, default: str = "upload") -> str:
    """Return a sanitized display filename, with a non-empty fallback."""
    if not isinstance(filename, str):
        filename = ""
    cleaned = _werkzeug_secure_filename(filename)
    if cleaned in ("", ".", ".."):
        cleaned = _werkzeug_secure_filename(default) or "upload"
    return cleaned


def resolve_storage_path(directory: str | Path, filename: str) -> Path:
    """Resolve a filename beneath ``directory`` and reject path traversal.

    Use generated filenames for new uploads. This helper is for safely
    resolving already-generated names when reading or deleting stored files.
    """
    if (
        not isinstance(filename, str)
        or not filename
        or Path(filename).name != filename
        or PureWindowsPath(filename).name != filename
    ):
        raise ValueError("filename must be a single path component")

    root = Path(directory).resolve()
    candidate = (root / filename).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise ValueError("file path must stay inside the storage directory") from None
    return candidate


def save_uploaded_file(
    upload: Any,
    directory: str | Path,
    allowed_extensions: Iterable[str] = ("csv",),
) -> Path:
    """Save an uploaded file under a generated, non-overwriting filename.

    ``upload`` may be a Flask/Werkzeug ``FileStorage`` or a binary file-like
    object with a ``filename`` attribute. The original basename is sanitized
    only to determine its extension; it is never used as the stored path.
    Raises ``ValueError`` for a missing or disallowed extension and propagates
    filesystem/stream errors to the caller.
    """
    original_name = getattr(upload, "filename", "")
    cleaned_name = safe_filename(original_name)
    suffix = Path(cleaned_name).suffix.lower()
    allowed = {
        "." + str(ext).lower().lstrip(".")
        for ext in allowed_extensions
        if str(ext).strip()
    }
    if not suffix or suffix not in allowed:
        choices = ", ".join(sorted(ext.lstrip(".") for ext in allowed))
        raise ValueError(f"file extension must be one of: {choices}")

    stream: BinaryIO | None = getattr(upload, "stream", upload)
    if stream is None or not callable(getattr(stream, "read", None)):
        raise TypeError("upload must provide a readable binary stream")

    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{uuid4().hex}{suffix}"
    created = False
    try:
        # Exclusive creation prevents accidental overwrite, including in the
        # extremely unlikely event that a generated identifier already exists.
        with target.open("xb") as destination:
            created = True
            shutil.copyfileobj(stream, destination)
    except Exception:
        if created:
            target.unlink(missing_ok=True)
        raise
    return target
