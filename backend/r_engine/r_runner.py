# M5 - Haneen

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping
from uuid import uuid4

from flask import current_app

from backend.app import ApiError
from backend.utils.helpers import json_safe, resolve_storage_path

_MAX_MESSAGE_CHARS = 500

_R_WRAPPER = r'''
suppressPackageStartupMessages(library(jsonlite))

cli_args <- commandArgs(trailingOnly = TRUE)
if (length(cli_args) != 2) {
  stop("usage: Rscript run_function.R <request.json> <response.json>")
}
request_path  <- cli_args[1]
response_path <- cli_args[2]

write_response <- function(payload) {
  writeLines(
    toJSON(payload, auto_unbox = TRUE, na = "null", null = "null",
           digits = NA, dataframe = "rows"),
    response_path, useBytes = TRUE
  )
}

run_request <- function() {
  req <- fromJSON(request_path, simplifyVector = TRUE,
                  simplifyDataFrame = FALSE, simplifyMatrix = FALSE)

  source(req$script_path, local = FALSE)
  fn <- get0(req[["function_name"]], mode = "function")
  if (is.null(fn)) {
    stop(sprintf("function '%s' is not defined in %s",
                 req[["function_name"]], basename(req$script_path)))
  }

  call_args <- if (length(req$args)) req$args else list()

  if (is.list(call_args$new_data) && !is.data.frame(call_args$new_data)) {
    if (length(call_args$new_data) > 0 && is.list(call_args$new_data[[1]])) {
      call_args$new_data <- do.call(
        rbind,
        lapply(call_args$new_data, as.data.frame, stringsAsFactors = FALSE)
      )
    } else {
      call_args$new_data <- as.data.frame(call_args$new_data, stringsAsFactors = FALSE)
    }
  }

  if (!is.null(req$data_path)) {
    call_args$data <- read.csv(req$data_path, stringsAsFactors = FALSE)
  }

  for (arg_name in names(req$model_args)) {
    spec <- req$model_args[[arg_name]]
    call_args[[arg_name]] <- if (is.character(spec) && length(spec) == 1) {
      readRDS(spec)
    } else {
      lapply(spec, readRDS)
    }
  }

  out <- do.call(fn, call_args)
  if (is.null(out)) stop("the function returned NULL")

  model_saved <- FALSE
  if (is.list(out) && !is.data.frame(out) && "model" %in% names(out)) {
    if (!is.null(req$save_model_path)) {
      saveRDS(out$model, req$save_model_path)
      model_saved <- TRUE
    }
    out$model <- NULL
  }

  list(ok = TRUE, result = out, model_saved = model_saved)
}

payload <- tryCatch(
  run_request(),
  error = function(e) list(ok = FALSE, error = conditionMessage(e))
)

write_response(payload)
quit(status = if (isTRUE(payload$ok)) 0L else 1L, save = "no")
'''


def _clip(text: str, limit: int = _MAX_MESSAGE_CHARS) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "..."


def _json_default(value: Any) -> Any:
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"{type(value).__name__} is not JSON serialisable")


def _allowed_functions(cfg: Mapping[str, Any]) -> set[tuple[str, str]]:
    allowed = {(e["script"], e["function"]) for e in cfg["ANALYSIS_TYPES"].values()}
    prediction = cfg["PREDICTION_SCRIPT"]
    allowed.add((prediction["script"], prediction["function"]))
    return allowed


def _r_error(message: str, stderr: str = "") -> ApiError:
    details = None
    if stderr.strip() and current_app.config.get("DEBUG"):
        details = {"stderr": _clip(stderr, 2000)}
    return ApiError("r_engine_error", _clip(message), 502, details)


def new_model_filename() -> str:
    return f"{uuid4().hex}.rds"


def model_path(filename: str) -> Path:
    return resolve_storage_path(current_app.config["MODELS_DIR"], filename)


def delete_model_file(filename: str) -> None:
    model_path(filename).unlink(missing_ok=True)


