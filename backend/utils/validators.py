# M5 - Haneen
# This module validates dataset structure, missing values, data types,
# allowed ranges, traffic levels, and prediction inputs before processing.
import pandas as pd

from backend.config import (
    REQUIRED_COLUMNS,
    PREDICTORS,
    GROUP,
    PLAUSIBLE_RANGES,
)


ALLOWED_TRAFFIC_LEVELS = {
    "Normal",
    "Elevated",
    "DDoS-like",
}


class ValidationError(Exception):
    pass


def validate_dataframe_structure(data):
    if not isinstance(data, pd.DataFrame):
        raise ValidationError(
            "Input data must be a pandas DataFrame."
        )

    if data.empty:
        raise ValidationError("Input dataset is empty.")

    missing_columns = [
        col for col in REQUIRED_COLUMNS
        if col not in data.columns
    ]

    if missing_columns:
        raise ValidationError(
            f"Missing required columns: {', '.join(missing_columns)}"
        )

    return True


def validate_missing_values(data, columns=None):
    columns = columns if columns is not None else REQUIRED_COLUMNS

    missing_columns = [
        col for col in columns
        if data[col].isnull().any()
    ]

    if missing_columns:
        raise ValidationError(
            "Missing values found in columns: "
            + ", ".join(missing_columns)
        )

    return True


def validate_data_types_and_ranges(data, columns=None):
    columns = columns if columns is not None else REQUIRED_COLUMNS

    for col in columns:

        if col not in data.columns:
            continue

        if col not in PLAUSIBLE_RANGES:
            continue

        if not pd.api.types.is_numeric_dtype(data[col]):
            raise ValidationError(
                f"Column '{col}' must contain numeric values."
            )

        min_val, max_val = PLAUSIBLE_RANGES[col]

        if min_val is not None and (data[col] < min_val).any():
            raise ValidationError(
                f"Values in '{col}' must be >= {min_val}."
            )

        if max_val is not None and (data[col] > max_val).any():
            raise ValidationError(
                f"Values in '{col}' must be <= {max_val}."
            )

    return True


def validate_traffic_level(data):
    if GROUP not in data.columns:
        return True

    if data[GROUP].isnull().any():
        raise ValidationError(
            f"Column '{GROUP}' contains missing values."
        )

    invalid_values = (
        set(data[GROUP].unique()) - ALLOWED_TRAFFIC_LEVELS
    )

    if invalid_values:
        raise ValidationError(
            f"Invalid values in '{GROUP}': {invalid_values}. "
            f"Allowed values: {ALLOWED_TRAFFIC_LEVELS}"
        )

    return True


def validate_all(data):
    validate_dataframe_structure(data)
    validate_missing_values(data)
    validate_data_types_and_ranges(data)
    validate_traffic_level(data)

    return True


def validate_prediction_input(data):
    if isinstance(data, dict):
        data = pd.DataFrame([data])

    if not isinstance(data, pd.DataFrame):
        raise ValidationError(
            "Prediction input must be a dictionary or DataFrame."
        )

    if data.empty:
        raise ValidationError("Prediction input is empty.")

    missing_columns = [
        col for col in PREDICTORS
        if col not in data.columns
    ]

    if missing_columns:
        raise ValidationError(
            f"Missing prediction inputs: {', '.join(missing_columns)}"
        )

    validate_missing_values(data, PREDICTORS)
    validate_data_types_and_ranges(data, PREDICTORS)

    return True