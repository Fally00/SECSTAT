"""

Assembles reports from stored results (dataset summary, simulation settings,
analysis runs, fitted models) and figures, then exports them as HTML or
Markdown (`REPORT_FORMATS` in backend/config.py).

A report is created from a snapshot: the content is frozen in the database
when the report is created, so it still exports correctly after the dataset
or runs it was built from are deleted. Because the snapshot is stored, the
same report can be exported again in any other allowed format.

Results of R analyses are rendered generically (key/value tables, tables for
lists of records, nested headings), so no particular result schema from
analysis_service is required.
"""

from __future__ import annotations
import base64
import html
import json
import logging
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4
from flask import current_app
from backend import database as db
from backend.app import ApiError
from backend.services import dataset_service

try:
    from backend.utils.helpers import resolve_storage_path, utc_now_iso
except ImportError:  # helpers.py sits directly in backend/
    from backend.helpers import resolve_storage_path, utc_now_iso

log = logging.getLogger("secstat.reports")

FORMAT_INFO = {
    "html": (".html", "text/html; charset=utf-8"),
    "markdown": (".md", "text/markdown; charset=utf-8"),
}
FIGURE_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".svg": "image/svg+xml",
}
MAX_FIGURE_BYTES = 5 * 1024 * 1024
MAX_TITLE = 200
MAX_NOTES = 5000
MAX_RUNS = 50
MAX_MODELS = 50
MAX_FIGURES = 30
MAX_ITEMS = 50       # list items / table rows rendered per value
MAX_COLUMNS = 30
MAX_DEPTH = 6

SIMULATION_CAVEATS = (
    "CPU_Usage and Response_Time are simulated from the network load; they are not server measurements.",
    "CPU_Usage and Response_Time are related by construction, so model fit on them is not independent evidence of a real server relationship.",
    "Scenario proportions define the experimental sample and do not estimate real-world prevalence.",
    "Bandwidth in simulated data is a derived rate in Mbps, not a percentage.",
)


# --------------------------------------------------------------------------
# Validation helpers
# --------------------------------------------------------------------------

def _cfg(key: str) -> Any:
    return current_app.config[key]


def _check_format(report_format: Any) -> str:
    allowed = tuple(_cfg("REPORT_FORMATS"))
    if report_format not in allowed or report_format not in FORMAT_INFO:
        raise ApiError(
            "validation_error",
            "report_format must be one of: " + ", ".join(allowed) + ".",
            422,
            {"allowed": list(allowed)},
        )
    return report_format


def _check_title(title: Any) -> str:
    if not isinstance(title, str) or not title.strip():
        raise ApiError("validation_error", "title is required.", 422)
    title = " ".join(title.split())
    if len(title) > MAX_TITLE:
        raise ApiError("validation_error", f"title must be at most {MAX_TITLE} characters.", 422)
    return title


def _check_ids(values: Any, name: str, limit: int) -> list[int]:
    if not isinstance(values, (list, tuple)):
        raise ApiError("validation_error", f"{name} must be a list of ids.", 422)
    ids: list[int] = []
    for value in values:
        item = dataset_service._as_id(value, name)
        if item not in ids:
            ids.append(item)
    if len(ids) > limit:
        raise ApiError("validation_error", f"{name} may contain at most {limit} ids.", 422)
    return ids


def _figure_path(name: str) -> Path:
    return resolve_storage_path(Path(_cfg("REPORTS_FIGURES_DIR")), name)


def _check_figures(figures: Any) -> list[str]:
    if figures is None:
        return []
    if not isinstance(figures, (list, tuple)) or len(figures) > MAX_FIGURES:
        raise ApiError(
            "validation_error", f"figures must be a list of at most {MAX_FIGURES} file names.", 422
        )
    names: list[str] = []
    for name in figures:
        try:
            path = _figure_path(name)
        except ValueError as error:
            raise ApiError("validation_error", f"Invalid figure name: {error}", 422) from None
        if path.suffix.lower() not in FIGURE_TYPES:
            raise ApiError(
                "validation_error",
                "Figures must be one of: " + ", ".join(sorted(FIGURE_TYPES)) + ".",
                422,
            )
        if not path.is_file():
            raise ApiError("not_found", f"Figure {name!r} was not found.", 404)
        if path.stat().st_size > MAX_FIGURE_BYTES:
            raise ApiError("validation_error", f"Figure {name!r} is larger than 5 MB.", 422)
        if name not in names:
            names.append(name)
    return names


