# M5 (Haneen)

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd
from flask import current_app

from backend import database
from backend.config import (
    get_config,
    RESPONSE,
    PREDICTORS,
    GROUP,
)
from backend.r_engine.r_runner import (
    run_analysis as run_r_analysis,
    new_model_filename,
    delete_model_file,
)
from backend.utils.helpers import (
    resolve_storage_path,
    json_safe,
)
from backend.utils.validators import (
    ValidationError,
    validate_all,
)


class AnalysisServiceError(Exception):
    pass


ALLOWED_PARAMETERS = {
    "descriptive": {"columns"},
    "correlation": {"columns"},
    "simple-regression": {"response", "predictor"},
    "multiple-regression": {"response", "predictors"},
    "polynomial-regression": {
        "response",
        "predictor",
        "degree",
        "additional_predictors",
    },
    "regression-plot": {
        "predictor",
        "response",
        "points",
        "model_id",
    },
    "anova": {"response", "group"},
    "posthoc": {"confidence_level", "model_id"},
    "diagnostics": {"model_id"},
    "model-comparison": {
        "response",
        "folds",
        "seed",
        "model_ids",
    },
    "validation": {
        "model_id",
        "truth",
        "tolerance",
    },
}


REGRESSION_MODEL_TYPES = (
    "simple-regression",
    "multiple-regression",
    "polynomial-regression",
)


def _get_analysis_config() -> Mapping[str, Any]:
    analysis_types = current_app.config.get("ANALYSIS_TYPES")

    if analysis_types is None:
        project_config = get_config()
        analysis_types = getattr(project_config, "ANALYSIS_TYPES", None)

    if not isinstance(analysis_types, Mapping):
        raise AnalysisServiceError(
            "ANALYSIS_TYPES is missing or incorrectly configured."
        )

    return analysis_types


def _get_config_value(name: str, default: Any = None) -> Any:
    value = current_app.config.get(name)

    if value is not None:
        return value

    project_config = get_config()
    return getattr(project_config, name, default)


def _get_dataset_record(dataset_id: int) -> dict:
    if isinstance(dataset_id, bool) or not isinstance(dataset_id, int):
        raise ValidationError("dataset_id must be an integer.")

    dataset = database.get_dataset(dataset_id)

    if dataset is None:
        raise AnalysisServiceError(
            f"Dataset with ID {dataset_id} was not found."
        )

    return dataset


def _get_dataset_file(dataset: Mapping[str, Any]) -> Path:
    candidates = (
        ("DATA_PROCESSED_DIR", dataset.get("processed_filename")),
        ("DATA_RAW_DIR", dataset.get("raw_filename")),
    )

    for directory_key, filename in candidates:
        if not filename:
            continue

        directory = _get_config_value(directory_key)

        if directory is None:
            continue

        try:
            path = resolve_storage_path(directory, filename)
        except (ValueError, OSError):
            continue

        if path.is_file():
            return path

    raise AnalysisServiceError(
        f"No stored CSV file was found for dataset {dataset.get('id')}."
    )


def _load_and_validate_dataset(
    dataset: Mapping[str, Any],
) -> tuple[pd.DataFrame, Path]:
    csv_path = _get_dataset_file(dataset)

    try:
        data = pd.read_csv(csv_path)
    except (OSError, pd.errors.ParserError, UnicodeError, ValueError) as exc:
        raise AnalysisServiceError(
            f"Could not read dataset CSV: {exc}"
        ) from exc

    try:
        validate_all(data)
    except ValidationError:
        raise
    except Exception as exc:
        raise AnalysisServiceError(
            f"Dataset validation failed: {exc}"
        ) from exc

    return data, csv_path


def _require_column(data: pd.DataFrame, column: Any, parameter_name: str) -> str:
    if not isinstance(column, str) or not column.strip():
        raise ValidationError(f"{parameter_name} must be a non-empty column name.")
    if column not in data.columns:
        raise ValidationError(f"Column '{column}' was not found in the dataset.")
    return column