def _group_kwargs() -> dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def _kill_tree(process: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                capture_output=True, check=False,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        process.kill()


def run_r(
    script: str,
    function: str,
    args: Mapping[str, Any] | None = None,
    *,
    data_path: str | Path | None = None,
    model_args: Mapping[str, Any] | None = None,
    save_model_as: str | None = None,
    expect_model: bool = False,
    timeout: int | None = None,
) -> dict[str, Any]:
    cfg = current_app.config
    if (script, function) not in _allowed_functions(cfg):
        raise ValueError(f"{script}:{function} is not whitelisted in config.py")

    scripts_dir = Path(cfg["R_SCRIPTS_DIR"]).resolve()
    script_path = scripts_dir / script
    if not script_path.is_file():
        raise _r_error(f"R script {script_path.name} was not found on the server.")

    request: dict[str, Any] = {
        "script_path": str(script_path),
        "function_name": function,
        "args": dict(args or {}),
    }

    if data_path is not None:
        data_file = Path(data_path)
        if not data_file.is_file():
            raise _r_error("The dataset file was not found on the server.")
        request["data_path"] = str(data_file.resolve())

    if model_args:
        resolved: dict[str, Any] = {}
        for arg_name, spec in model_args.items():
            files = {label: model_path(name) for label, name in spec.items()} \
                if isinstance(spec, Mapping) else model_path(spec)
            for file in (files.values() if isinstance(files, dict) else [files]):
                if not file.is_file():
                    raise ApiError("not_found", "Model file not found.", 404)
            resolved[arg_name] = (
                {label: str(file) for label, file in files.items()}
                if isinstance(files, dict) else str(files)
            )
        request["model_args"] = resolved

    save_path = model_path(save_model_as) if save_model_as else None
    if save_path is not None:
        request["save_model_path"] = str(save_path)

    timeout = int(cfg["R_TIMEOUT_SECONDS"] if timeout is None else timeout)
    if timeout < 1:
        raise ValueError("timeout must be at least one second")
    temp_root = Path(cfg["R_TEMP_DIR"])
    temp_root.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="job-", dir=temp_root))
    request_file = job_dir / "request.json"
    response_file = job_dir / "response.json"
    wrapper_file = job_dir / "run_function.R"

    try:
        request_file.write_text(
            json.dumps(json_safe(request), allow_nan=False, default=_json_default),
            encoding="utf-8",
        )
        wrapper_file.write_text(_R_WRAPPER, encoding="utf-8")
        command = [str(cfg["RSCRIPT_PATH"]), str(wrapper_file), str(request_file), str(response_file)]
        started = time.monotonic()

        try:
            process = subprocess.Popen(
                command,
                cwd=job_dir,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
                **_group_kwargs(),
            )
        except FileNotFoundError:
            raise _r_error("Rscript was not found. Install R or set SECSTAT_RSCRIPT.") from None

        try:
            _stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(process)
            try:
                process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            raise ApiError("r_timeout", f"R did not finish within {timeout} seconds.", 504) from None

        payload = None
        if response_file.is_file():
            try:
                payload = json.loads(response_file.read_text(encoding="utf-8"))
            except ValueError:
                payload = None

        if not isinstance(payload, dict):
            raise _r_error("R did not produce a valid result.", stderr)
        if not payload.get("ok"):
            raise _r_error(str(payload.get("error") or "R reported an error."), stderr)

        model_saved = bool(payload.get("model_saved")) and save_path is not None and save_path.is_file()
        if expect_model and not model_saved:
            raise _r_error("The R function did not return a fitted model.")

        result = json_safe(payload.get("result"))
        if result in (None, {}, []) and not model_saved:
            raise _r_error("R returned an empty result.")

        return {
            "result": result,
            "model_saved": model_saved,
            "duration_ms": int((time.monotonic() - started) * 1000),
        }
    except BaseException:
        if save_path is not None:
            save_path.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


def run_analysis(
    analysis_type: str,
    args: Mapping[str, Any] | None = None,
    *,
    data_path: str | Path | None = None,
    model_args: Mapping[str, Any] | None = None,
    save_model_as: str | None = None,
    timeout: int | None = None,
) -> dict[str, Any]:
    entry = current_app.config["ANALYSIS_TYPES"].get(analysis_type)
    if entry is None:
        raise ValueError(f"unknown analysis type {analysis_type!r}")
    fits_model = bool(entry["fits_model"])
    if fits_model and not save_model_as:
        raise ValueError(f"analysis type {analysis_type!r} requires a model filename")
    return run_r(
        entry["script"], entry["function"], args,
        data_path=data_path, model_args=model_args,
        save_model_as=save_model_as if fits_model else None,
        expect_model=fits_model, timeout=timeout,
    )


def run_prediction(
    args: Mapping[str, Any],
    *,
    model_args: Mapping[str, Any],
    timeout: int | None = None,
) -> dict[str, Any]:
    entry = current_app.config["PREDICTION_SCRIPT"]
    return run_r(entry["script"], entry["function"], args, model_args=model_args, timeout=timeout)


def check_r() -> dict[str, Any]:
    command = [
        str(current_app.config["RSCRIPT_PATH"]), "-e",
        "cat(as.character(getRversion()), requireNamespace('jsonlite', quietly=TRUE))",
    ]
    try:
        done = subprocess.run(
            command, capture_output=True, text=True, timeout=30,
            stdin=subprocess.DEVNULL, check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {"available": False, "version": None, "jsonlite": False}
    parts = done.stdout.split()
    return {
        "available": done.returncode == 0 and bool(parts),
        "version": parts[0] if parts else None,
        "jsonlite": len(parts) > 1 and parts[1] == "TRUE",
    }