def _require_report(report_id: Any) -> dict[str, Any]:
    record = db.get_report(dataset_service._as_id(report_id, "report_id"))
    if record is None:
        raise ApiError("not_found", f"Report {report_id} not found.", 404)
    return record


def _public(record: dict[str, Any], include_document: bool = False) -> dict[str, Any]:
    hidden = {"filename"} if include_document else {"filename", "document"}
    return {key: value for key, value in record.items() if key not in hidden}


# --------------------------------------------------------------------------
# Snapshot
# --------------------------------------------------------------------------

def _build_document(
    title: str,
    dataset: dict[str, Any],
    runs: list[dict[str, Any]],
    models: list[dict[str, Any]],
    figures: list[str],
    notes: str | None,
) -> dict[str, Any]:
    simulation = db.get_simulation_run_for_dataset(dataset["id"])
    caveats = list(SIMULATION_CAVEATS) if dataset["source"] == "simulation" else []
    return {
        "title": title,
        "generated_at": utc_now_iso(),
        "notes": notes,
        "dataset": dataset,
        "simulation": simulation,
        "analyses": [
            {
                "id": run["id"],
                "analysis_type": run["analysis_type"],
                "parameters": run["parameters"],
                "result": run["result"],
                "duration_ms": run["duration_ms"],
                "created_at": run["created_at"],
            }
            for run in runs
        ],
        "models": [
            {
                "id": model["id"],
                "run_id": model["run_id"],
                "model_type": model["model_type"],
                "response": model["response"],
                "predictors": model["predictors"],
                "metrics": model["metrics"],
                "summary": model["summary"],
                "created_at": model["created_at"],
            }
            for model in models
        ],
        "figures": figures,
        "caveats": caveats,
    }


# --------------------------------------------------------------------------
# Rendering: document -> neutral blocks -> Markdown / HTML
# --------------------------------------------------------------------------
# Block kinds: ("h", level, text) ("p", text) ("kv", [(key, value)])
#              ("table", headers, rows) ("list", items) ("img", name)

def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


_LABELS = {
    "r_squared": "R²",
    "adj_r_squared": "Adjusted R²",
    "std_error": "Std. Error",
    "t_value": "t-value",
    "p_value": "p-value",
    "f_statistic": "F-statistic",
    "df_model": "Model df",
    "df_residual": "Residual df",
    "cv_rmse": "CV RMSE (ms)",
    "nested_test_p_value": "Nested F-test p",
    "adjusted_p_value": "Adjusted p-value",
    "cooks_distance": "Cook's distance",
    "standardized_residual": "Std. residual",
    "intercept_pct": "Intercept (%)",
    "load_coefficient_pct": "Load coeff. (%)",
    "noise_sd_pct": "Noise SD (%)",
    "intercept_ms": "Intercept (ms)",
    "load_coefficient_ms": "Load coeff. (ms)",
    "cpu_coefficient_ms": "CPU coeff. (ms)",
    "noise_sd_ms": "Noise SD (ms)",
    "coefficient_ms": "Saturation coeff. (ms)",
    "reference_quantile": "Reference quantile",
    "simulation_model": "Simulation Model",
    "cpu_usage": "CPU Usage Model",
    "response_time": "Response Time Model",
    "valid_ranges": "Valid Ranges",
    "load_index": "Load Index",
}


def _human_label(key: str) -> str:
    text = str(key)
    if text in _LABELS:
        return _LABELS[text]
    if "_" in text and not any(ch.isupper() for ch in text):
        return text.replace("_", " ").capitalize()
    return text


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.4g}" if math.isfinite(value) else "—"
    return str(value)


def _truncate(text: str, size: int = 500) -> str:
    return text if len(text) <= size else text[: size - 1] + "…"