def _require_column_list(
    data: pd.DataFrame, columns: Any, parameter_name: str
) -> list[str]:
    if not isinstance(columns, (list, tuple)):
        raise ValidationError(f"{parameter_name} must be a list of column names.")
    if not columns:
        raise ValidationError(f"{parameter_name} cannot be empty.")
    if any(not isinstance(column, str) or not column.strip() for column in columns):
        raise ValidationError(f"{parameter_name} must contain valid column names.")
    if len(set(columns)) != len(columns):
        raise ValidationError(f"{parameter_name} must not contain duplicate columns.")
    for column in columns:
        _require_column(data, column, parameter_name)
    return list(columns)


def _require_integer(value: Any, parameter_name: str, minimum: int) -> int:
    if isinstance(value, bool):
        raise ValidationError(f"{parameter_name} must be an integer.")
    try:
        numeric_value = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{parameter_name} must be an integer.") from None
    if not numeric_value.is_integer() or numeric_value < minimum:
        raise ValidationError(
            f"{parameter_name} must be an integer greater than or equal to {minimum}."
        )
    return int(numeric_value)


def _require_positive_number(value: Any, parameter_name: str) -> float:
    if isinstance(value, bool):
        raise ValidationError(f"{parameter_name} must be a positive number.")
    try:
        numeric_value = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{parameter_name} must be a positive number.") from None
    if not pd.notna(numeric_value) or numeric_value <= 0 or numeric_value == float("inf"):
        raise ValidationError(f"{parameter_name} must be a finite positive number.")
    return numeric_value


def _prepare_parameters(
    analysis_type: str, parameters: Mapping[str, Any] | None, data: pd.DataFrame
) -> dict[str, Any]:
    if parameters is None:
        parameters = {}
    if not isinstance(parameters, Mapping):
        raise ValidationError("Analysis parameters must be an object.")
    allowed = ALLOWED_PARAMETERS.get(analysis_type)
    if allowed is None:
        raise ValidationError(f"Unsupported analysis type: {analysis_type}")
    unknown = set(parameters) - allowed
    if unknown:
        raise ValidationError(
            f"Unsupported parameters for {analysis_type}: {', '.join(sorted(unknown))}"
        )
    args = dict(parameters)

    if analysis_type in {"simple-regression", "multiple-regression", "polynomial-regression", "anova"}:
        args.setdefault("response", RESPONSE)

    if analysis_type == "simple-regression":
        args.setdefault("predictor", PREDICTORS[0])
        args["response"] = _require_column(data, args["response"], "response")
        args["predictor"] = _require_column(data, args["predictor"], "predictor")
        if args["response"] == args["predictor"]:
            raise ValidationError("Response and predictor must be different columns.")

    elif analysis_type == "multiple-regression":
        args.setdefault("predictors", list(PREDICTORS))
        args["response"] = _require_column(data, args["response"], "response")
        args["predictors"] = _require_column_list(data, args["predictors"], "predictors")
        if args["response"] in args["predictors"]:
            raise ValidationError("The response cannot also be a predictor.")

    elif analysis_type == "polynomial-regression":
        args.setdefault("predictor", PREDICTORS[0])
        args.setdefault("degree", 2)
        args.setdefault("additional_predictors", [])
        args["response"] = _require_column(data, args["response"], "response")
        args["predictor"] = _require_column(data, args["predictor"], "predictor")
        args["degree"] = _require_integer(args["degree"], "degree", 2)
        additional = args["additional_predictors"]
        if additional is None:
            additional = []
        if not isinstance(additional, (list, tuple)):
            raise ValidationError("additional_predictors must be a list.")
        if additional:
            args["additional_predictors"] = _require_column_list(data, additional, "additional_predictors")
        else:
            args["additional_predictors"] = []
        all_columns = [args["response"], args["predictor"], *args["additional_predictors"]]
        if len(set(all_columns)) != len(all_columns):
            raise ValidationError("Response, predictor, and additional predictors must be different columns.")

    elif analysis_type == "anova":
        args.setdefault("group", GROUP)
        args["response"] = _require_column(data, args["response"], "response")
        args["group"] = _require_column(data, args["group"], "group")
        if args["response"] == args["group"]:
            raise ValidationError("Response and group must be different columns.")

    elif analysis_type == "regression-plot":
        args.setdefault("response", RESPONSE)
        args.setdefault("points", 100)
        args["response"] = _require_column(data, args["response"], "response")
        args["predictor"] = _require_column(data, args.get("predictor"), "predictor")
        args["points"] = _require_integer(args["points"], "points", 2)

    elif analysis_type == "descriptive":
        if "columns" in args:
            args["columns"] = _require_column_list(data, args["columns"], "columns")

    elif analysis_type == "correlation":
        if "columns" in args:
            args["columns"] = _require_column_list(data, args["columns"], "columns")
            non_numeric = [column for column in args["columns"] if not pd.api.types.is_numeric_dtype(data[column])]
            if non_numeric:
                raise ValidationError("Correlation columns must be numeric: " + ", ".join(non_numeric))

    elif analysis_type == "posthoc":
        args.setdefault("confidence_level", 0.95)
        confidence = args["confidence_level"]
        if isinstance(confidence, bool):
            raise ValidationError("confidence_level must be between 0 and 1.")
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            raise ValidationError("confidence_level must be between 0 and 1.") from None
        if not 0 < confidence < 1:
            raise ValidationError("confidence_level must be between 0 and 1.")
        args["confidence_level"] = confidence

    elif analysis_type == "model-comparison":
        args.setdefault("response", RESPONSE)
        args.setdefault("folds", 5)
        args.setdefault("seed", _get_config_value("SIM_DEFAULT_SEED", 42))
        args["response"] = _require_column(data, args["response"], "response")
        args["folds"] = _require_integer(args["folds"], "folds", 2)
        args["seed"] = _require_integer(args["seed"], "seed", 0)
        if args["folds"] > len(data):
            raise ValidationError("folds cannot exceed the number of dataset rows.")

    elif analysis_type == "validation":
        if "truth" not in args:
            raise ValidationError("truth is required for validation analysis.")
        if "tolerance" not in args:
            raise ValidationError("tolerance is required for validation analysis.")
        args["tolerance"] = _require_positive_number(args["tolerance"], "tolerance")

    return args


