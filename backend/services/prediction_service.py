# M5 (Haneen)

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any
import math

import pandas as pd
from flask import current_app

from backend import database
from backend.config import (
    get_config,
    RESPONSE,
    PREDICTORS,
)
from backend.r_engine.r_runner import (
    run_prediction as run_r_prediction,
    run_analysis as run_r_analysis,
)
from backend.utils.helpers import resolve_storage_path, json_safe
from backend.utils.validators import ValidationError


class PredictionServiceError(Exception):
    pass


DEFAULT_INTERVAL_LEVEL = 0.95
DEFAULT_CURVE_POINTS = 100
MAX_CURVE_POINTS = 500
DEFAULT_OBSERVED_LIMIT = 500
MAX_OBSERVED_LIMIT = 500


def _config_value(name: str, default: Any = None) -> Any:
    value = current_app.config.get(name)

    if value is not None:
        return value

    config = get_config()
    return getattr(config, name, default)


def _predictable_model_types() -> tuple[str, ...]:
    values = _config_value(
        "PREDICTABLE_MODEL_TYPES",
        (
            "simple-regression",
            "multiple-regression",
            "polynomial-regression",
        ),
    )
    return tuple(values)


def get_load_levels() -> dict[str, Any]:
    bands = _config_value("LOAD_LEVEL_BANDS", [])
    metric = _config_value("LOAD_LEVEL_METRIC", RESPONSE)
    unit = _config_value("LOAD_LEVEL_UNIT", "ms")

    formatted_bands = []

    for band in bands:
        if isinstance(band, Mapping):
            label = band.get("label")
            minimum = band.get("min")
            maximum = band.get("max")
        else:
            label, minimum, maximum = band

        formatted_bands.append({
            "label": label,
            "min": minimum,
            "max": maximum,
        })

    return {
        "metric": metric,
        "unit": unit,
        "bands": formatted_bands,
    }


def _require_integer(value: Any, name: str, minimum: int = 1) -> int:
    if isinstance(value, bool):
        raise ValidationError(f"{name} must be an integer.")

    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{name} must be an integer.") from None

    if not math.isfinite(number) or not number.is_integer():
        raise ValidationError(f"{name} must be an integer.")

    number = int(number)

    if number < minimum:
        raise ValidationError(
            f"{name} must be greater than or equal to {minimum}."
        )

    return number