def _value_blocks(value: Any, level: int = 4, depth: int = 0) -> list[tuple]:
    level = min(level, 6)
    if _is_scalar(value):
        return [("p", _fmt(value))]
    if depth >= MAX_DEPTH:
        return [("p", _truncate(json.dumps(value, default=str)))]

    if isinstance(value, dict):
        blocks: list[tuple] = []
        flat = [(_human_label(key), _fmt(item)) for key, item in value.items() if _is_scalar(item)]
        if flat:
            blocks.append(("kv", flat))
        for key, item in value.items():
            if not _is_scalar(item):
                blocks.append(("h", level, _human_label(key)))
                blocks.extend(_value_blocks(item, level + 1, depth + 1))
        return blocks or [("p", "(empty)")]

    if isinstance(value, (list, tuple)):
        items = list(value)
        if not items:
            return [("p", "(empty)")]
        shown = items[:MAX_ITEMS]
        extra = len(items) - len(shown)
        blocks = []
        if all(_is_scalar(item) for item in shown):
            blocks.append(("p", ", ".join(_fmt(item) for item in shown)))
        elif all(isinstance(item, dict) and all(_is_scalar(x) for x in item.values()) for item in shown):
            records = [{str(k): v for k, v in item.items()} for item in shown]
            headers: list[str] = []
            for record in records:
                for key in record:
                    if key not in headers:
                        headers.append(key)
            headers = headers[:MAX_COLUMNS]
            display_headers = [_human_label(h) for h in headers]
            blocks.append(("table", display_headers, [[_fmt(r.get(h)) for h in headers] for r in records]))
        else:
            for index, item in enumerate(shown, start=1):
                blocks.append(("h", level, f"Item {index}"))
                blocks.extend(_value_blocks(item, level + 1, depth + 1))
        if extra > 0:
            blocks.append(("p", f"… and {extra} more"))
        return blocks

    return [("p", _fmt(str(value)))]


def _pairs(*items: tuple[str, Any]) -> list[tuple[str, str]]:
    return [(key, _fmt(value)) for key, value in items]