def _get_model(
    model_id: int, dataset_id: int, allowed_types: tuple[str, ...] | None = None
) -> dict:
    if isinstance(model_id, bool) or not isinstance(model_id, int):
        raise ValidationError("model_id must be an integer.")
    model = database.get_model_result(model_id)
    if model is None:
        raise AnalysisServiceError(f"Model with ID {model_id} was not found.")
    if model["dataset_id"] != dataset_id:
        raise ValidationError("The selected model belongs to a different dataset.")
    if not model.get("model_filename"):
        raise AnalysisServiceError("The selected model has no saved RDS file.")
    if allowed_types is not None and model["model_type"] not in allowed_types:
        raise ValidationError(f"Model type '{model['model_type']}' is not valid for this analysis.")
    return model


def _prepare_model_arguments(
    analysis_type: str, args: dict[str, Any], dataset_id: int
) -> tuple[dict[str, Any], dict[str, Any], list[dict]]:
    model_args: dict[str, Any] = {}
    selected_models: list[dict] = []

    if analysis_type in {"regression-plot", "diagnostics", "validation"}:
        model_id = args.pop("model_id", None)
        if model_id is None:
            raise ValidationError(f"model_id is required for {analysis_type}.")
        model = _get_model(model_id, dataset_id, allowed_types=REGRESSION_MODEL_TYPES)
        model_args["model"] = model["model_filename"]
        selected_models.append(model)

    elif analysis_type == "posthoc":
        model_id = args.pop("model_id", None)
        if model_id is None:
            raise ValidationError("model_id is required for posthoc analysis.")
        model = _get_model(model_id, dataset_id, allowed_types=("anova",))
        model_args["anova_model"] = model["model_filename"]
        selected_models.append(model)

    elif analysis_type == "model-comparison":
        model_ids = args.pop("model_ids", None)
        if not isinstance(model_ids, Mapping) or len(model_ids) < 2:
            raise ValidationError("model_ids must be an object containing at least two model labels and IDs.")
        models: dict[str, str] = {}
        for label, model_id in model_ids.items():
            if not isinstance(label, str) or not label.strip():
                raise ValidationError("Model labels must be non-empty strings.")
            model = _get_model(model_id, dataset_id, allowed_types=REGRESSION_MODEL_TYPES)
            models[label] = model["model_filename"]
            selected_models.append(model)
        model_args["models"] = models

    return args, model_args, selected_models