def _require_number(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValidationError(f"{name} must be numeric.")

    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{name} must be numeric.") from None

    if not math.isfinite(number):
        raise ValidationError(f"{name} must be a finite number.")

    return number


def _validate_interval_level(value: Any) -> float:
    level = _require_number(value, "interval_level")

    if not 0 < level < 1:
        raise ValidationError(
            "interval_level must be greater than 0 and less than 1."
        )

    return level


def _validate_inputs(
    inputs: Any,
    model_predictors: list[str],
) -> dict[str, float]:
    if not isinstance(inputs, Mapping):
        raise ValidationError("inputs must be a JSON object.")

    expected = set(model_predictors)
    supplied = set(inputs.keys())

    missing = expected - supplied
    extra = supplied - expected

    if missing or extra:
        problems = []

        if missing:
            problems.append(
                "Missing predictors: " + ", ".join(sorted(missing))
            )

        if extra:
            problems.append(
                "Unexpected predictors: " + ", ".join(sorted(extra))
            )

        raise ValidationError("; ".join(problems))

    ranges = _config_value("PLAUSIBLE_RANGES", {})
    validated = {}

    for predictor in model_predictors:
        value = _require_number(inputs[predictor], predictor)

        if predictor not in PREDICTORS:
            raise ValidationError(
                f"Unsupported predictor: {predictor}."
            )

        limits = ranges.get(predictor) if isinstance(ranges, Mapping) else None

        if limits is not None:
            if isinstance(limits, Mapping):
                minimum = limits.get("min")
                maximum = limits.get("max")
            else:
                minimum, maximum = limits

            if minimum is not None and value < minimum:
                raise ValidationError(
                    f"{predictor} must be greater than or equal to {minimum}."
                )

            if maximum is not None and value > maximum:
                raise ValidationError(
                    f"{predictor} must be less than or equal to {maximum}."
                )

        validated[predictor] = value

    return validated


def _get_model(model_id: Any) -> dict[str, Any]:
    model_id = _require_integer(model_id, "model_id")

    model = database.get_model_result(model_id)

    if model is None:
        raise PredictionServiceError(
            f"Model with ID {model_id} was not found."
        )

    model_type = model.get("model_type")

    if model_type not in _predictable_model_types():
        raise ValidationError(
            f"Model type '{model_type}' is not predictable."
        )

    if not model.get("model_filename"):
        raise PredictionServiceError(
            "The selected model has no saved RDS file."
        )

    predictors = model.get("predictors")

    if isinstance(predictors, str):
        raise PredictionServiceError(
            "The selected model has invalid predictor metadata."
        )

    if not isinstance(predictors, (list, tuple)) or not predictors:
        raise PredictionServiceError(
            "The selected model has no valid predictor metadata."
        )

    predictors = list(predictors)

    if (
        any(not isinstance(item, str) or not item for item in predictors)
        or len(set(predictors)) != len(predictors)
    ):
        raise PredictionServiceError(
            "The selected model has invalid predictor metadata."
        )

    model["predictors"] = predictors

    return model


def _get_dataset(model: Mapping[str, Any]) -> dict[str, Any]:
    dataset_id = model.get("dataset_id")

    if isinstance(dataset_id, bool) or not isinstance(dataset_id, int):
        raise PredictionServiceError(
            "The selected model has an invalid dataset reference."
        )

    dataset = database.get_dataset(dataset_id)

    if dataset is None:
        raise PredictionServiceError(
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

        directory = _config_value(directory_key)

        if directory is None:
            continue

        try:
            path = resolve_storage_path(directory, filename)
        except (ValueError, OSError):
            continue

        if path.is_file():
            return path

    raise PredictionServiceError(
        f"No stored CSV file was found for dataset {dataset.get('id')}."
    )


def _load_training_data(
    dataset: Mapping[str, Any],
    predictors: list[str],
) -> pd.DataFrame:
    path = _get_dataset_file(dataset)

    try:
        data = pd.read_csv(path)
    except (
        OSError,
        pd.errors.ParserError,
        UnicodeError,
        ValueError,
    ) as exc:
        raise PredictionServiceError(
            f"Could not read the model training dataset: {exc}"
        ) from exc

    missing = [column for column in predictors if column not in data.columns]

    if missing:
        raise PredictionServiceError(
            "Training dataset is missing model predictors: "
            + ", ".join(missing)
        )

    return data


def _extrapolation_warnings(
    inputs: Mapping[str, float],
    training_data: pd.DataFrame,
    predictors: list[str],
) -> list[dict[str, str]]:
    warnings = []

    for predictor in predictors:
        column = pd.to_numeric(
            training_data[predictor],
            errors="coerce",
        ).dropna()

        if column.empty:
            continue

        minimum = float(column.min())
        maximum = float(column.max())
        value = inputs[predictor]

        if value < minimum or value > maximum:
            warnings.append({
                "code": "extrapolation",
                "variable": predictor,
                "message": (
                    f"{predictor}={value} is outside the training "
                    f"range [{minimum}, {maximum}]."
                ),
            })

    return warnings


def _get_load_level(value: float) -> dict[str, Any]:
    levels = get_load_levels()

    for band in levels["bands"]:
        minimum = band["min"]
        maximum = band["max"]

        if value < minimum:
            continue

        if maximum is None or value < maximum:
            return {
                "label": band["label"],
                "metric": levels["metric"],
                "value": value,
            }

    raise PredictionServiceError(
        f"Predicted value {value} does not belong to a configured load band."
    )


def _prediction_rows(result: Any) -> list[dict[str, Any]]:
    if isinstance(result, pd.DataFrame):
        rows = result.to_dict(orient="records")
    elif isinstance(result, Mapping):
        rows = [dict(result)]
    elif isinstance(result, list):
        rows = result
    else:
        raise PredictionServiceError(
            "The R prediction returned an unsupported result."
        )

    if not rows or not all(isinstance(row, Mapping) for row in rows):
        raise PredictionServiceError(
            "The R prediction returned no valid prediction rows."
        )

    required = {"fitted", "lower", "upper"}

    for row in rows:
        if not required.issubset(row.keys()):
            raise PredictionServiceError(
                "The R prediction result is missing fitted/lower/upper values."
            )

        for key in required:
            value = _require_number(row[key], f"prediction.{key}")
            row[key] = value

    return [dict(row) for row in rows]


def _extract_result(execution: Any) -> Any:
    if not isinstance(execution, Mapping) or "result" not in execution:
        raise PredictionServiceError(
            "The R runner returned an invalid response."
        )

    return execution["result"]


def predict(
    model_id: Any,
    inputs: Any,
    interval_level: Any = DEFAULT_INTERVAL_LEVEL,
) -> dict[str, Any]:
    model = _get_model(model_id)
    predictors = model["predictors"]

    validated_inputs = _validate_inputs(inputs, predictors)
    level = _validate_interval_level(interval_level)

    dataset = _get_dataset(model)
    training_data = _load_training_data(dataset, predictors)

    warnings = _extrapolation_warnings(
        validated_inputs,
        training_data,
        predictors,
    )

    execution = run_r_prediction(
        args={
            "new_data": [validated_inputs],
            "interval_level": level,
        },
        model_args={
            "model": model["model_filename"],
        },
    )

    rows = _prediction_rows(_extract_result(execution))
    prediction = rows[0]

    fitted = prediction["fitted"]

    return json_safe({
        "model_id": model["id"],
        "inputs": validated_inputs,
        "predicted_response_time_ms": fitted,
        "interval": {
            "level": level,
            "lower": prediction["lower"],
            "upper": prediction["upper"],
        },
        "load_level": _get_load_level(fitted),
        "warnings": warnings,
    })


def _validate_fixed_inputs(
    fixed: Any,
    predictors: list[str],
    curve_predictor: str,
    training_data: pd.DataFrame,
) -> dict[str, float]:
    if fixed is None:
        fixed = {}

    if not isinstance(fixed, Mapping):
        raise ValidationError("fixed must be a JSON object.")

    other_predictors = [
        predictor
        for predictor in predictors
        if predictor != curve_predictor
    ]

    unknown = set(fixed) - set(other_predictors)

    if unknown:
        raise ValidationError(
            "Unexpected fixed predictors: " + ", ".join(sorted(unknown))
        )

    values = {}

    for predictor in other_predictors:
        if predictor in fixed:
            values[predictor] = fixed[predictor]
        else:
            numeric = pd.to_numeric(
                training_data[predictor],
                errors="coerce",
            ).dropna()

            if numeric.empty:
                raise PredictionServiceError(
                    f"Cannot calculate the training mean for {predictor}."
                )

            values[predictor] = float(numeric.mean())

    if values:
        return _validate_inputs(values, other_predictors)

    return {}


def _plot_rows(result: Any) -> list[dict[str, Any]]:
    if isinstance(result, pd.DataFrame):
        rows = result.to_dict(orient="records")
    elif isinstance(result, list):
        rows = result
    elif isinstance(result, Mapping):
        if "plot_data" in result:
            return _plot_rows(result["plot_data"])
        rows = [dict(result)]
    else:
        raise PredictionServiceError(
            "The R plot function returned an unsupported result."
        )

    if not all(isinstance(row, Mapping) for row in rows):
        raise PredictionServiceError(
            "The R plot function returned invalid rows."
        )

    return [dict(row) for row in rows]


def predict_curve(
    model_id: Any,
    predictor: Any = "Packet_Rate",
    points: Any = DEFAULT_CURVE_POINTS,
    fixed: Any = None,
    interval_level: Any = DEFAULT_INTERVAL_LEVEL,
    observed_limit: Any = DEFAULT_OBSERVED_LIMIT,
) -> dict[str, Any]:
    model = _get_model(model_id)
    predictors = model["predictors"]

    if not isinstance(predictor, str) or predictor not in predictors:
        raise ValidationError(
            "predictor must be one of the selected model's predictors."
        )

    points = _require_integer(points, "points", 2)

    if points > MAX_CURVE_POINTS:
        raise ValidationError(
            f"points cannot exceed {MAX_CURVE_POINTS}."
        )

    observed_limit = _require_integer(
        observed_limit,
        "observed_limit",
        0,
    )

    if observed_limit > MAX_OBSERVED_LIMIT:
        raise ValidationError(
            f"observed_limit cannot exceed {MAX_OBSERVED_LIMIT}."
        )

    level = _validate_interval_level(interval_level)

    dataset = _get_dataset(model)
    training_data = _load_training_data(dataset, predictors)

    fixed_values = _validate_fixed_inputs(
        fixed,
        predictors,
        predictor,
        training_data,
    )

    plot_execution = run_r_analysis(
        analysis_type="regression-plot",
        args={
            "predictor": predictor,
            "response": model.get("response") or RESPONSE,
            "points": points,
        },
        data_path=_get_dataset_file(dataset),
        model_args={
            "model": model["model_filename"],
        },
    )

    plot_result = _extract_result(plot_execution)
    plot_rows = _plot_rows(plot_result)

    observed = []
    grid = []

    for row in plot_rows:
        series = str(row.get("series", "")).lower()

        if series == "observed":
            observed.append({
                "x": _require_number(row.get("x"), "observed.x"),
                "y": _require_number(row.get("y"), "observed.y"),
            })

        elif series == "fitted":
            grid.append(
                _require_number(row.get("x"), "curve.x")
            )

    if not grid:
        raise PredictionServiceError(
            "The R plot function did not return fitted curve points."
        )

    new_data = []

    for x_value in grid:
        scenario = dict(fixed_values)
        scenario[predictor] = x_value

        new_data.append({
            name: scenario[name]
            for name in predictors
        })

    prediction_execution = run_r_prediction(
        args={
            "new_data": new_data,
            "interval_level": level,
        },
        model_args={
            "model": model["model_filename"],
        },
    )

    predictions = _prediction_rows(
        _extract_result(prediction_execution)
    )

    if len(predictions) != len(grid):
        raise PredictionServiceError(
            "The R prediction count does not match the curve grid."
        )

    curve = []

    for x_value, prediction in zip(grid, predictions):
        curve.append({
            "x": x_value,
            "fitted": prediction["fitted"],
            "lower": prediction["lower"],
            "upper": prediction["upper"],
        })

    if observed_limit == 0:
        observed = []
    elif len(observed) > observed_limit:
        observed = (
            pd.DataFrame(observed)
            .sample(n=observed_limit, random_state=42)
            .sort_values("x")
            .to_dict(orient="records")
        )

    return json_safe({
        "model_id": model["id"],
        "predictor": predictor,
        "response": model.get("response") or RESPONSE,
        "fixed": fixed_values,
        "curve": curve,
        "observed": observed,
    })