def _document_blocks(doc: dict[str, Any]) -> list[tuple]:
    blocks: list[tuple] = [("h", 1, doc["title"]), ("p", f"Generated {doc['generated_at']} (UTC)")]

    # ---- dataset ----
    dataset = doc["dataset"]
    summary = dataset.get("summary") or {}
    blocks += [
        ("h", 2, "Dataset"),
        ("kv", _pairs(
            ("Name", dataset["name"]),
            ("Source", dataset["source"]),
            ("Original file", dataset.get("original_filename")),
            ("Valid rows", dataset["n_rows"]),
            ("Columns", ", ".join(dataset.get("column_names") or [])),
            ("Created", dataset["created_at"]),
        )),
    ]
    stats = summary.get("column_stats") or {}
    if stats:
        blocks.append(("h", 3, "Column statistics"))
        blocks.append((
            "table", ["Column", "Min", "Mean", "Max"],
            [[col, _fmt(s.get("min")), _fmt(s.get("mean")), _fmt(s.get("max"))] for col, s in stats.items()],
        ))
    if summary.get("group_counts"):
        blocks.append(("h", 3, "Rows per Traffic_Level"))
        blocks.append(("table", ["Group", "Rows"], [[g, _fmt(n)] for g, n in summary["group_counts"].items()]))
    blocks.append(("h", 3, "Data quality"))
    blocks.append(("kv", _pairs(
        ("Rows read", summary.get("rows_read")),
        ("Rows kept", summary.get("rows_valid")),
        ("Rows rejected", summary.get("rows_rejected")),
    )))
    if summary.get("rejected_by_reason"):
        blocks.append(("kv", _pairs(*summary["rejected_by_reason"].items())))
    if summary.get("renamed_columns"):
        blocks.append(("p", "Renamed columns: " + ", ".join(f"{a} → {b}" for a, b in summary["renamed_columns"].items())))
    if summary.get("ignored_columns"):
        blocks.append(("p", "Ignored columns: " + ", ".join(summary["ignored_columns"])))

    # ---- simulation ----
    simulation = doc.get("simulation")
    if simulation:
        blocks += [
            ("h", 2, "Simulation"),
            ("kv", _pairs(
                ("Seed", simulation["seed"]),
                ("Generator version", simulation["generator_version"]),
                ("Rows", simulation["n_rows"]),
                ("Raw file SHA-256", simulation.get("raw_sha256")),
            )),
            ("h", 3, "Scenario mix"),
            *_value_blocks(simulation.get("scenario_mix"), 4),
            ("h", 3, "Scenario counts"),
            *_value_blocks(simulation.get("scenario_counts"), 4),
        ]
        model = (simulation.get("report") or {}).get("model")
        if model:
            blocks += [("h", 3, "Model assumptions"), *_value_blocks(model, 4)]

    # ---- analyses ----
    blocks.append(("h", 2, "Analyses"))
    if not doc["analyses"]:
        blocks.append(("p", "No analyses were included."))
    for run in doc["analyses"]:
        if run["analysis_type"] == "regression-plot" and isinstance(run["result"], list):
            obs = [r for r in run["result"] if isinstance(r, dict) and r.get("series") == "observed"]
            fit = [r for r in run["result"] if isinstance(r, dict) and r.get("series") == "fitted"]
            xs = [float(r["x"]) for r in fit if isinstance(r.get("x"), (int, float))]
            ys = [float(r["y"]) for r in fit if isinstance(r.get("y"), (int, float))]
            result_blocks = [("kv", _pairs(
                ("Observed points", len(obs)),
                ("Fitted curve points", len(fit)),
                ("Predictor range", f"{_fmt(min(xs))} to {_fmt(max(xs))}" if xs else "—"),
                ("Fitted response range", f"{_fmt(min(ys))} to {_fmt(max(ys))} ms" if ys else "—"),
            ))]
        else:
            result_blocks = _value_blocks(run["result"], 5)
        blocks += [
            ("h", 3, f"{run['analysis_type']} (run #{run['id']})"),
            ("kv", _pairs(("Executed", run["created_at"]), ("Duration (ms)", run["duration_ms"]))),
            ("h", 4, "Parameters"), *_value_blocks(run["parameters"], 5),
            ("h", 4, "Results"), *result_blocks,
        ]

    # ---- models ----
    included_runs = {run["id"] for run in doc["analyses"]}
    if doc["models"]:
        blocks.append(("h", 2, "Models"))
    for model in doc["models"]:
        blocks += [
            ("h", 3, f"{model['model_type']} (model #{model['id']})"),
            ("kv", _pairs(
                ("Response", model["response"]),
                ("Predictors", ", ".join(model["predictors"] or [])),
                ("Created", model["created_at"]),
            )),
        ]
        if model["metrics"]:
            blocks += [("h", 4, "Metrics"), *_value_blocks(model["metrics"], 5)]
        if model["run_id"] is not None and model["run_id"] in included_runs:
            # M5 stores the same result on the run and on the model; print it once.
            blocks.append(("p", f"Full results: see analysis run #{model['run_id']} above."))
        elif model["summary"]:
            summary_body = (
                {k: v for k, v in model["summary"].items() if k != "fit"}
                if isinstance(model["summary"], dict) and model["metrics"]
                else model["summary"]
            )
            if summary_body:
                blocks += [("h", 4, "Summary"), *_value_blocks(summary_body, 5)]

    # ---- figures / notes / caveats ----
    if doc["figures"]:
        blocks.append(("h", 2, "Figures"))
        blocks += [("img", name) for name in doc["figures"]]
    if doc.get("notes"):
        blocks += [("h", 2, "Notes"), ("p", doc["notes"])]
    if doc["caveats"]:
        blocks += [("h", 2, "Limitations"), ("list", list(doc["caveats"]))]
    return blocks


def _md_text(text: Any) -> str:
    return html.escape(str(text), quote=False).replace("\r", "")


def _md_cell(text: Any) -> str:
    return _md_text(text).replace("|", "\\|").replace("\n", " ")


def _blocks_to_markdown(blocks: list[tuple]) -> str:
    out: list[str] = []
    for block in blocks:
        kind = block[0]
        if kind == "h":
            out.append("#" * block[1] + " " + _md_text(block[2]).replace("\n", " "))
        elif kind == "p":
            out.append(_md_text(block[1]))
        elif kind == "kv":
            lines = ["| Field | Value |", "| --- | --- |"]
            lines += [f"| {_md_cell(k)} | {_md_cell(v)} |" for k, v in block[1]]
            out.append("\n".join(lines))
        elif kind == "table":
            headers, rows = block[1], block[2]
            lines = ["| " + " | ".join(_md_cell(h) for h in headers) + " |",
                     "| " + " | ".join("---" for _ in headers) + " |"]
            lines += ["| " + " | ".join(_md_cell(c) for c in row) + " |" for row in rows]
            out.append("\n".join(lines))
        elif kind == "list":
            out.append("\n".join(f"- {_md_text(item)}" for item in block[1]))
        elif kind == "img":
            alt = re.sub(r"[\[\]]", "", block[1])
            out.append(f"![{alt}](../figures/{quote(block[1])})")
    return "\n\n".join(out) + "\n"