def _model_metadata(
    analysis_type: str, args: Mapping[str, Any], result: Any, model_filename: str
) -> dict[str, Any]:
    response = args.get("response", RESPONSE)

    if analysis_type == "simple-regression":
        predictors = [args["predictor"]]
    elif analysis_type == "multiple-regression":
        predictors = list(args["predictors"])
    elif analysis_type == "polynomial-regression":
        predictors = [args["predictor"], *args.get("additional_predictors", [])]
    elif analysis_type == "anova":
        predictors = [args["group"]]
    else:
        predictors = []

    metrics = None
    if isinstance(result, dict):
        metrics = result.get("fit")

    return {
        "model_type": analysis_type,
        "response": response,
        "predictors": predictors,
        "model_filename": model_filename,
        "metrics": metrics,
        "summary": result,
    }


def run_analysis(
    dataset_id: int,
    analysis_type: str,
    parameters: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(analysis_type, str):
        raise ValidationError("analysis_type must be a string.")
    analysis_type = analysis_type.strip()
    if not analysis_type:
        raise ValidationError("analysis_type cannot be empty.")

    analysis_types = _get_analysis_config()
    config_entry = analysis_types.get(analysis_type)
    if config_entry is None:
        raise ValidationError(f"Unsupported analysis type: {analysis_type}")

    dataset = _get_dataset_record(dataset_id)
    data, csv_path = _load_and_validate_dataset(dataset)

    args = _prepare_parameters(analysis_type, parameters, data)
    args, model_args, selected_models = _prepare_model_arguments(analysis_type, args, dataset_id)

    fits_model = bool(config_entry["fits_model"])
    model_filename = new_model_filename() if fits_model else None

    run = database.create_analysis_run(
        dataset_id=dataset_id,
        analysis_type=analysis_type,
        parameters=json_safe(dict(parameters or {})),
    )
    run_id = run["id"]
    created_model_record = None

    try:
        runner_data_path = None if analysis_type == "posthoc" else csv_path

        execution = run_r_analysis(
            analysis_type=analysis_type,
            args=args,
            data_path=runner_data_path,
            model_args=model_args or None,
            save_model_as=model_filename,
        )

        result = execution["result"]
        duration_ms = execution["duration_ms"]

        if fits_model:
            if not execution.get("model_saved") or not model_filename:
                raise AnalysisServiceError("The R analysis did not save its fitted model.")

            metadata = _model_metadata(analysis_type, args, result, model_filename)
            created_model_record = database.create_model_result(
                dataset_id=dataset_id,
                run_id=run_id,
                **metadata,
            )

        finished_run = database.finish_analysis_run(
            run_id,
            status="succeeded",
            result=json_safe(result),
            duration_ms=duration_ms,
        )
        if finished_run is None:
            finished_run = database.get_analysis_run(run_id)

        model_response = None
        if created_model_record:
            model_response = {
                "model_id": created_model_record["id"],
                "model_type": created_model_record["model_type"],
                "model_filename": created_model_record["model_filename"],
            }

        return {
            "run": finished_run,
            "run_id": run_id,
            "dataset_id": dataset_id,
            "analysis_type": analysis_type,
            "status": "succeeded",
            "result": json_safe(result),
            "duration_ms": duration_ms,
            "model": model_response,
            "model_id": created_model_record["id"] if created_model_record else None,
        }

    except Exception as exc:
        if created_model_record is not None:
            delete_model_record = getattr(database, "delete_model_result", None)
            if callable(delete_model_record):
                try:
                    delete_model_record(created_model_record["id"])
                except Exception:
                    pass

        if model_filename:
            try:
                delete_model_file(model_filename)
            except OSError:
                pass

        try:
            database.finish_analysis_run(run_id, status="failed", error=str(exc))
        except Exception:
            pass

        if isinstance(exc, (ValidationError, AnalysisServiceError)):
            raise

        raise AnalysisServiceError(f"Analysis failed: {exc}") from exc# Business logic orchestrating statistical analyses by validating inputs, invoking R engine scripts, and storing results.