_HTML_CSS = """
@page{size:A4;margin:14mm 15mm}
:root{color-scheme:light;--bg:#fff;--fg:#1e293b;--muted:#64748b;--line:#cbd5e1;--head:#f1f5f9;--accent:#166534}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif}
main{max-width:62rem;margin:0 auto;padding:2rem 1.25rem 4rem}
h1,h2,h3,h4,h5,h6{line-height:1.25;margin:1.3em 0 .45em;color:#0f172a;break-after:avoid;page-break-after:avoid}
h1{margin-top:0;font-size:1.75rem;border-bottom:2px solid var(--accent);padding-bottom:.3em}
h2{font-size:1.25rem;border-bottom:1px solid var(--line);padding-bottom:.22em;color:var(--accent)}
h3{font-size:1.05rem}
h4{font-size:.92rem;text-transform:uppercase;letter-spacing:.04em;color:#475569}
table{border-collapse:collapse;margin:.6em 0 1em;width:100%;font-size:.9em}
th,td{border:1px solid var(--line);padding:.42em .65em;text-align:left;vertical-align:top;overflow-wrap:break-word;word-break:normal}
th{background:var(--head);font-weight:600;color:#0f172a;white-space:nowrap}
table.kv-table th{width:28%;white-space:normal}
table.kv-table td{overflow-wrap:anywhere}
tr,figure{break-inside:avoid;page-break-inside:avoid}
.scroll{overflow-x:auto}
figure{margin:1.2em 0}img{max-width:100%;height:auto}figcaption,.missing{color:var(--muted);font-size:.9em}
@media print{
  body{font-size:9.5pt}
  main{max-width:none;padding:0}
  .scroll{overflow:visible}
  table{font-size:8.5pt}
}
"""


def _figure_data_uri(name: str) -> str | None:
    try:
        path = _figure_path(name)
        content_type = FIGURE_TYPES[path.suffix.lower()]
        data = path.read_bytes()
    except (ValueError, KeyError, OSError):
        return None
    return f"data:{content_type};base64,{base64.b64encode(data).decode('ascii')}"


def _blocks_to_html(blocks: list[tuple], title: str) -> str:
    esc = html.escape
    out: list[str] = []
    for block in blocks:
        kind = block[0]
        if kind == "h":
            out.append(f"<h{block[1]}>{esc(str(block[2]))}</h{block[1]}>")
        elif kind == "p":
            out.append(f"<p>{esc(str(block[1]))}</p>")
        elif kind == "kv":
            rows = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in block[1])
            out.append(f'<div class="scroll"><table class="kv-table"><tbody>{rows}</tbody></table></div>')
        elif kind == "table":
            head = "".join(f"<th>{esc(h)}</th>" for h in block[1])
            body = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in row) + "</tr>" for row in block[2])
            out.append(f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
        elif kind == "list":
            out.append("<ul>" + "".join(f"<li>{esc(str(i))}</li>" for i in block[1]) + "</ul>")
        elif kind == "img":
            source = _figure_data_uri(block[1])
            if source:
                out.append(f'<figure><img src="{source}" alt="{esc(block[1])}"><figcaption>{esc(block[1])}</figcaption></figure>')
            else:
                out.append(f'<p class="missing">Figure not available: {esc(block[1])}</p>')
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{esc(title)}</title>\n<style>{_HTML_CSS}</style>\n</head>\n<body>\n<main>\n"
        + "\n".join(out)
        + "\n</main>\n</body>\n</html>\n"
    )


def render_document(document: dict[str, Any], report_format: str) -> str:
    blocks = _document_blocks(document)
    if report_format == "markdown":
        return _blocks_to_markdown(blocks)
    return _blocks_to_html(blocks, document["title"])


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def _write_text_atomic(path: Path, text: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="\n", dir=path.parent, delete=False, suffix=".tmp"
        ) as stream:
            temp_name = stream.name
            stream.write(text)
        Path(temp_name).replace(path)
        temp_name = None
    finally:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)
    return path.stat().st_size


def create_report(
    title: Any,
    dataset_id: Any,
    report_format: Any = "html",
    run_ids: Any = None,
    model_ids: Any = None,
    figures: Any = None,
    notes: Any = None,
) -> dict[str, Any]:
    """Build and store a report.

    `run_ids` / `model_ids: ``None` = everything stored for the dataset
    (successful runs only; the most recent 50), a list = exactly those,
    `[]` = none. `figures` are file names inside reports/figures/.
    """
    title = _check_title(title)
    report_format = _check_format(report_format)
    dataset = dataset_service.get_dataset(dataset_id)
    if notes is not None:
        if not isinstance(notes, str) or len(notes) > MAX_NOTES:
            raise ApiError("validation_error", f"notes must be text of at most {MAX_NOTES} characters.", 422)
        notes = notes.strip() or None

    if run_ids is None:
        found, _ = db.list_analysis_runs(dataset_id=dataset["id"], status="succeeded", limit=MAX_RUNS)
        runs = list(reversed(found))
    else:
        runs = []
        for run_id in _check_ids(run_ids, "run_ids", MAX_RUNS):
            run = db.get_analysis_run(run_id)
            if run is None or run["dataset_id"] != dataset["id"]:
                raise ApiError("validation_error", f"Run {run_id} does not belong to this dataset.", 422)
            if run["status"] != "succeeded":
                raise ApiError("validation_error", f"Run {run_id} did not finish successfully.", 422)
            runs.append(run)

    if not runs:
        raise ApiError("validation_error", "A report needs at least one successful analysis run.", 422)

    if model_ids is None:
        found, _ = db.list_model_results(dataset_id=dataset["id"], limit=MAX_MODELS)
        models = list(reversed(found))
    else:
        models = []
        for model_id in _check_ids(model_ids, "model_ids", MAX_MODELS):
            model = db.get_model_result(model_id)
            if model is None or model["dataset_id"] != dataset["id"]:
                raise ApiError("validation_error", f"Model {model_id} does not belong to this dataset.", 422)
            models.append(model)

    figure_names = _check_figures(figures)
    document = _build_document(title, dataset, runs, models, figure_names, notes)
    text = render_document(document, report_format)

    extension, _ = FORMAT_INFO[report_format]
    filename = f"report_{uuid4().hex}{extension}"
    path = resolve_storage_path(Path(_cfg("REPORTS_GENERATED_DIR")), filename)
    size = _write_text_atomic(path, text)
    try:
        record = db.create_report(
            title=title,
            report_format=report_format,
            filename=filename,
            size_bytes=size,
            dataset_id=dataset["id"],
            run_ids=[run["id"] for run in runs],
            model_ids=[model["id"] for model in models],
            figures=figure_names,
            document=document,
        )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return _public(record)


def list_reports(
    limit: int = 50, offset: int = 0, dataset_id: Any = None
) -> tuple[list[dict[str, Any]], int]:
    limit, offset = dataset_service._page(limit, offset)
    if dataset_id is not None:
        dataset_id = dataset_service._as_id(dataset_id)
    items, total = db.list_reports(dataset_id=dataset_id, limit=limit, offset=offset)
    return [_public(item) for item in items], total


def get_report(report_id: Any, include_document: bool = False) -> dict[str, Any]:
    return _public(_require_report(report_id), include_document)


def export_report(report_id: Any, report_format: str | None = None) -> tuple[bytes, str, str]:
    """Render a stored report. Returns `(content, mimetype, download_name)`.

    `report_format=None` uses the format the report was created with.
    """
    record = _require_report(report_id)
    report_format = _check_format(report_format or record["report_format"])
    document = record.get("document")
    if not document:
        raise ApiError("not_found", "The report content is no longer available.", 404)
    content = render_document(document, report_format).encode("utf-8")
    extension, mimetype = FORMAT_INFO[report_format]
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", record["title"]).strip("-.")[:80] or f"report-{record['id']}"
    return content, mimetype, f"{slug}{extension}"


def get_report_path(report_id: Any) -> Path:
    """Path of the file written at creation time (in REPORTS_GENERATED_DIR)."""
    record = _require_report(report_id)
    path = resolve_storage_path(Path(_cfg("REPORTS_GENERATED_DIR")), record["filename"])
    if not path.is_file():
        raise ApiError("not_found", "The report file is missing on the server.", 404)
    return path


def delete_report(report_id: Any) -> None:
    record = _require_report(report_id)
    try:
        path = resolve_storage_path(Path(_cfg("REPORTS_GENERATED_DIR")), record["filename"])
    except ValueError:
        path = None
    db.delete_report(record["id"])
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.warning("could not delete %s", path)
